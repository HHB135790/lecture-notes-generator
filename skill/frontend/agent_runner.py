# -*- coding: utf-8 -*-
"""自带的最小 agent runner：只依赖 OpenAI 兼容的 chat/completions + 工具调用。

不依赖 DSH / WorkBuddy。模型可以是 MiniMax、智谱 GLM、Kimi、OpenRouter、Ollama…
循环：把任务书给模型 → 模型要工具调用 → 我们在任务目录里执行 → 结果回给模型 → 直到它不再要工具。
"""

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

# 本机若开了系统代理（如 Clash），httpx 不会像 urllib 那样自动绕过 localhost → 本地测试会 502。
# 只把 localhost 加进 NO_PROXY；外网请求仍走系统代理。
for _k in ('NO_PROXY', 'no_proxy'):
    _v = os.environ.get(_k, '')
    _parts = [x.strip() for x in _v.split(',') if x.strip()]
    for _h in ('127.0.0.1', 'localhost', '::1'):
        if _h not in _parts:
            _parts.append(_h)
    os.environ[_k] = ','.join(_parts)

# 可选依赖：项目本地 runtime/pydeps 里的 LiteLLM（统一多家模型接口）。
_PYDEPS = Path(__file__).resolve().parent.parent.parent / 'runtime' / 'pydeps'
if _PYDEPS.exists() and str(_PYDEPS) not in sys.path:
    sys.path.append(str(_PYDEPS))

_LITELLM = None


def _get_litellm():
    global _LITELLM
    if _LITELLM is not None:
        return _LITELLM
    try:
        import litellm
        litellm.suppress_debug_info = True
        litellm.drop_params = True
        litellm.num_retries = 0
        _LITELLM = litellm
    except Exception:
        _LITELLM = None
    return _LITELLM


def using_litellm():
    return _get_litellm() is not None


MAX_STEPS = 120
_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
API_TIMEOUT = 300
MAX_READ = 120000
MAX_TOOL_OUTPUT = 30000
MAX_SUBAGENT_CALLS = 6          # 单个任务内 subagent 调用上限

# skill 根：agent_runner.py 在 <skill>/frontend/ 里，往上一级就是 skill/（仓库副本与安装副本都成立）
SKILL_ROOT = Path(__file__).resolve().parent.parent

TOOLS = [
    {'type': 'function', 'function': {
        'name': 'list_dir',
        'description': ('List files in a directory. Allowed roots: the task directory (read-write) and the skill directory '
                        '(read-only). A relative path resolves against the task directory; an absolute path is accepted only '
                        'when it points inside one of those two roots. Default "." is the task directory.'),
        'parameters': {'type': 'object', 'properties': {'path': {'type': 'string', 'description': 'path relative to the task directory, or an absolute path inside the task/skill directory; default .'}}, 'required': []}}},
    {'type': 'function', 'function': {
        'name': 'read_file',
        'description': ('Read a text file. Allowed roots: the task directory and the skill directory (the skill directory is '
                        'always read-only). A relative path resolves against the task directory; an absolute path is accepted '
                        'only when it points inside one of those two roots (e.g. the absolute path of SKILL.md given in the task brief).'),
        'parameters': {'type': 'object', 'properties': {'path': {'type': 'string'}}, 'required': ['path']}}},
    {'type': 'function', 'function': {
        'name': 'write_file',
        'description': 'Create or overwrite a text file relative to the task directory. Use this to write content.md, progress.json, fix-log.md etc.',
        'parameters': {'type': 'object', 'properties': {'path': {'type': 'string'}, 'content': {'type': 'string'}}, 'required': ['path', 'content']}}},
    {'type': 'function', 'function': {
        'name': 'subagent',
        'description': ('Run a sub-agent in a completely fresh context: it sees NOTHING of this conversation - no history, no '
                        'tool output, no hidden memory - only the optional system prompt and the prompt you pass here, and it has '
                        'no tools (it cannot read or write any file). Use it for an independent L2 review / re-review: paste every '
                        'piece of material it must judge into the prompt. Each call is independent of the previous ones. '
                        'Limited to %d calls per task.' % MAX_SUBAGENT_CALLS),
        'parameters': {'type': 'object', 'properties': {
            'prompt': {'type': 'string', 'description': 'self-contained task description plus all material to review'},
            'system': {'type': 'string', 'description': 'optional role/system prompt for the sub-agent'}},
            'required': ['prompt']}}},
    {'type': 'function', 'function': {
        'name': 'run_command',
        'description': 'Run a shell command with the task directory as cwd. Use it to run Python scripts (python-docx, build_docx.py, verify.py...), inspect files, etc. Returns stdout/stderr and exit code.',
        'parameters': {'type': 'object', 'properties': {
            'command': {'type': 'string'},
            'timeout': {'type': 'integer', 'description': 'seconds, default 300'}},
            'required': ['command']}}},
]


def _within(p, root):
    """p 是否等于 root 或落在 root 之下（都用 resolve 后的结果，符号链接跳出去也挡得住）。"""
    try:
        p = Path(p).resolve()
        root = Path(root).resolve()
    except Exception:
        return False
    if p == root:
        return True
    try:
        p.relative_to(root)
        return True
    except ValueError:
        return False


def _inside(tdir, rel):
    """写操作：只允许落在任务目录内。"""
    p = (Path(tdir) / (rel or '.')).resolve()
    root = Path(tdir).resolve()
    if not _within(p, root):
        raise ValueError('path escapes task directory: %s' % rel)
    return p


def _resolve_read(tdir, rel):
    """读操作：允许任务目录与 skill 目录；skill 目录只读（这里只做读，写另走 _inside）。"""
    task_root = Path(tdir).resolve()
    skill_root = SKILL_ROOT.resolve()
    raw = Path(rel) if rel else Path('.')
    p = (raw if raw.is_absolute() else task_root / raw).resolve()
    if _within(p, task_root):
        return p, 'task'
    if _within(p, skill_root):
        return p, 'skill'
    raise ValueError('path outside allowed roots (task directory %s / skill directory %s): %s'
                     % (task_root, skill_root, rel))


def _cmd_exe():
    r"""Windows 下固定用系统 cmd.exe：%COMSPEC%，没有就 %SystemRoot%\System32\cmd.exe。

    不再探测 Git Bash / WorkBuddy PortableGit / DSH niubash / PATH 上的 bash ——
    朋友机没有 bash，命令执行的行为不该取决于机器上装了什么。
    非 Windows（如真跑在 POSIX）返回 None，走 /bin/sh。
    """
    if os.name != 'nt':
        return None
    c = os.environ.get('COMSPEC')
    if c and os.path.isfile(c):
        return c
    c = os.path.join(os.environ.get('SystemRoot') or r'C:\Windows', 'System32', 'cmd.exe')
    return c if os.path.isfile(c) else 'cmd.exe'


def _run_tool(tdir, name, args, ctx=None):
    try:
        if name == 'list_dir':
            p, _kind = _resolve_read(tdir, args.get('path') or '.')
            if not p.exists():
                return 'ERROR: not found: %s' % p
            names = sorted(x.name + ('/' if x.is_dir() else '') for x in p.iterdir())
            return '\n'.join(names)[:MAX_TOOL_OUTPUT] or '(empty)'
        if name == 'read_file':
            p, _kind = _resolve_read(tdir, args.get('path') or '')
            if not p.is_file():
                return 'ERROR: not a file: %s' % p
            data = p.read_text(encoding='utf-8', errors='replace')
            if len(data) > MAX_READ:
                return data[:MAX_READ] + '\n...[truncated %d chars]' % (len(data) - MAX_READ)
            return data
        if name == 'write_file':
            p = _inside(tdir, args.get('path') or '')
            content = args.get('content')
            if content is None:
                content = ''
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(str(content), encoding='utf-8')
            return 'written %d chars to %s' % (len(str(content)), p.name)
        if name == 'subagent':
            return _run_subagent(tdir, args, ctx)
        if name == 'run_command':
            cmd = args.get('command') or ''
            try:
                to = int(args.get('timeout') or 300)
            except Exception:
                to = 300
            to = max(5, min(to, 900))
            env = os.environ.copy()
            env['PYTHONIOENCODING'] = 'utf-8'
            cmd_exe = _cmd_exe()
            if cmd_exe:
                # Windows：固定 cmd.exe /c。shell=True 在 Windows 就是 COMSPEC /c，
                # 引号与 && 的语义交给 cmd 自己，模型给的命令原样传下去。
                env['COMSPEC'] = cmd_exe
                p = subprocess.run(cmd, shell=True, cwd=str(tdir), capture_output=True,
                                   timeout=to, env=env, creationflags=_NO_WINDOW)
            else:
                p = subprocess.run(['/bin/sh', '-c', cmd], cwd=str(tdir), capture_output=True,
                                   timeout=to, env=env, creationflags=_NO_WINDOW)
            out = (p.stdout or b'').decode('utf-8', 'replace')
            err = (p.stderr or b'').decode('utf-8', 'replace')
            txt = 'exit=%s\n--- stdout ---\n%s\n--- stderr ---\n%s' % (p.returncode, out, err)
            if len(txt) > MAX_TOOL_OUTPUT:
                txt = txt[:MAX_TOOL_OUTPUT // 2] + '\n...[truncated]...\n' + txt[-MAX_TOOL_OUTPUT // 2:]
            return txt
        return 'ERROR: unknown tool %s' % name
    except subprocess.TimeoutExpired:
        return 'ERROR: command timed out after %s seconds' % args.get('timeout', 300)
    except Exception as e:
        return 'ERROR: %s: %s' % (type(e).__name__, e)


def _run_subagent(tdir, args, ctx):
    """在完全独立的上下文里跑一次子 agent：messages 只有可选 system + 本次 prompt，不传工具。"""
    ctx = ctx or {}
    calls = ctx.setdefault('subagent_calls', [])
    if len(calls) >= MAX_SUBAGENT_CALLS:
        return ('ERROR: subagent 调用次数已达上限（每次任务最多 %d 次）；'
                '若还要独立复审，请合并材料或改用同一轮内的复审方式。' % MAX_SUBAGENT_CALLS)
    prompt = str(args.get('prompt') or '')
    if not prompt.strip():
        return 'ERROR: subagent 需要非空的 prompt（要评审的材料请整段贴进去）'
    system = args.get('system')
    base = ctx.get('base') or ''
    key = ctx.get('key') or ''
    model = ctx.get('model') or ''

    # 从零构造 messages：绝不带主对话历史 / 工具输出 / 记忆
    messages = []
    if system and str(system).strip():
        messages.append({'role': 'system', 'content': str(system)})
    messages.append({'role': 'user', 'content': prompt})

    index = len(calls) + 1
    started = time.time()
    record = {'index': index, 'time': time.strftime('%Y-%m-%dT%H:%M:%S'), 'system': messages[0]['content'] if messages[0]['role'] == 'system' else '',
              'prompt': prompt, 'model': model, 'base_url': base, 'response': '', 'usage': None, 'error': ''}
    text = ''
    try:
        resp = chat(base, key, model, messages)          # 不传 tools：评审只读文字，不碰文件
        record['response'] = resp
        record['usage'] = resp.get('usage') if isinstance(resp, dict) else None
        msg = (resp.get('choices') or [{}])[0].get('message') or {}
        text = msg.get('content') or ''
        if not isinstance(text, str):
            text = str(text)
    except Exception as e:
        record['error'] = '%s: %s' % (type(e).__name__, e)
        _write_subagent_log(tdir, index, record)
        calls.append({'index': index, 'ok': False})
        return 'ERROR: subagent 调用失败：%s' % record['error']

    _write_subagent_log(tdir, index, record)
    calls.append({'index': index, 'ok': True})
    if not text.strip():
        return 'ERROR: subagent 没有返回文本（原始响应见 subagent-calls/subagent-%03d.json）' % index
    return text[:MAX_TOOL_OUTPUT]


def _write_subagent_log(tdir, index, record):
    """把每次 subagent 调用的完整上下文与响应落盘，供人工核对「是不是新上下文」。"""
    try:
        d = Path(tdir) / 'subagent-calls'
        d.mkdir(parents=True, exist_ok=True)
        (d / ('subagent-%03d.json' % index)).write_text(
            json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
    except Exception:
        pass


def chat(base, key, model, messages, tools=None, timeout=API_TIMEOUT):
    ll = _get_litellm()
    if ll is not None:
        try:
            kwargs = dict(model='openai/' + model, messages=messages, api_key=key,
                          api_base=base.rstrip('/'), timeout=timeout)
            if tools:
                kwargs['tools'] = tools
                kwargs['tool_choice'] = 'auto'
            resp = ll.completion(**kwargs)
        except Exception as e:
            raise RuntimeError('%s: %s' % (type(e).__name__, str(e)[:800]))
        if hasattr(resp, 'model_dump'):
            return resp.model_dump()
        if hasattr(resp, 'dict'):
            return resp.dict()
        return resp
    url = base.rstrip('/') + '/chat/completions'
    body = {'model': model, 'messages': messages, 'stream': False}
    if tools:
        body['tools'] = tools
        body['tool_choice'] = 'auto'
    data = json.dumps(body, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(url, data=data, headers={
        'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key, 'User-Agent': 'lecture-frontend-runner'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode('utf-8', 'replace')
    return json.loads(raw or '{}')


def run_custom_task(tdir, prompt, settings, emit):
    """跑一个任务。成功返回最终文本；失败抛异常（带可供 classify 的报错文本）。"""
    tdir = Path(tdir)
    base = (settings.get('custom_base_url') or '').strip()
    key = (settings.get('custom_api_key') or '').strip()
    model = (settings.get('model') or '').strip()
    if not base:
        raise RuntimeError('还没填 Base URL')
    if not key:
        raise RuntimeError('还没填 API Key')
    if not model:
        raise RuntimeError('还没选模型')

    system = ('你是一个能读写本地文件、运行命令的 agent。请使用提供的工具完成任务；'
              '工作目录就是当前任务目录（相对路径都相对它）。'
              'skill 根目录（只读，不能写）：%s；主入口 %s。'
              '你可以用 list_dir / read_file 读 skill 目录里的 SKILL.md、references/、assets/、templates/。'
              '需要一份与主对话完全独立的评审时，用 subagent 工具：它看不到这里的任何历史，'
              '你必须把要评审的材料整段贴进它的 prompt。'
              'run_command 在 Windows 上执行的是 cmd.exe，不是 bash：'
              '不要用 bash 专属写法（grep/sed/awk、$VAR、VAR=val cmd、反斜杠续行、用单引号把整条命令包起来）；'
              '一次 run_command 只发一条简单命令，要多步就多调用几次；'
              '跑 Python 脚本用完整解释器绝对路径 + 脚本绝对路径，例如 '
              '"C:\\...\\python.exe" "F:\\...\\script.py" --dir .' % (SKILL_ROOT, SKILL_ROOT / 'SKILL.md'))
    messages = [{'role': 'system', 'content': system}, {'role': 'user', 'content': prompt}]
    final_text = ''
    steps = 0
    ctx = {'base': base, 'key': key, 'model': model, 'tdir': tdir, 'emit': emit}
    while steps < MAX_STEPS:
        steps += 1
        resp = None
        last_exc = None
        for attempt in range(3):
            try:
                resp = chat(base, key, model, messages, tools=TOOLS)
                last_exc = None
                break
            except urllib.error.HTTPError as e:
                try:
                    body = e.read().decode('utf-8', 'replace')
                except Exception:
                    body = ''
                last_exc = RuntimeError('HTTP %s: %s' % (e.code, (body or '')[:600]))
                if e.code in (408, 409, 425, 429, 500, 502, 503, 504) and attempt < 2:
                    time.sleep(3 * (attempt + 1))
                    continue
                break
            except Exception as e:
                last_exc = e
                es = str(e)
                if any(k in es for k in ('AuthenticationError', 'BadRequestError', 'NotFoundError',
                                         'PermissionDeniedError', 'insufficient', 'quota', '额度', '余额')):
                    break
                if attempt < 2:
                    time.sleep(3 * (attempt + 1))
                    continue
                break
        if resp is None:
            raise RuntimeError(str(last_exc))
        try:
            msg = resp['choices'][0]['message']
        except Exception:
            raise RuntimeError('模型返回格式不对：%s' % str(resp)[:500])
        content = msg.get('content') or ''
        tool_calls = msg.get('tool_calls') or []
        blocks = []
        if content:
            blocks.append({'type': 'text', 'text': content})
        for tc in tool_calls:
            fn = tc.get('function') or {}
            try:
                arg_obj = json.loads(fn.get('arguments') or '{}')
            except Exception:
                arg_obj = {}
            blocks.append({'type': 'tool_use', 'name': fn.get('name') or '', 'input': arg_obj})
        emit({'type': 'assistant', 'message': {'content': blocks}, 'step': steps})
        if tool_calls:
            messages.append({'role': 'assistant', 'content': content or '', 'tool_calls': tool_calls})
            for tc in tool_calls:
                fn = tc.get('function') or {}
                name = fn.get('name') or ''
                try:
                    args = json.loads(fn.get('arguments') or '{}')
                except Exception:
                    args = {}
                result = _run_tool(tdir, name, args if isinstance(args, dict) else {}, ctx)
                emit({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': tc.get('id'),
                                                                'content': str(result)[:400]}]}})
                messages.append({'role': 'tool', 'tool_call_id': tc.get('id'), 'content': str(result)})
            continue
        final_text = content
        break
    if steps >= MAX_STEPS and not final_text:
        raise RuntimeError('步数超限（%d 步）还没完成' % MAX_STEPS)
    emit({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': final_text[:1000]})
    return final_text


def verify_tools(base, key, model, timeout=120):
    """「使用」前验证：这个模型能不能真的调工具。返回 (ok, raw_error)。"""
    tools = [{'type': 'function', 'function': {
        'name': 'list_dir', 'description': 'List files in the current directory.',
        'parameters': {'type': 'object', 'properties': {}, 'required': []}}}]
    try:
        resp = chat(base, key, model, [{'role': 'user', 'content': '请调用 list_dir 工具列出当前目录，然后告诉我结果。'}],
                    tools=tools, timeout=timeout)
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode('utf-8', 'replace')
        except Exception:
            body = ''
        return False, 'HTTP %s: %s' % (e.code, body[:500])
    except Exception as e:
        return False, str(e)
    try:
        msg = resp['choices'][0]['message']
    except Exception:
        return False, '返回格式不对：%s' % str(resp)[:300]
    if msg.get('tool_calls'):
        return True, ''
    return False, '这个模型没有返回工具调用（可能不支持工具调用 / function calling）'

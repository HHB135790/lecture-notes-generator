# -*- coding: utf-8 -*-
"""把各种接入返回的原始报错翻译成"人话 + 下一步"的规则表。

纯程序：只做正则匹配，不调用任何 AI / agent。测试接口、启用接口、
任务失败时都用这里的 classify()。
"""

import re

# (code, title, hint, regex)
RULES = [
    ('AUTH_INVALID',
     'Key 无效或被拒',
     '检查 Key 是否填对；或去 DeepSeek 后台确认这把 Key 还有没有效。',
     r'authentication fails|invalid api key|api key.{0,12}invalid|http[^\n]{0,10}401|status[^\n]{0,6}401|\b401\b|unauthori[sz]ed'),
    ('WB_LOGIN_EXPIRED',
     'WorkBuddy 还没登录，或者登录过期了',
     '到「1 · 接入」里重新登录 WorkBuddy。',
     r'authentication required|please use /login|login expired|未登录|请.{0,4}登录'),
    ('QUOTA',
     '额度 / Token 用完了',
     '到对应平台充值，或换一个有额度的接入 / 模型，然后再来一次（已经生成的文件还留在任务目录里）。',
     r'insufficient.{0,20}(quota|balance|credit)|quota.{0,12}(exceed|exhaust|limit|used up)|insufficient_quota|exceed(?:ed|s|ing)?.{0,24}(?:quota|credit|limit|balance)|(?:credit|usage).{0,12}(?:exceeded|exhausted|used up|depleted)|credit balance|out of (?:quota|credits)|payment required|余额不足|额度不足|额度不够|额度用完|额度.{0,4}(?:已)?(?:用完|用尽|耗尽)|配额.{0,4}(?:已)?(?:用完|用尽|耗尽|不足|超限)|积分.{0,8}(?:不足|不够|用完|用尽|耗尽|没了|没有|归零|为零)|积分.{0,4}已?用完|token.{0,6}不够|budget.{0,10}exceed|欠费|钱不够'),
    ('RATE_LIMIT',
     '请求太频繁，被限流了',
     '等半分钟再试一次；还不行就换一个接入。',
     r'rate.?limit|too many requests|\b429\b|请求过于频繁|请求太频繁|限流'),
    ('CONTEXT_FULL',
     '这次对话的上下文太长，塞不下了',
     '换一个上下文窗口更大的模型，或者把课件拆小一点再试。',
     r'context.{0,20}(length|window)|maximum context|too many tokens|contextwindowexceeded|上下文.{0,6}(过长|超)|超出.{0,8}上下文'),
    ('MODEL_UNKNOWN',
     '这个模型名它不认识',
     '换一个列表里有的模型，或者选 auto。',
     r'unknown model|model.{0,20}(not.{0,6}found|not.{0,6}support|invalid|does not exist)|invalid model|不支持的模型|未知模型|please use --model|valid model|service info not found'),
    ('NO_CLI',
     '找不到工作程序',
     'WorkBuddy / DSH 可能升级后换了目录，需要更新它们的路径。',
     r'找不到 workbuddy|cannot find module|no such file.{0,20}codebuddy|enoent.{0,20}codebuddy|找不到 workbuddy 的'),
    ('NO_KEY',
     '还没填 Key',
     '到「1 · 接入」里把 Key 填上。',
     r'还没填 key|未填 key|no api key'),
    ('NO_BASE_URL',
     '还没填 Base URL',
     '把服务商的 Base URL 填上（例如 MiniMax：https://api.minimaxi.com/v1）。',
     r'还没填 base url'),
    ('TOOL_UNSUPPORTED',
     '这个模型不支持工具调用',
     '换一个支持 function calling 的模型（比如 MiniMax 的 M2/M4 系列、GLM 的 5 系）。',
     r'没有返回工具调用|不支持工具调用|function calling'),
    ('TIMEOUT',
     '等太久了，超时',
     '检查下网络或稍后再试一次。',
     r'timed? ?out|timeout|超时'),
    ('NETWORK',
     '连不上服务器',
     '检查下网络（或代理）后再试。',
     r'unable to connect|econnrefused|enotfound|getaddrinfo|network|connect.{0,16}(fail|refused|error)|connection (refused|reset|error)|无法连接|连不上'),
    ('NO_OUTPUT',
     '跑完了，但没找到讲义文件',
     '打开任务目录看看是不是名字不对，或者重新生成一次。',
     r'没找到.{0,6}讲义|no output|未找到交付'),
    ('TEST_FAILED',
     '测试没通过',
     '看看下面这句原始报错；改好接入后再测一次。',
     None),
]


def classify(raw, provider=''):
    """返回 {'code','title','hint'}。认不出来归 UNKNOWN。"""
    s = str(raw or '').strip()
    for code, title, hint, pat in RULES:
        if pat and re.search(pat, s, re.I):
            if code == 'RATE_LIMIT':
                # 服务端有时会明确给出重置时间（「将在 2026-12-17 21:34:58 UTC+8 重置」），把它带进提示里
                m = re.search(r'将在\s*([^，。,]+?)\s*重置', s)
                if m:
                    hint = '服务端给的额度重置时间是 %s；到点再测，或者换一个接入 / 模型。' % m.group(1).strip()
                if provider == 'workbuddy':
                    hint = '这是当前 WorkBuddy 账号对这个模型的限流（有些账号/套餐只放行混元系列，换同账号其它模型可能也一样）。可以先改用 hy4flash-free 等混元模型，或换一个 WorkBuddy 账号 / 自定义 API / DSH。'
            elif code == 'QUOTA' and provider == 'workbuddy':
                hint = '当前 WorkBuddy 账号的积分 / 免费额度用完了（或这个模型不在你的套餐里）。等额度恢复、换一个有额度的账号，或先用 hy4flash-free / 自定义 API / DSH 把讲义做完。'
            return {'code': code, 'title': title, 'hint': hint}
    return {
        'code': 'UNKNOWN',
        'title': '出错了',
        'hint': '把任务号或下面这段原始报错发给开发者。',
    }


# 给前端看的"接入未配置"概念，不走原始报错
def not_configured(provider=''):
    if provider == 'api_key':
        return {'code': 'NO_KEY', 'title': '还没填 Key', 'hint': '到「1 · 接入」里把 Key 填上。'}
    if provider == 'workbuddy':
        return {'code': 'WB_NOT_LOGGED_IN', 'title': 'WorkBuddy 还没登录',
                'hint': '到「1 · 接入」里点「登录 WorkBuddy」。'}
    if provider == 'custom':
        return {'code': 'NO_CUSTOM', 'title': '还没配好自定义 API',
                'hint': '到「1 · 接入」里把 Base URL 和 Key 填好，保存并测试。'}
    return {'code': 'NOT_CONFIGURED', 'title': '还没接入', 'hint': '先到「1 · 接入」里配置。'}

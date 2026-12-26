# 桌面版（ LectureNotes.exe ）

## ⚠️ 发布前必查清单（2026-12-17 彬定）

**只要彬说「准备打包发出去 / 发给别人 / 发布」，先把这一页念给他，逐项确认：**

- [ ] **自带 Python 解释器（最关键）**：现在的 exe 靠本机 DSH 的 bundled python 跑 skill 脚本；客户机没有 DSH/Python 时要把便携 Python 3.12 + skill 依赖（python-docx、Pillow、pypdf、numpy、openpyxl 等按需）打进包，并把 `server.PY` 指过去。
- [ ] **模型接入**：LiteLLM（`runtime/pydeps`，约 394 MB，`--collect-all litellm`）在冻结包中能 import、能真连自定义 API（目前只 mock 验过；真 MiniMax Key 未验）。
- [ ] **窗口壳**：现为 Edge `--app=` 模式（需系统有 Edge）；可换 WebView2/WinForms 或自带内核；加单实例、图标、标题、关于页。
- [ ] **代码签名 / SmartScreen**；版本号。
- [ ] **脱敏**：`settings.json`、`connection_tests.json`、`workbuddy_auth.json`、`runtime/`、`edge-app-profile`、`tasks/`、`.dsh` token 都不进包；首次打开是空白配置。
- [ ] **全新机器验收**：无 DSH、无 Python、无本机 runtime：解压 → 填自己的 Key → 测试 → 使用 → `课件14.pdf` 完整出讲义（Word/PDF），gate 13/13。
- [ ] **skill 版本**：分支 `skill/` 还是 v4.3.6 基线（主 skill 已 v4.4.x），打包前先合并/同步。
- [ ] 可选：开机自启、托盘、在线更新、卸载、许可证说明（LiteLLM 等）。

## 用户怎么用

1. 解压 `dist\LectureNotes-win64.zip`，得到 `LectureNotes\LectureNotes.exe` 与 `_internal\`。
2. 双击 `LectureNotes.exe`：会弹出一个「讲义生成器」窗口（Edge 的 app 模式窗口，没有地址栏），本地服务同时在后台起。
3. 第一次打开：点右上角 ⚙ 模型设置 → 第 1 栏填自己的 API（DeepSeek Harness / DeepSeek API Key / WorkBuddy / 自定义 API：Base URL + Key + 模型）→ 第 2 栏测试 → 第 3 栏选模型点「使用」。
4. 拖课件 → 开始生成 → 七段进度 → 下载讲义。
5. 关闭窗口 = 本地服务一起停。

- 运行数据放在 `%LOCALAPPDATA%\LectureNotes\runtime`（写不了就退到 `%USERPROFILE%\LectureNotes\runtime`，再不行就放 exe 旁边的 `runtime\`）。
- 需要系统里有 Microsoft Edge（Win10/11 自带）。

## 开发时怎么跑

```bash
python skill/frontend/desktop.py              # 起服务 + 弹窗口（用 runtime/ 下的现有数据）
python skill/frontend/desktop.py --check      # 只起服务自检，不弹窗
python skill/frontend/desktop.py --port 8765  # 指定端口
```

依赖：`runtime/pydeps`（LiteLLM 等）已存在时自动加到 sys.path。

## 怎么重新打包（PyInstaller）

需要 `runtime/pydeps` 里有 PyInstaller 与 LiteLLM。在本机（用 DSH 自带的 Python）：

```bash
export PYTHONPATH="<project-dir>/runtime/pydeps"
python -m PyInstaller --noconfirm --onedir --windowed --name LectureNotes \
  --distpath runtime/dist --workpath runtime/build --specpath runtime/buildspec \
  --paths skill/frontend --paths runtime/pydeps \
  --hidden-import server --hidden-import agent_runner --hidden-import error_rules \
  --hidden-import litellm --collect-all litellm \
  --add-data "<project-dir>/skill;app" \
  "<project-dir>/skill/frontend/desktop.py"
```

产物：`runtime/dist/LectureNotes/LectureNotes.exe`（onedir，约 380 MB）。

## 已知限制（还没做的）

- 打包后的 exe 里，`server.PY` 会优先用本机 DSH 的 bundled python（路径存在时）；如果目标机器没有 DSH / Python，
  skill 的脚本（build_docx.py / verify.py 等）没有解释器可跑 → 需要把便携 Python 一起打进包里，或者要求机器已装 Python 与依赖。
- 窗口是 Edge 的 `--app=` 模式（不用浏览器标签页，但没有自己的图标和标题栏样式）；pywebview 在本机因 pythonnet 加载 .NET 失败，没用成。
- 没有代码签名；别的机器第一次运行可能会被 SmartScreen 提示。
- 还没做单实例限制 / 开机自启。

# 讲义生成器（Lecture Notes Generator）

把**课件（PDF / PPTX）**变成逐页对应的中文详细讲义，也可以**不给课件**，只写一个想学的知识点，让它从零讲起。支持导出 Word（DOCX）和 PDF。

Windows 本地小工具：本地 Python 服务 + Microsoft Edge 应用窗口，讲义由 Agent 在后台生成；文件不出这台电脑（除调用模型/更新检查外）。


## 效果预览：一页课件 → 一页中文讲义

![原 PPT（左）→ 生成的讲义（右）｜2026.12.26.14 实测](docs/before-after-demo.png)

左：4 页英文微积分测试课件 `test-kejian14.pdf` 的第 1 页；右：生成讲义中对应的页。公式真排版（PDF MathML / Word 原生 OMML）、原题保留、中文逐页讲解；使用 `2026.12.26.14` 版真实生成，Word + PDF 均产出，机器门禁 15/15 PASS，独立评审 0 条必须改。

## 主要功能

- **P.x 有课件**：按 PDF/PPTX 页序逐页写；每页按功能选「解释课件内容 / 推导 / 做一遍」；课件原题原样保留。
- **K.x 无课件**：按 K.1、K.2… 学习台阶写；每个核心 K 点四块：先弄明白 → 讲解例题 → 推导 → 做一遍；讲解例题与做一遍必须是两道不同的题。
- **公式真排版**：所有数学公式用 LaTeX（`$...$` / `$$...$$`），PDF 输出 MathML，Word 输出原生 OMML 公式；分数上下横线、`\lim` 下标在正下方、根号/上下标正常。支持 `aligned` 多行对齐与化学式 `\ce{}` / `\pu{}`（KaTeX + mhchem，如 `\ce{2H2 + O2 -> 2H2O}`、可逆/条件箭头、沉淀气体符号）。
- **符号解释与自拟题标识**：公式里所有符号首现要求中文解释（如 `$o(x^3)$` 小 o 记号）；讲解例题/变式/自测若是自拟题会标「自编例题 / 自编变式 / 自测题」，不冒充课件原题；前端也有自拟题提示。
- **模型接入**：WorkBuddy 账号登录（支持自动刷新登录）、自定义 OpenAI 兼容 API、DeepSeek API Key（需要本机有 DSH 命令行）；本机已登录 DeepSeek Harness 时可经用户显式允许读取登录状态后接入。
- **原生通知与后台更新检查**：任务结束提醒；打开页面后后台检查更新（可在 `skill/updater/config.json` 配置更新源），有新版本在页头提示，用户确认后下载更新包并做 SHA256 校验（只下载，不自动运行）。
- **其他**：任务历史/清理、下载与打开文件夹、大文件/长输入时的积分额度提醒、生成中途积分/额度/限流报错提示。

## 目录

```
skill/                     讲义技能（模板、规范、门禁、排版脚本、字体/图标与网页前端）
  assets/                  排版与检查脚本：md2html.py / build_docx.py / mathrender.py / gate.py / verify.py ...
  assets/_vendor/          离线公式依赖（latex2mathml、mathml2omml、KaTeX+mhchem；各自 LICENSE）
  frontend/                server.py / desktop.py / index.html / icon/（本地网页与桌面包装）
  references/ templates/   讲义体例与模板
  updater/                 插入式更新器（core.py、version.json、config.json、README.md、test_updater.py）
  SKILL.md                 讲义总规范
packaging/                  Windows 安装器（Inno Setup）与更新包/更新源构建脚本
  lecture_notes.iss         Inno Setup 脚本
  build_update_patch.py     生成更新补丁 zip
  build_update_feed.py      生成 latest.json 与发布目录
  update_patch/             apply-update.bat / apply-update.ps1 与说明
  uninstall_*               卸载入口启动壳
```

**未包含**（在本地构建/安装时生成或分发）：Python 便携运行时、Node 运行时、`runtime/`（设置/Key/登录态/任务/历史讲义）、`dist/`（安装包/补丁）、开发日志与交接文档。

## 使用

从 Releases 下载最新 `LectureNotes-*-setup.exe` 安装：免管理员，默认装到 `%LOCALAPPDATA%\LectureNotes`。首次打开会显示使用说明并引导配置模型（WorkBuddy 登录 / 自定义 API / DeepSeek API Key）。详见安装目录里的 `README.txt` 与 `使用说明.txt`。

从源码运行（需要本机 Python 3.10+ 与 Edge；`python-docx`、`lxml` 等依赖见脚本头部）：
```
python skill/frontend/desktop.py
```
没有 Edge 时也可用浏览器打开 `http://127.0.0.1:8765/`（具体端口见服务启动日志）。

## 更新机制

`skill/updater/` 是一个与讲义内容解耦的插入式更新器，见 `skill/updater/README.md`。

- 版本文件：`skill/updater/version.json`
- 更新源配置：`skill/updater/config.json` 的 `feed_url`（指向一个静态 `latest.json`；可用环境变量 `LECTURE_UPDATE_FEED` 覆盖）
- `latest.json` 可列出 `patch`（补丁 zip）和/或 `full`（完整安装包）两个资产，每个带 `url / sha256 / size / name`
- 客户端打开页面后后台检查（页头也有「检查更新」按钮）；有新版本显示「发现新版本」；点开可看更新说明并下载，下载后校验大小与 SHA256 保存到 `runtime/updates/`；补丁下载校验完成后可点「立即更新并重启」，由外部脚本自动应用补丁并重新打开新版（完整安装包需手动运行；设置与历史讲义保留）。版本升级后首次启动会自动清理旧的更新包/解压临时目录，旧备份只保留最新一个。
- 发布新版本：更新内容 → 改 `skill/updater/version.json` → 构建安装包/补丁（`packaging/build_update_patch.py` 等）→ `python packaging/build_update_feed.py --version ... --base-url ... --note ...` 生成 `dist/update-feed/` → 上传到任意 HTTPS 静态空间/GitHub Releases，并让 `feed_url` 指向它的 `latest.json`。

> 更新包中的补丁应用脚本与完整安装器都不会删除 `runtime/`。

## 构建安装包

需要 Windows + [Inno Setup 6](https://jrsoftware.org/isinfo.php)。把便携 Python、Node 及 `skill/` 等组装成干净 release 目录 `runtime/_release_build/LectureNotes-friend` 后：
```
ISCC.exe packaging\lecture_notes.iss
```
产物在 `dist/`。本仓库不包含 Python/Node 运行时二进制与个人配置；构建机需按目标机器自行准备便携运行时（并遵守各自许可证）。

## 第三方组件

本项目使用/分发了若干第三方开源组件，仅列出主要项；具体许可见各组件自带 LICENSE 文件或 `THIRD_PARTY_NOTICES.md`。

- Python（PSF License）、Node.js（MIT）
- python-docx（MIT）、lxml（BSD-3-Clause）、PyMuPDF（AGPL-3.0）、Pillow、numpy 等
- latex2mathml 3.81.1（MIT）、mathml2omml 0.0.2（MIT）
- KaTeX 0.19.x + mhchem（MIT）、abcjs（MIT）、world-atlas（ISC）等 figkit 依赖

本项目为独立工具，与上述组件作者无隶属或背书关系。模型服务的使用受对应服务条款约束。

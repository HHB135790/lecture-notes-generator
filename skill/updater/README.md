# 插入式更新器（skill/updater）

独立的「检测更新 + 下载 + 校验」模块。它不知道讲义/公式/skill 内容是什么；升级内容对它来说就是清单里的一个压缩包。宿主（server.py + index.html）只接了一根细线：`/api/update/check`、`/api/update/status`、`/api/update/download` 和页头一个更新药丸/弹窗。内容怎么改，更新器都不用动。

## 文件

- `core.py`：纯标准库核心（版本比较、读清单、下载、SHA256/大小校验）
- `version.json`：**当前程序版本**（如 `2026.12.26.1`）；发新版前先改这里再打包
- `config.json`：`feed_url`（发布源地址）、超时等。`feed_url` 为空时后台自检直接静默返回，不发任何网络请求
- `test_updater.py`：本地 HTTP 假发布源单测（9 项）

环境变量 `LECTURE_UPDATE_FEED` 可临时覆盖 `feed_url`（测试/内网部署用）。

## 版本清单 latest.json

```json
{
  "version": "2026.12.26.2",
  "published_at": "2026-12-26T21:00:00+08:00",
  "notes": ["本次更新了什么"],
  "assets": {
    "patch": {"url": "https://example.com/feed/LectureNotes-update-20261226.zip", "sha256": "...64位hex...", "size": 1234567, "name": "LectureNotes-update-20261226.zip"},
    "full":  {"url": "https://example.com/feed/LectureNotes-1.0.0-setup.exe", "sha256": "...", "size": 145180449, "name": "LectureNotes-1.0.0-setup.exe"}
  }
}
```

- 版本号按数字段比较（`2026.12.26.2` > `2026.12.26.1`；`1.0.10` > `1.0.9`）。
- 有 `patch` 优先显示补丁；没有就显示 `full`；两个都写就两个按钮都给。
- URL 必须 https（本机回环 `127.0.0.1/localhost` 的 http 仅供本地测试；或 config `allow_http: true` 仅限可信内网）。
- 每个 asset 必须有合法 SHA256，下载先写 `.part`，大小+SHA256 全部对上才改成正式文件；失败不会留下半成品，也不会破坏旧版本。

## 后台自检与下载

- 打开页面后约 1.6 秒，前端异步请求 `/api/update/check`；**不阻塞生成**，检查失败/没有网络时静默忽略。
- 页头另有手动 **「检查更新」** 按钮：点击立即检查；有更新直接弹出更新说明与下载按钮；已是最新会提示「已是最新版本」及当前版本号；失败提示原因。
- 清单版本比当前 `version.json` 新 → 页头出现「发现新版本 vX」药丸；点开看更新说明 + 下载按钮。
- 点下载 → `/api/update/download` 后台线程下载到 `runtime/updates/`，前端轮询进度；完成后显示文件路径与 **「立即更新并重启」** 按钮。点击后 `/api/update/apply` 解压补丁到 staging，由 `skill/frontend/update_restart.ps1` 等主窗口进程退出、自动应用补丁并重新启动生成器；`desktop.py` 监听 `runtime/update_restart.flag` 关闭窗口退出。失败时仍可手动解压双击 `apply-update.bat`。
- 当前只做检测/下载/校验；应用更新仍用补丁包里的 `apply-update.bat` 或完整安装包覆盖安装（都保留 `runtime` 用户数据）。下载文件不会自动执行。

## 发布（内容怎么变都行）

1. 改内容（公式、模板、skill、文档、甚至 python/tools 等任意文件）。
2. 若改的是 `skill/`、README、使用说明、卸载入口：运行 `python packaging/build_update_patch.py` 生成新补丁 zip（改的是 Python/Node 等其它文件就出完整安装包 `dist\\LectureNotes-1.0.0-setup.exe`；清单里放 `full` 即可）。
3. 把 `skill/updater/version.json` 改成新版本号，重新构建安装包/补丁（这样新装的用户当前版本才等于新版本号）。
4. 运行 `python packaging/build_update_feed.py --version 新版本 --base-url 你的发布地址 --note "更新说明"`，生成 `dist/update-feed/latest.json` 与要上传的附件。
5. 把 feed 目录（或附件 + latest.json）上传到任意**公网可访问的静态空间**：GitHub Releases/Pages、Gitee、对象存储、自己的服务器都行。把 `latest.json` 的 URL 填进 `skill/updater/config.json` 的 `feed_url`（或它指向的发布版安装包里的配置）；重新打一次安装包/补丁让客户端带上这个地址。之后发新版只需更新远端 `latest.json` 与附件——客户端无需改动，打开就会自检。
6. `latest.json` 本身不缓存（no-store）；如果平台 CDN 缓存强，给 feed 地址加查询参数或设置短缓存。

> 注：远程上传/账号凭据不属于本项目；`build_update_feed.py` 只负责生成可直接上传的 feed 目录和清单。

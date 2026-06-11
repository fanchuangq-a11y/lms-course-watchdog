# LMS Course Watchdog / 课程守望台

## 中文说明

课程守望台是一个本地课程自动化看板和巡检工具，用来观察远程 LMS bot 的运行状态、课程进度和异常标记。

### 功能

- 在本地网页中展示课程完成进度。
- 将远程 bot 状态代理到本地看板。
- 巡检 `lms-bot` 是否仍在运行。
- 检测不可靠完成标记，例如 `跳过`、`超时`、`播放错误`。
- 当 bot 停止时尝试自动启动。
- 使用 `.env.local` 保存本机运行配置，避免把服务器信息和密码提交到 Git。

### 本地启动

复制环境变量示例文件，并填入自己的服务器信息：

```powershell
Copy-Item .env.local.example .env.local
```

启动本地看板：

```powershell
.\start-dashboard.ps1
```

打开：

```text
http://127.0.0.1:3110
```

启动巡检：

```powershell
.\start-monitor.ps1
```

### 文件说明

- `index.html` - 本地看板界面。
- `server.mjs` - 本地 HTTP 服务和远程状态代理。
- `remote-tools.py` - 通过 SSH 检查和控制远程 bot 的工具。
- `monitor-lms.py` - 定时巡检脚本。
- `start-dashboard.ps1` - 看板启动脚本。
- `start-monitor.ps1` - 巡检启动脚本。
- `homework_exam_summary.md` - 作业和考试内容整理。

### 安全说明

不要提交 `.env.local`。它用于保存服务器地址、账号和密码，已经被 `.gitignore` 忽略。

## English

LMS Course Watchdog is a local dashboard and watchdog utility for monitoring a remote LMS automation bot, course progress, and unreliable completion states.

### Features

- Displays course progress in a local dashboard.
- Proxies remote bot status into a local page.
- Monitors whether `lms-bot` is running.
- Detects unreliable completion markers such as skipped, timeout, or playback-error states.
- Attempts to restart the bot when it is stopped.
- Keeps local runtime secrets out of Git by using `.env.local`.

### Local Setup

Copy the example environment file and fill in your own server details:

```powershell
Copy-Item .env.local.example .env.local
```

Start the dashboard:

```powershell
.\start-dashboard.ps1
```

Open:

```text
http://127.0.0.1:3110
```

Start the watchdog monitor:

```powershell
.\start-monitor.ps1
```

### Files

- `index.html` - local dashboard UI.
- `server.mjs` - local HTTP server and remote status proxy.
- `remote-tools.py` - SSH helpers for checking and controlling the remote bot.
- `monitor-lms.py` - periodic watchdog monitor.
- `start-dashboard.ps1` - dashboard launcher.
- `start-monitor.ps1` - monitor launcher.
- `homework_exam_summary.md` - organized homework and exam notes.

### Security

Do not commit `.env.local`. It contains server credentials and is ignored by Git.

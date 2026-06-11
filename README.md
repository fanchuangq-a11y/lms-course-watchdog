# LMS Course Watchdog

Local dashboard and watchdog scripts for monitoring LMS course automation.

## What It Does

- Shows course progress in a local dashboard.
- Proxies remote bot status into a local page.
- Monitors whether the LMS bot is running.
- Detects unreliable completion markers such as skipped, timeout, or playback-error states.
- Restarts the bot when it is stopped.
- Keeps local runtime secrets out of Git by using `.env.local`.

## Local Setup

Copy the example environment file and fill in your own server details:

```powershell
Copy-Item .env.local.example .env.local
```

Then start the dashboard:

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

## Files

- `index.html` - local dashboard UI.
- `server.mjs` - local HTTP server and API proxy.
- `remote-tools.py` - SSH helpers for checking and controlling the remote bot.
- `monitor-lms.py` - periodic watchdog monitor.
- `start-dashboard.ps1` - dashboard launcher.
- `start-monitor.ps1` - monitor launcher.
- `homework_exam_summary.md` - organized homework and exam notes.

## Security

Do not commit `.env.local`. It contains server credentials and is ignored by Git.

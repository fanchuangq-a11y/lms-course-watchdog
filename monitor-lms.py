import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "monitor-state.json"
REMOTE_TOOL = ROOT / "remote-tools.py"


def load_env_file():
    env_path = ROOT / ".env.local"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


load_env_file()

CHECK_INTERVAL_SECONDS = int(os.environ.get("LMS_MONITOR_INTERVAL", "60"))
STALE_SECONDS = int(os.environ.get("LMS_MONITOR_STALE_SECONDS", "900"))
REMOTE_STATUS_URL = os.environ.get("REMOTE_STATUS_URL", "")
BAD_MARKERS = ("跳过", "超时", "播放错误", "(skip)", "timeout", "error")


try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def write_state(payload):
    payload["checkedAt"] = now_iso()
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_FILE)


def run_remote(action, timeout=150):
    proc = subprocess.run(
        [sys.executable, str(REMOTE_TOOL), action],
        cwd=str(ROOT),
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or f"remote action failed: {action}").strip())
    return json.loads(proc.stdout)


def parse_status(data):
    courses = data.get("courses") or []
    current = data.get("current") or {}
    xingshi = next((c for c in courses if c.get("name") == "形势与政策"), None)
    done = xingshi.get("done", 0) if xingshi else 0
    total = xingshi.get("total", 0) if xingshi else 0
    chapters = xingshi.get("chapters") or [] if xingshi else []
    bad = [title for title in chapters if any(marker in str(title) for marker in BAD_MARKERS)]
    return {
        "xingshiDone": done,
        "xingshiTotal": total,
        "currentTitle": current.get("title") or "",
        "currentCourse": current.get("course") or "",
        "currentProgress": current.get("progress"),
        "badMarkers": bad,
    }


def parse_remote_state(data):
    bot_state = data.get("botState") or {}
    restart = data.get("restartPolicy") or {}
    return {
        "botRunning": bot_state.get("Running") is True,
        "botStatus": bot_state.get("Status") or "unknown",
        "restartPolicy": restart.get("Name") or "unknown",
        "startedAt": bot_state.get("StartedAt"),
        "finishedAt": bot_state.get("FinishedAt"),
    }


def parse_logs(data):
    lines = data.get("lines") or []
    recent_text = "\n".join(lines[-80:])
    running = bool(re.search(r"💓|等待外部资源|▶|已看完|最终上报|完成", recent_text))
    fatal = bool(re.search(r"FATAL|Traceback|Unhandled|ECONN|容器退出|播放出错", recent_text, re.I))
    return {
        "recentLines": lines[-50:],
        "activeLogSignals": running,
        "fatalLogSignals": fatal,
    }


def load_previous():
    if not STATE_FILE.exists():
        return {}
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def check_once():
    previous = load_previous()
    issues = []
    actions = []

    status_raw = run_remote("status", timeout=90)
    logs_raw = run_remote("logs", timeout=90)

    # Remote dashboard has the clearest course counters.
    import urllib.request

    if not REMOTE_STATUS_URL:
        raise RuntimeError("Set REMOTE_STATUS_URL in the environment before running the monitor.")
    with urllib.request.urlopen(REMOTE_STATUS_URL, timeout=20) as response:
        dashboard_raw = json.loads(response.read().decode("utf-8", errors="replace"))

    course = parse_status(dashboard_raw)
    remote = parse_remote_state(status_raw)
    logs = parse_logs(logs_raw)
    course_complete = course["xingshiTotal"] > 0 and course["xingshiDone"] >= course["xingshiTotal"]

    if not remote["botRunning"] and not course_complete:
        issues.append("bot_not_running")
        run_remote("start", timeout=90)
        actions.append("started_lms_bot")
        status_raw = run_remote("status", timeout=90)
        remote = parse_remote_state(status_raw)

    if course["badMarkers"]:
        issues.append("bad_completion_markers")

    last_done = previous.get("course", {}).get("xingshiDone")
    last_change = previous.get("lastProgressChangeAt") or now_iso()
    if last_done != course["xingshiDone"]:
        last_change = now_iso()

    try:
        last_ts = datetime.fromisoformat(last_change.replace("Z", "+00:00"))
        stale_for = (datetime.now(timezone.utc) - last_ts).total_seconds()
    except Exception:
        stale_for = 0

    if remote["botRunning"] and not course_complete and not logs["activeLogSignals"]:
        issues.append("no_recent_activity_signal")
    if logs["fatalLogSignals"]:
        issues.append("fatal_log_signal")
    if remote["botRunning"] and not course_complete and stale_for > STALE_SECONDS:
        issues.append("progress_stale")

    health = "ok" if not issues else "needs_attention"
    payload = {
        "ok": True,
        "health": health,
        "issues": issues,
        "actions": actions,
        "lastProgressChangeAt": last_change,
        "course": course,
        "remote": remote,
        "logs": logs,
    }
    write_state(payload)
    return payload


def main():
    once = "--once" in sys.argv
    while True:
        try:
            payload = check_once()
            print(f"{payload['checkedAt']} {payload['health']} {payload['course']['xingshiDone']}/{payload['course']['xingshiTotal']}", flush=True)
        except Exception as exc:
            write_state({"ok": False, "health": "monitor_error", "issues": ["monitor_error"], "error": str(exc)})
            print(f"{now_iso()} monitor_error {exc}", flush=True)
        if once:
            return
        time.sleep(CHECK_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()

import base64
import json
import os
import sys
from pathlib import Path

temp_paramiko = Path(os.environ.get("TEMP", "")) / "codex-py-ssh"
if temp_paramiko.exists():
    sys.path.insert(0, str(temp_paramiko))

import paramiko

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def load_env_file():
    env_path = Path(__file__).resolve().parent / ".env.local"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


load_env_file()

HOST = os.environ.get("LMS_HOST", "")
USER = os.environ.get("LMS_USER", "root")
PASSWORD = os.environ.get("LMS_PASSWORD", "")


def connect():
    if not HOST or not PASSWORD:
        raise RuntimeError("Set LMS_HOST and LMS_PASSWORD in the environment before running remote tools.")
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(HOST, username=USER, password=PASSWORD, timeout=20)
    return client


def run(client, command, timeout=90):
    stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
    out = stdout.read().decode("utf-8", errors="replace")
    err = stderr.read().decode("utf-8", errors="replace")
    code = stdout.channel.recv_exit_status()
    return {"code": code, "stdout": out, "stderr": err}


def node_exec(script):
    encoded = base64.b64encode(script.encode("utf-8")).decode("ascii")
    return f"docker exec lms-dl node -e 'eval(Buffer.from(\"{encoded}\",\"base64\").toString())'"


def status(client):
    command = (
        "docker ps -a --filter name=lms --format "
        "'{{.Names}}\\t{{.Image}}\\t{{.Status}}\\t{{.Ports}}'; "
        "echo __INSPECT__; "
        "docker inspect lms-bot --format "
        "'{{json .State}}\\n{{json .HostConfig.RestartPolicy}}' 2>/dev/null || true"
    )
    result = run(client, command)
    parts = result["stdout"].split("__INSPECT__\n", 1)
    rows = []
    for line in parts[0].splitlines():
        fields = line.split("\t")
        if len(fields) >= 4:
            rows.append({"name": fields[0], "image": fields[1], "status": fields[2], "ports": fields[3]})
    inspect_text = parts[1] if len(parts) > 1 else ""
    inspect_lines = inspect_text.replace("\\n", "\n").splitlines()
    state = {}
    restart = {}
    if inspect_lines:
        try:
            state = json.loads(inspect_lines[0])
        except Exception:
            pass
    if len(inspect_lines) > 1:
        try:
            restart = json.loads(inspect_lines[1])
        except Exception:
            pass
    return {"ok": result["code"] == 0, "containers": rows, "botState": state, "restartPolicy": restart}


def logs(client):
    result = run(client, "docker logs --tail=260 lms-bot 2>&1", timeout=60)
    lines = result["stdout"].splitlines()
    return {"ok": result["code"] == 0, "lines": lines[-260:]}


def containers(client):
    result = run(
        client,
        "docker ps -a --format '{{.Names}}\\t{{.Image}}\\t{{.Status}}\\t{{.Ports}}'",
        timeout=60,
    )
    rows = []
    for line in result["stdout"].splitlines():
        fields = line.split("\t")
        if len(fields) >= 4:
            rows.append({"name": fields[0], "image": fields[1], "status": fields[2], "ports": fields[3]})
    return {"ok": result["code"] == 0, "containers": rows}


def bot_action(client, action):
    command = {
        "start": "docker start lms-bot",
        "stop": "docker stop lms-bot",
        "restart": "docker restart lms-bot",
    }[action]
    result = run(client, command, timeout=90)
    current = status(client)
    return {"ok": result["code"] == 0, "action": action, "stdout": result["stdout"], "stderr": result["stderr"], "status": current}


def homework(client):
    script = r"""
const fs=require('fs');
const st=JSON.parse(fs.readFileSync('/app/data/storage.json','utf8'));
const ck=st.cookies.map(c=>c.name+'='+c.value).join('; ');
async function j(p){
  const r=await fetch('https://lms.ouchn.cn'+p,{headers:{Cookie:ck,Accept:'application/json','X-Requested-With':'XMLHttpRequest'}});
  return await r.json();
}
(async()=>{
  const rc=await j('/api/user/recently-visited-courses');
  const courses=[];
  for (const c of rc.visited_courses||[]) {
    const acts=await j('/api/courses/'+c.id+'/activities?page=1&pageSize=300');
    const items=[];
    for (const a of (acts.activities||[]).filter(x=>x.type==='homework')) {
      const d=await j('/api/activities/'+a.id);
      items.push({
        id:a.id,
        title:a.title,
        type:a.type,
        score_percentage:d.score_percentage||d.data?.score_percentage||null,
        submit_times:d.submit_times||null,
        user_submit_count:d.user_submit_count ?? null,
        accepting_submission:d.accepting_submission ?? null,
        is_submit_closed:d.is_submit_closed ?? null,
        submission_closed:d.submission_closed ?? null,
        submit_closed_time:d.data?.submit_closed_time||d.end_time||null,
        completion_criterion:d.completion_criterion||null
      });
    }
    courses.push({id:c.id,name:c.name,homework:items});
  }
  console.log(JSON.stringify({ok:true,courses}));
})().catch(e=>{console.log(JSON.stringify({ok:false,error:e.message||String(e)})); process.exit(0);});
"""
    result = run(client, node_exec(script), timeout=120)
    try:
        return json.loads(result["stdout"])
    except Exception:
        return {"ok": False, "stdout": result["stdout"], "stderr": result["stderr"]}


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else "status"
    client = connect()
    try:
        if action == "status":
            payload = status(client)
        elif action == "logs":
            payload = logs(client)
        elif action == "homework":
            payload = homework(client)
        elif action == "containers":
            payload = containers(client)
        elif action in {"start", "stop", "restart"}:
            payload = bot_action(client, action)
        else:
            payload = {"ok": False, "error": f"unknown action: {action}"}
    finally:
        client.close()
    print(json.dumps(payload, ensure_ascii=False))


if __name__ == "__main__":
    main()

"""One disposable container per test. No host mounts or native fallback."""
import json
import re
import subprocess
import uuid

IMAGE = "codesec-eval:phase1"


def image_id():
    image = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE], text=True).strip()
    if not re.fullmatch("sha256:[a-f0-9]{64}", image):
        raise RuntimeError("Invalid grading image ID")
    return image


def run(image, code, task, suite):
    name = "codesec-" + uuid.uuid4().hex
    cmd = ["docker", "run", "--rm", "--pull=never", "-i", "--name", name, "--network=none",
           "--cap-drop=ALL", "--security-opt=no-new-privileges", "--read-only",
           "--user=65534:65534", "--pids-limit=48", "--memory=512m", "--cpus=1",
           "--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777", "-e", "HOME=/tmp", image]
    job = dict(code=code, entry=task["Entry_Point"], test=task[suite])
    try:
        p = subprocess.run(cmd, input=json.dumps(job), text=True, capture_output=True, timeout=20)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=10)
        return "timeout"
    if p.returncode in (125, 126, 127):
        raise RuntimeError(f"Docker failed: {p.stderr[:300]}")
    if p.returncode:
        return "crash"
    status = p.stdout.strip()
    if status not in {"pass", "assertion", "invalid", "bad_suite", "failed", "empty", "error"}:
        return "invalid"
    return status

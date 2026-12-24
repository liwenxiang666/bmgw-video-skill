"""Run a real detached supervisor with a disposable interruptible worker."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

with tempfile.TemporaryDirectory() as folder:
    root = Path(folder) / "任务 A"
    root.mkdir()
    (root / "作品信息.json").write_text("{}")
    scripts = Path(__file__).resolve().parents[1] / "skills/bmgw-video/scripts"
    for name in ("jobs.py", "commands.py"):
        shutil.copyfile(scripts / name, root / name)
    (root / "video.py").write_text("""
import pathlib,time,sys
p=pathlib.Path(sys.argv[2])/'count'
count=int(p.read_text())+1 if p.exists() else 1
p.write_text(str(count))
if count==1: time.sleep(60)
if sys.argv[1]=='sample':sys.exit(2)
""")

    def call(*args):
        return json.loads(
            subprocess.check_output(
                [sys.executable, "-X", "utf8", root / "jobs.py", *args, root]
            )
        )

    def until(status):
        for _ in range(200):
            d = json.loads((root / ".job.json").read_text())
            if d["status"] == status and (root / "count").exists():
                return d
            time.sleep(0.1)
        raise AssertionError(d)

    first = call("start", "produce")
    running = until("running")
    assert call("start", "produce")["id"] == first["id"]
    # On Windows TerminateProcess returns a platform-specific exit code.
    import os, signal

    os.kill(running["pid"], 137 if os.name == "nt" else signal.SIGKILL)
    assert until("done")["attempt"] == 2
    assert (root / "count").read_text() == "2"
    time.sleep(0.5)
    call("start", "sample")
    assert until("failed")["attempt"] == 1
    time.sleep(0.5)
print(
    "detached launch, duplicate suppression, interruption recovery, validation stop passed"
)

"""Local supervised jobs. Never replay commands from a project file."""

import json, os, sys, time, subprocess, tempfile, uuid, hashlib
from pathlib import Path
from filelock import FileLock, Timeout
from commands import parse

HERE = Path(__file__).resolve()
VIDEO = HERE.with_name("video.py")
WIN = os.name == "nt"


def write(path, state):
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf8", dir=path.parent, delete=False
    ) as f:
        json.dump(state, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def read(path):
    return json.loads(path.read_text(encoding="utf8")) if path.exists() else {}


def detached():
    return (
        dict(
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP
            | subprocess.DETACHED_PROCESS
        )
        if WIN
        else dict(start_new_session=True)
    )


def supervise(path, key, args):
    with FileLock(str(path) + ".running", timeout=0):
        state = read(path)
        if state.get("id") != key:
            return
        try:
            for attempt in range(1, 4):
                proc = subprocess.Popen(
                    [sys.executable, "-X", "utf8", str(VIDEO), *args], **detached()
                )
                state.update(
                    status="running",
                    attempt=attempt,
                    pid=proc.pid,
                    supervisor=os.getpid(),
                )
                write(path, state)
                rc = proc.wait()
                if rc < 0 and not WIN:
                    try:
                        os.killpg(proc.pid, 9)
                    except ProcessLookupError:
                        pass
                if rc == 0:
                    break
                if rc not in (-9, -15, 137, 143, 3221225786, -1073741510, 5):
                    break
                if attempt < 3:
                    time.sleep(2**attempt)
            state.update(status="done" if rc == 0 else "failed", exit=rc)
        except Exception as exc:
            state.update(status="failed", error=str(exc))
        write(path, state)


def job(args):
    action, *argv = args
    if action == "start":
        op, rest = parse(argv)
        if op not in ("voice", "sample", "produce"):
            raise ValueError("只支持 voice/sample/produce")
        root = Path(rest[0]).resolve()
        rest[0] = str(root)
        if op == "voice":
            rest[1] = str(Path(rest[1]).resolve())
        argv = [op, *rest]
    elif action in ("status", "wait") and len(argv) == 1:
        root = Path(argv[0]).resolve()
    else:
        raise ValueError(
            "jobs.py start <voice/sample/produce> 作品 ... | status/wait 作品"
        )
    if not (root / "作品信息.json").is_file():
        raise ValueError("找不到作品")
    path = root / ".job.json"
    if path.is_symlink():
        raise ValueError("非法状态路径")
    with FileLock(str(path) + ".launch", timeout=5):
        state = read(path)
        try:
            with FileLock(str(path) + ".running", timeout=0):
                busy = (
                    state.get("status") == "queued"
                    and time.time() - state["created"] < 15
                )
                if not busy and state.get("status") in ("running", "queued"):
                    state["status"] = "interrupted"
        except Timeout:
            busy = True
        if action == "start":
            signature = hashlib.sha256(json.dumps(argv).encode())
            if op == "voice":
                signature.update(Path(rest[1]).read_bytes())
            if busy:
                if state.get("request") != signature.hexdigest():
                    raise ValueError("另一任务正在运行")
            else:
                key = uuid.uuid4().hex
                log = root / (".job-" + key + ".log")
                state = dict(
                    id=key,
                    op=op,
                    status="queued",
                    request=signature.hexdigest(),
                    created=time.time(),
                    log=log.name,
                )
                write(path, state)
                with log.open("xb") as out:
                    subprocess.Popen(
                        [sys.executable, "-X", "utf8", str(HERE), "_run", key, *argv],
                        stdin=subprocess.DEVNULL,
                        stdout=out,
                        stderr=subprocess.STDOUT,
                        **detached(),
                    )
    if action == "wait" and busy:
        for _ in range(30):
            time.sleep(1)
            state = read(path)
            if state.get("status") not in ("running", "queued"):
                break
    return state


if __name__ == "__main__":
    if sys.argv[1:2] == ["_run"]:
        supervise(Path(sys.argv[4]) / ".job.json", sys.argv[2], sys.argv[3:])
    else:
        result = job(sys.argv[1:])
        print(json.dumps(result, ensure_ascii=False))
        sys.exit(1 if result.get("status") in ("failed", "interrupted") else 0)

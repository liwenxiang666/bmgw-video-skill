"""Local Z2 calibration. No project content, identifiers or samples leave this machine."""

import hashlib, json, os, platform, sys, subprocess, time, math, tempfile, contextlib
from pathlib import Path
import voice_profiles as vp

HERE = Path(__file__).resolve().parent
STATE = vp.STORE / "acceleration"
CPU = {"device": "cpu", "threads": 10, "runtime": "env"}
SAMPLE = "打开 AI 助手，添加两条记录。"


def interpreter(name):
    if name not in ("env", "gpu-cu126", "gpu-cu128", "gpu-xpu", "gpu-rocm6.4"):
        raise ValueError("未知运行环境")
    return vp.QWEN / name / ("python.exe" if os.name == "nt" else "bin/python")


def output(cmd):
    try:
        return (
            subprocess.check_output(cmd, timeout=9, stderr=subprocess.DEVNULL)
            .decode(errors="replace")
            .strip()
        )
    except (OSError, subprocess.SubprocessError):
        return ""


def hardware():
    system = platform.system()
    cores = os.cpu_count() or 1
    if hasattr(os, "sched_getaffinity"):
        cores = min(cores, len(os.sched_getaffinity(0)))
    gpu = []
    cpu = platform.processor()
    if system == "Linux":
        cpu = next(
            (
                s.split(":")[-1].strip()
                for s in Path("/proc/cpuinfo").read_text().splitlines()
                if "model name" in s
            ),
            cpu,
        )
        for path in sorted(Path("/sys/class/drm").glob("renderD*/device")):
            try:
                gpu.append(
                    {
                        "id": ":".join(
                            (path / f).read_text().strip()[2:]
                            for f in ("vendor", "device")
                        ),
                        "driver": (path / "driver").resolve().name,
                    }
                )
            except OSError:
                pass
    elif system == "Darwin":
        cpu = output(["sysctl", "-n", "machdep.cpu.brand_string"])
        gpu = [dict(id=cpu, driver="Metal")]
    elif system == "Windows":
        gpu = output(
            [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                'Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name + " " + $_.DriverVersion }',
            ]
        ).splitlines()
    smi = output(
        [
            "nvidia-smi",
            "--query-gpu=name,driver_version,memory.total,compute_cap",
            "--format=csv,noheader,nounits",
        ]
    )
    return dict(
        system=system,
        os=platform.mac_ver()[0] or platform.release(),
        arch=platform.machine(),
        cpu=cpu,
        cores=cores,
        gpu=gpu,
        nvidia=smi,
    )


def packages(h):
    result = []
    for line in h["nvidia"].splitlines():
        try:
            _, driver, memory, cap = line.rsplit(",", 3)
            major = int(driver.split(".")[0])
            if int(memory) >= 10240 and float(cap) >= 7 and major >= 560:
                if major >= 570:
                    result.append("cu128")
                elif float(cap) < 10:
                    result.append("cu126")
        except ValueError:
            continue
    desc = str(h["gpu"]).lower()
    if (
        h["system"] == "Linux"
        and any(g.get("driver") == "amdgpu" for g in h["gpu"] if isinstance(g, dict))
        and "1002:" in desc
        and os.access("/dev/kfd", os.R_OK | os.W_OK)
    ):
        result.append("rocm6.4")
    import re

    if (
        "intel" in desc
        and "arc" in desc
        or re.search(r"8086:(56[0-9a-f]{2}|e2[0-9a-f]{2}|7d55|64a0)", desc)
    ):
        result.append("xpu")
    return list(dict.fromkeys(result))


def runtime_key(h):
    files = [
        HERE / "voice_synth.py",
        HERE / "acceleration.py",
        HERE / "voice_workflow.py",
        HERE / "voice_profiles.py",
        HERE / "video_voice.py",
        vp.REF / "source.json",
        vp.REF / "stats.json",
    ]
    builds = []
    for env in sorted(vp.QWEN.glob("*")):
        if env.name != "env" and not env.name.startswith("gpu-"):
            continue
        builds.append(
            (
                env.name,
                (env / "ready").exists(),
                (env / ("python.exe" if os.name == "nt" else "bin/python")).exists(),
            )
        )
        for pattern in ("Lib/site-packages", "lib/python*/site-packages"):
            for p in env.glob(pattern):
                builds += sorted(
                    (env.name, q.name)
                    for q in p.glob("*.dist-info")
                    if q.name.startswith(("torch-", "qwen_tts-", "transformers-"))
                )
    weights = [
        (p.name, p.stat().st_size, p.stat().st_mtime_ns)
        for p in sorted((vp.QWEN / "model").rglob("*.safetensors"))
    ]
    return vp.digest(
        [h, builds, weights, vp.ROLES["z2"], vp.PROCESSING, [vp.sha(p) for p in files]]
    )


def read():
    try:
        return vp.read(STATE / "profile.json")
    except (OSError, ValueError):
        return {}


def save(row):
    vp.write(STATE / "profile.json", row)
    return row


@contextlib.contextmanager
def lock():
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / "busy.lock").open("a+b") as f:
        if os.name == "nt":
            import msvcrt

            if not f.tell():
                f.write(b"0")
                f.flush()
            f.seek(0)
            while True:
                try:
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(1)
        else:
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX)
        yield


def probe(h):
    configs = []
    issues = []
    for name in ["env", *("gpu-" + x for x in packages(h))]:
        if not interpreter(name).is_file() or (
            name != "env" and not (vp.QWEN / name / "ready").is_file()
        ):
            continue
        try:
            rows = json.loads(
                subprocess.check_output(
                    [interpreter(name), HERE / "voice_synth.py", "probe"], timeout=75
                )
            )
            for row in rows:
                row["runtime"] = name
                if row["freeGiB"] >= 10:
                    configs.append(row)
                else:
                    issues.append(f"{row['device']} 可用内存不足 10 GiB")
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            issues.append(str(e)[-200:])
    configs.sort(key=lambda x: -x["freeGiB"])
    for row in configs:
        del row["freeGiB"]
    return configs, issues


def progress():
    try:
        row = vp.read(STATE / "progress.json")
        if row["status"] == "running" and time.time() - row["updated"] > 300:
            row["status"] = "stale"
        return row
    except (OSError, ValueError, KeyError):
        return {}


def diagnose():
    h = hardware()
    gpu, issues = probe(h)
    return dict(
        hardware=h,
        candidates=gpu,
        packages=packages(h),
        issues=issues,
        current=read(),
        progress=progress(),
        fingerprint=runtime_key(h),
    )


def choose_cpu(n):
    return sorted(set([min(n, c) for c in [4, 6, 8, 10, 12]] + [10]))


def candidate_ok(a, b):
    if not all(
        math.isfinite(d[k]) and d[k] > 0
        for d in [a, b]
        for k in ("seconds", "duration", "f0", "centroid")
    ):
        return False
    if b["seconds"] > a["seconds"] * 0.9:
        return False
    if abs(b["duration"] / a["duration"] - 1) > 0.12:
        return False
    if abs(12 * math.log2(b["f0"] / a["f0"])) > 1.5:
        return False
    return (
        0.83 <= b["centroid"] / a["centroid"] <= 1.2
        and len(a["pauses"]) == len(b["pauses"])
        and all(abs(x - y) <= 120 for x, y in zip(a["pauses"], b["pauses"]))
        and b["sha"]
        and a["script"] == b["script"]
    )


def compare_sample(wf, role, job, folder):
    r = wf.checked(wf.take(role, job))
    if not r:
        wf.analyze([(role, job)])
        r = wf.checked(wf.take(role, job))
    if (
        not r
        or r["run"]["request"] != job
        or r["issue"]
        or wf.break_detected(r)
        or r["coverage"] != 1
        or wf.drift(role["stats"], r["stats"])
    ):
        raise ValueError("校准未通过整稿、断句或音色检查")
    samples, rows, _ = wf.trim_quiet(
        wf.pcm(wf.take(role, job) / "voice.wav"), r["syllables"]
    )
    _, alerts = wf.continuity(samples, rows)
    if alerts:
        raise ValueError("校准发现声音跳变")
    target = folder / (vp.digest(job) + ".wav")
    with tempfile.TemporaryDirectory(dir=folder) as d:
        tmp = Path(d) / "src.wav"
        wf.save_pcm(tmp, samples)
        mixed = Path(d) / "mix.wav"
        wf.mix(tmp, mixed)
        mixed.replace(target)
    return dict(
        path=str(target),
        sha=vp.sha(target),
        duration=len(samples) / wf.RATE,
        seconds=r["run"]["inference"],
        pauses=[n for n in r["stats"]["pauseMs"] if n >= 180],
        f0=r["stats"]["f0"],
        centroid=r["stats"]["centroid"],
        script=job["text"],
        warnings=r["warnings"],
    )


def calibrate(h, key):
    import voice_workflow as wf

    role = vp.profile({"id": "z2"})
    base = wf.voice_request(role, wf.paragraphs({"text": SAMPLE})[0]["text"], 0)
    folder = STATE / key
    folder.mkdir(parents=True, exist_ok=True)
    configs, issues = probe(h)

    run_id = time.time_ns()

    def trial(cfg):
        return dict(base, acceleration=dict(cfg, fingerprint=key, trial=run_id))

    baseline = trial(CPU)
    # Each request gets its own seeded, full-context generation, even within a warm worker.
    cpus = [dict(CPU, threads=n) for n in choose_cpu(h["cores"]) if n != 10]
    wf.synthesize([baseline] if configs else [baseline, *map(trial, cpus)])
    ref = compare_sample(wf, role, baseline, folder)

    def race(pool):
        results = []
        for cfg in pool:
            try:
                job = trial(cfg)
                wf.synthesize([job])
                timing = vp.read(wf.raw(job) / "run.json")["inference"]
                if timing > ref["seconds"] * 0.9:
                    issues.append(f"{cfg['device']} / {cfg['threads']} 线程未提速 10%")
                    continue
                results.append((timing, cfg, job))
            except Exception as e:
                issues.append(str(e)[-250:])
        for _, cfg, job in sorted(results, key=lambda x: x[0]):
            try:
                other = compare_sample(wf, role, job, folder)
                if candidate_ok(ref, other):
                    return cfg, other
                issues.append(f"{cfg['device']} 未通过同稿对比")
            except Exception as e:
                issues.append(str(e)[-250:])

    best = race(configs)
    if not best:
        if configs:
            wf.synthesize(list(map(trial, cpus)))
        best = race(cpus)
    row = dict(status="baseline", fingerprint=key, original=ref, issues=issues)
    if best:
        cfg, sample = best
        row.update(
            status="pending",
            candidate=cfg,
            sample=sample,
            token=vp.digest([key, cfg, ref["sha"], sample["sha"]]),
        )
    return save(row)


def select(force=False):
    h = hardware()
    key = runtime_key(h)
    row = read()
    if not force and (
        row.get("status") == "disabled"
        or row.get("fingerprint") == key
        and row.get("status") in ("approved", "pending", "baseline", "failed")
    ):
        return row
    try:
        return calibrate(h, key)
    except Exception as e:
        return save(dict(status="failed", fingerprint=key, reason=str(e)[-400:]))


def confirm(token):
    row = read()
    if (
        row.get("status") != "pending"
        or row["fingerprint"] != runtime_key(hardware())
        or token != row["token"]
    ):
        raise ValueError("试听记录已过期")
    a, b = row["original"], row["sample"]
    if (
        vp.digest(
            [row["fingerprint"], row["candidate"], vp.sha(a["path"]), vp.sha(b["path"])]
        )
        != token
    ):
        raise ValueError("试听文件已变化")
    if not candidate_ok(a, b):
        raise ValueError("同稿复核未通过")
    return save(dict(row, status="approved"))


def prewarm(path):
    # Cache each complete script independently. Each final render still validates it.
    import voice_workflow as wf

    docs = vp.read(Path(path))
    if not isinstance(docs, list) or not docs:
        raise ValueError("需要非空的 Z2 讲稿数组")
    role = vp.profile({"id": "z2"})
    jobs = []
    for doc in docs:
        if doc.get("voice", {}).get("id", "z2") != "z2" or (vp.plan(doc) or {}).get(
            "skip"
        ):
            raise ValueError("只接受 Z2 整稿")
        job = wf.voice_request(role, wf.paragraphs(doc)[0]["text"], 0)
        if not wf.checked(wf.take(role, job)):
            jobs.append(job)
    profile = select() if jobs else {}
    if profile.get("status") == "approved":
        cfg = dict(profile["candidate"], fingerprint=profile["fingerprint"])
        try:
            wf.synthesize([dict(j, acceleration=cfg) for j in jobs])
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as e:
            profile = save(dict(profile, status="failed", reason=str(e)[-300:]))
            wf.synthesize(jobs)
    else:
        wf.synthesize(jobs)
    return dict(scripts=len(docs), calibration=profile)


def command(args):
    if args == ["accel-info"]:
        return diagnose()
    with lock():
        if len(args) == 2 and args[0] == "accel-batch":
            return prewarm(args[1])
        if args == ["accel-reset"]:
            return save({"status": "disabled"})
        if args == ["accel-calibrate"]:
            # Manual retries must measure current load, not replay old timings.
            return select(True)
        if len(args) == 2 and args[0] == "accel-confirm":
            return confirm(args[1])
    raise ValueError("无效加速命令")


if __name__ == "__main__":
    print(json.dumps(command(sys.argv[1:]), ensure_ascii=False))

"""Install isolated tools. Never pass footage or script content to a downloader."""

import sys, os, json, hashlib, shutil, subprocess, zipfile, tarfile, tempfile, platform
from pathlib import Path
from runtime import ROOT, WIN, python

HERE = Path(__file__).resolve().parent
V = ROOT / "studio-video"
AC = ROOT / "studio-acoustic"
Q = ROOT / "studio-film-qwen"


def run(*cmd, **kw):
    subprocess.run(cmd, check=True, stdout=sys.stderr, **kw)


def sha(file):
    with file.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(url, path, expected):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and sha(path) == expected:
        return
    part = path.with_name(path.name + ".part")
    run(
        "curl.exe" if WIN else "curl", "-fL", "--retry", "3", "-C", "-", "-o", part, url
    )
    if sha(part) != expected:
        part.unlink()
        raise ValueError("文件校验失败 " + path.name)
    part.replace(path)


def env(folder, *packages):
    if python(folder).exists():
        return
    run(
        ROOT / ("micromamba.exe" if WIN else "micromamba"),
        "create",
        "-y",
        "-r",
        ROOT / "mamba",
        "-p",
        folder,
        "--override-channels",
        "-c",
        "conda-forge",
        *packages,
    )


def pip(folder, *packages):
    run(
        python(folder), "-m", "pip", "install", "--disable-pip-version-check", *packages
    )


def cfg(name):
    return json.loads((HERE / name).read_text())


def libraries(venv):
    pip(
        venv,
        "transformers==4.57.3",
        "accelerate==1.12.0",
        "numpy<2.3",
        "librosa",
        "sox",
        "onnxruntime",
        "einops",
        "soundfile",
    )
    pip(venv, "--no-deps", "qwen-tts==0.1.1")


def voice(retry=False):
    from acceleration import hardware, packages, read
    from filelock import FileLock

    base_voice()
    if not retry and read().get("status") == "disabled":
        return
    for wheel in packages(hardware()):
        with FileLock(str(ROOT / "gpu-install.lock"), timeout=7200):
            venv = Q / ("gpu-" + wheel)
            ready = venv / "ready"
            failed = ROOT / ("failed-" + wheel)
            if (
                not retry
                and failed.exists()
                and failed.read_text() == sha(Path(__file__))
            ):
                continue
            if (
                ready.exists()
                and ready.read_text() == sha(Path(__file__))
                and python(venv).exists()
            ):
                continue
            try:
                if shutil.disk_usage(ROOT).free < 16 * 1024**3:
                    raise RuntimeError("GPU 环境需预留 16 GiB")
                env(venv, "python=3.12", "pip")
                pip(
                    venv,
                    "torch==2.8.0",
                    "torchaudio==2.8.0",
                    "--index-url",
                    "https://download.pytorch.org/whl/" + wheel,
                )
                libraries(venv)
                run(python(venv), "-c", "from qwen_tts import Qwen3TTSModel")
                ready.write_text(sha(Path(__file__)))
                failed.unlink(missing_ok=True)
            except (OSError, RuntimeError, subprocess.SubprocessError) as e:
                failed.write_text(sha(Path(__file__)))
                print("保留 CPU 环境，GPU 安装未完成", str(e)[-240:], file=sys.stderr)


def base_voice():
    from filelock import FileLock

    with FileLock(str(ROOT / "voice.lock"), timeout=7200):
        flag = ROOT / "voice-ready"
        key = sha(Path(__file__)) + sha(HERE / "models.json") + sha(HERE / "mfa.json")
        if (
            flag.exists()
            and flag.read_text()
            in (
                key,
                "83bcbf8bc7088f12832eceda2259d5f6fc61e300e0c3cd55fe4058306e51cec8"
                + key[64:],
            )
            and all(
                p.exists()
                for p in [
                    python(Q / "env"),
                    AC / "mandarin_mfa.zip",
                    Q / "model/model.safetensors",
                    python(AC / "env"),
                    python(AC / "local"),
                ]
            )
        ):
            return
        if (
            shutil.disk_usage(ROOT).free < 12000000000
            and not (Q / "model/model.safetensors").exists()
        ):
            raise RuntimeError("请预留至少 12 GB 安装配音环境")
        env(Q / "env", "python=3.12", "pip")
        pip(
            Q / "env",
            "torch==2.8.0",
            "torchaudio==2.8.0",
            *(
                []
                if sys.platform == "darwin"
                else ["--index-url", "https://download.pytorch.org/whl/cpu"]
            ),
        )
        libraries(Q / "env")
        env(
            AC / "local",
            "python=3.11",
            "montreal-forced-aligner=3.4.5",
            "kalpy=0.10.6",
            "kaldi=5.5.1172",
        )
        env(AC / "env", "python=3.12", "pip")
        pip(AC / "env", "numpy", "scipy", "jieba==0.42.1", "praat-parselmouth==0.4.7")
        pip(
            ROOT / "base",
            "numpy==1.26.4",
            "sherpa-onnx==2.0.4",
            "cn2an==0.5.23",
            "jieba==0.42.1",
            "pypinyin==0.55.0",
            "g2pM==0.1.2.5",
        )
        asr = "sherpa-onnx-paraformer-zh-small-2024-03-09"
        archive = ROOT / "asr.tar.bz2"
        fetch(
            "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
            + asr
            + ".tar.bz2",
            archive,
            "da92b3db5218c5be53aad53e57d1b6e63e7fc98a0e054fbdd6dbe18e9c6b1450",
        )
        with tarfile.open(archive) as tar:
            for f in ["model.int8.onnx", "tokens.txt"]:
                tar.extract(asr + "/" + f, ROOT / "studio-film", filter="data")
        model = cfg("tools/video/z2/source.json")
        for name, h in cfg("models.json").items():
            fetch(
                "https://huggingface.co/"
                + model["model"]
                + "/resolve/"
                + model["revision"]
                + "/"
                + name,
                Q / "model" / name,
                h,
            )
        for name, h in cfg("mfa.json").items():
            fetch(
                "https://huggingface.co/MontrealCorpusTools/mandarin_mfa/resolve/cfbee14002d514fcf411c16676877a96b7afe6ff/"
                + name,
                AC / "mandarin_mfa" / name,
                h,
            )
        with zipfile.ZipFile(AC / "mandarin_mfa.zip", "w") as z:
            for f in cfg("mfa.json"):
                if f.startswith("acoustic/"):
                    z.write(AC / "mandarin_mfa" / f, f)
        run(python(Q / "env"), "-c", "from qwen_tts import Qwen3TTSModel")
        flag.write_text(key)


def doctor():
    from video_works import kernel

    for name in ["node", "ffmpeg", "ffprobe", "pdftotext", "pdftoppm"]:
        if not shutil.which(name):
            raise RuntimeError(name)
    with tempfile.TemporaryDirectory() as d:
        dst = Path(d) / "校验 test"
        shutil.copytree(HERE / "tools/video/teaching/brand/vertical/intro", dst)
        if not json.loads(kernel("look", dst, "1.2", "2.8"))["ok"]:
            raise RuntimeError("WebGL2")
        performance = json.loads(kernel("render", dst, dst / "movie.mp4"))
        run(
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-i",
            dst / "movie.mp4",
            "-f",
            "null",
            "-",
        )
    import acceleration

    return dict(
        acceleration=acceleration.diagnose(),
        system=platform.platform(),
        runtime=str(ROOT),
        voice=(ROOT / "voice-ready").exists(),
        render=True,
        performance=performance,
    )


def install():
    V.mkdir(exist_ok=True)
    for n in ["package.json", "package-lock.json"]:
        shutil.copyfile(HERE / n, V / n)
    run(
        "npm.cmd" if WIN else "npm",
        "ci",
        "--ignore-scripts",
        "--no-audit",
        "--no-fund",
        cwd=V,
    )
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(V / "browsers")
    run(
        "node",
        V / "node_modules/playwright-core/cli.js",
        "install",
        "chromium",
        "--only-shell",
    )
    result = doctor()
    if os.getenv("BMGW_LOCAL_WORK"):
        work = Path(os.environ["BMGW_LOCAL_WORK"]).resolve()
        target = ROOT / "skills/bmgw-video"
    else:
        work = Path.home() / "宝妈港湾视频剪辑"
        target = Path.home() / ".agents/skills/bmgw-video"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.resolve() != HERE.parent:
        if target.exists():
            if not (target / ".managed").exists():
                raise ValueError("请先移走已有同名技能")
            shutil.move(
                str(target),
                str(ROOT / ("bmgw-backup-" + str(__import__("time").time_ns()))),
            )
        shutil.copytree(
            HERE.parent, target, ignore=shutil.ignore_patterns("__pycache__")
        )
    (target / ".managed").touch()
    work.mkdir(exist_ok=True)
    if not (work / "AGENTS.md").exists():
        guide = (HERE.parent / "references/workspace.md").read_text(encoding="utf8")
        if os.getenv("BMGW_LOCAL_WORK"):
            guide = guide.replace(
                "$bmgw-video",
                "本目录 .bmgw-video/skills/bmgw-video/SKILL.md（先读全文，运行目录 D 为本目录 .bmgw-video）",
            )
        (work / "AGENTS.md").write_text(guide, encoding="utf8")
    elif os.getenv(
        "BMGW_LOCAL_WORK"
    ) and ".bmgw-video/skills/bmgw-video/SKILL.md" not in (
        work / "AGENTS.md"
    ).read_text(encoding="utf8"):
        raise ValueError("已有其他 AGENTS.md，保留原文件，请换空目录安装")
    print(result, target, work)


if __name__ == "__main__":
    if sys.argv[1:] == ["voice"]:
        voice()
    else:
        install()

import os, sys
from pathlib import Path

ROOT = Path(os.environ.get("BMGW_HOME", Path.home() / ".bmgw-video")).resolve()
WIN = os.name == "nt"


def python(env):
    return env / ("python.exe" if WIN else "bin/python")


def bins(env):
    return [env, env / "Scripts", env / "Library/bin"] if WIN else [env / "bin"]


os.environ.update(
    PYTHONUTF8="1",
    BMGW_HOME=str(ROOT),
    HF_HUB_OFFLINE="1",
    HF_HUB_DISABLE_TELEMETRY="1",
    STUDIO_FILM_FPS="30",
)
os.environ["PATH"] = os.pathsep.join(
    [*map(str, bins(ROOT / "base")), os.environ["PATH"]]
)

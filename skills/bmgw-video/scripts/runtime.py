import os, sys
from pathlib import Path

local = Path(__file__).resolve().parents[3]
default = local if local.name == ".bmgw-video" else Path.home() / ".bmgw-video"
ROOT = Path(os.environ.get("BMGW_HOME", default)).resolve()
WIN = os.name == "nt"


def python(env):
    return env / ("python.exe" if WIN else "bin/python")


def bins(env):
    return [env, env / "Scripts", env / "Library/bin"] if WIN else [env / "bin"]


# First-use voice installation runs in a new shell after install.sh exits.
if os.environ.get("HTTPS_PROXY") and not os.environ.get("https_proxy"):
    os.environ["https_proxy"] = os.environ["HTTPS_PROXY"]
os.environ.setdefault("MAMBA_REMOTE_MAX_RETRIES", "5")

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

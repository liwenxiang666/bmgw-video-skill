import sys
import hashlib
import json
import math
import re
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager


def check(value, message="请检查作品信息"):
    if not value:
        raise ValueError(message)


def text(value, limit=200):
    check(isinstance(value, str) and 0 < len(value.strip()) <= limit, "内容为空或过长")
    return value.strip()


def load(file):
    return json.loads(file.read_text())


def probe(file):
    meta = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                file,
            ],
            timeout=30,
        )
    )
    v = next(t for t in meta["streams"] if t["codec_type"] == "video")
    d = float(meta["format"]["duration"])
    check(math.isfinite(d) and d > 0)
    return dict(file=file.name, width=v["width"], height=v["height"], duration=d)


from runtime import ROOT, Path

ENGINE = Path(__file__).resolve().parent / "tools/video/engine.mjs"
RUNTIME = ROOT / "studio-video"


def kernel(*args):
    try:
        return subprocess.check_output(["node", ENGINE, *args], timeout=7200)
    except subprocess.CalledProcessError as exc:
        # OpenFilm emits structured diagnostics to stdout, not stderr.
        try:
            result = json.loads(exc.output or b"{}")
        except (ValueError, TypeError):
            result = {}
        lines = result.get("lines") if isinstance(result, dict) else None
        if isinstance(lines, list):
            failures = [s for s in lines if isinstance(s, str) and s.startswith("✗")]
            for line in failures[:5]:
                print(
                    "OpenFilm",
                    "".join(c for c in line[:600] if c.isprintable()),
                    file=sys.stderr,
                )
        raise

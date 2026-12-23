"""Compare each encoded cue with the same offset of the uncut studio take."""

import json
from pathlib import Path
import subprocess
import sys

import numpy as np

RATE = 12000


def pcm(path):
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-i",
            path,
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(RATE),
            "-f",
            "f32le",
            "-",
        ],
        timeout=600,
    )
    return np.frombuffer(raw, dtype="<f4")


def compare(movie, master, at, cues):
    source = pcm(master)
    encoded = pcm(movie)
    offset = round(at * RATE)
    if offset < 0 or offset + len(source) > len(encoded) + RATE // 25:
        raise ValueError("成片截断了完整旁白")
    matches = []
    for start, end, _ in cues:
        a = max(0, round((start - at) * RATE))
        b = min(len(source), len(encoded) - offset, round((end - at) * RATE))
        if b - a < RATE // 25:
            raise ValueError(f"{start} 秒超出原旁白范围")
        x, y = source[a:b], encoded[a + offset : b + offset]
        # Use the declared clip offset, never search elsewhere in the recording.
        denom = float(np.linalg.norm(x) * np.linalg.norm(y))
        score = float(np.dot(x, y)) / denom if denom > 0 else 0
        if not np.isfinite(score) or score < 0.35:
            raise ValueError(f"{start} 秒成片与整稿旁白位置不符或混音遮盖，请检查")
        matches.append([start, round(score, 4)])
    return matches


if __name__ == "__main__":
    movie, master, at = sys.argv[1:]
    print(
        json.dumps(compare(Path(movie), Path(master), float(at), json.load(sys.stdin)))
    )

"""Offline narration. Paragraphs are performance units, independent of caption cues."""

import json
from loudness import measurement
import math
import re
import sys
import subprocess
import time
from pathlib import Path

import numpy as np
from film_speech import spoken_text, transcribe, syllables


def needs_review(text, heard):
    def phones(line):
        return [v for v in syllables(spoken_text(line)) if v not in "，。！？"]

    return phones(text) != phones(heard)


def match_loudness(src, dst):
    # A single gain across the whole narration preserves timing and dynamics.
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-i", str(src), "-af"]
    proc = subprocess.run(
        [*cmd, "loudnorm=I=-17:TP=-2:LRA=9:print_format=json", "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=True,
    )
    info = measurement(proc.stderr)
    level, peak = float(info["input_i"]), float(info["input_tp"])
    if not math.isfinite(level + peak):
        raise ValueError("音轨过短或无有效响度，合并相邻意群后重试")
    gain = -17 - level
    limiting = peak + gain > -2.1
    filters = [f"volume={gain}dB"]
    if limiting:
        # Kokoro outputs 24 kHz. Limit intersample peaks at 4x and compensate
        # the lookahead so the exported cue points stay sample-aligned.
        filters.extend(
            [
                "aresample=96000",
                "alimiter=limit=0.765:attack=5:release=70:level=false:latency=true",
                "aresample=24000",
            ]
        )
    subprocess.run(
        [*cmd, ",".join(filters), "-c:a", "pcm_s16le", str(dst)],
        capture_output=True,
        check=True,
    )
    return dict(
        inputLUFS=level, gainDb=round(gain, 2), targetLUFS=-17, limiter=limiting
    )

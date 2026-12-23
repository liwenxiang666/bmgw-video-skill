"""Isolated Qwen worker. One local model load, bounded batches with reusable raw takes."""

import json
import os
import sys
import time

os.environ.update(
    HF_HUB_OFFLINE="1",
    TRANSFORMERS_OFFLINE="1",
    HF_HUB_DISABLE_TELEMETRY="1",
    TOKENIZERS_PARALLELISM="false",
    OPENBLAS_NUM_THREADS="1",
)
from voice_profiles import QWEN, STORE, digest, sha, write

sys.path.insert(0, str(QWEN / "deps"))
import numpy as np
import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel


def generate(jobs):
    start = time.monotonic()
    torch.set_num_threads(10)
    torch.set_num_interop_threads(1)
    model = Qwen3TTSModel.from_pretrained(
        str(QWEN / "model"),
        device_map="cpu",
        dtype=torch.float32,
        attn_implementation="sdpa",
    )
    loaded = time.monotonic()
    for i in range(0, len(jobs), 8):
        batch = jobs[i : i + 8]
        step = 0

        def progress(*_):
            nonlocal step
            step += 1
            if step % 20 == 0:
                print("step", step, round(time.monotonic() - start), flush=True)

        handle = model.model.talker.register_forward_hook(progress)
        torch.manual_seed(batch[0]["seed"])
        with torch.inference_mode():
            waves, rate = model.generate_voice_design(
                text=[j["text"] for j in batch],
                language="Chinese",
                instruct=[j["instruct"] for j in batch],
                **batch[0]["options"],
            )
        handle.remove()
        assert rate == 24000
        for job, w in zip(batch, waves, strict=True):
            assert len(w) > 0 and np.isfinite(w).all()
            p = STORE / "raw" / digest(job)
            p.mkdir(parents=True, exist_ok=True)
            tmp = p / f"{os.getpid()}.wav"
            sf.write(tmp, w / max(1, np.max(np.abs(w)) * 1.02), rate)
            tmp.replace(p / "dry.wav")
            row = {
                "sha": sha(p / "dry.wav"),
                "request": job,
                "elapsed": time.monotonic() - start,
                "load": loaded - start,
                "batch": [digest(b) for b in batch],
                "seconds": len(w) / rate,
            }
            write(p / "run.json", row)
            print(digest(job), len(w) / rate, flush=True)


if __name__ == "__main__":
    generate(json.load(sys.stdin))

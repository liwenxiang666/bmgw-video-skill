"""One model per worker. Never mix random streams or split a script."""

import json, os, sys, time, contextlib

os.environ.update(
    HF_HUB_OFFLINE="1",
    TRANSFORMERS_OFFLINE="1",
    HF_HUB_DISABLE_TELEMETRY="1",
    TOKENIZERS_PARALLELISM="false",
    OPENBLAS_NUM_THREADS="1",
    PYTORCH_ENABLE_MPS_FALLBACK="0",
    PYTORCH_MPS_FAST_MATH="0",
    NVIDIA_TF32_OVERRIDE="0",
)
from voice_profiles import QWEN, STORE, digest, sha, write
import torch


def devices():
    rows = []
    for backend in ("cuda", "xpu"):
        api = getattr(torch, backend, None)
        if not api or not api.is_available():
            continue
        for i in range(api.device_count()):
            try:
                free = api.mem_get_info(i)[0]
                rows.append(
                    dict(
                        device=f"{backend}:{i}",
                        threads=2,
                        name=api.get_device_name(i),
                        build=torch.__version__,
                        freeGiB=free / 2**30,
                    )
                )
            except (RuntimeError, AttributeError):
                continue
    if torch.backends.mps.is_available():
        rows.append(
            dict(
                device="mps",
                threads=2,
                name="Metal",
                build=torch.__version__,
                freeGiB=(
                    torch.mps.recommended_max_memory()
                    - torch.mps.driver_allocated_memory()
                )
                / 2**30,
            )
        )
    return rows


def generate(jobs):
    if not jobs:
        return
    sys.path.insert(0, str(QWEN / "deps"))
    with contextlib.redirect_stdout(sys.stderr):
        from qwen_tts import Qwen3TTSModel
    import numpy as np
    import soundfile as sf

    start = time.monotonic()
    cfg = jobs[0].get("acceleration", {})
    device = cfg.get("device", "cpu")
    if device != "cpu":
        if not any(
            row["device"] == device
            and row["freeGiB"] >= 10
            and row["name"] == cfg["name"]
            and row["build"] == cfg["build"]
            for row in devices()
        ):
            raise RuntimeError("GPU unavailable or out of memory")
        torch.set_float32_matmul_precision("highest")
        torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False
    torch.set_num_threads(cfg.get("threads", 10))
    torch.set_num_interop_threads(1)
    model = Qwen3TTSModel.from_pretrained(
        str(QWEN / "model"),
        device_map=device,
        dtype=torch.float32,
        attn_implementation="sdpa",
    )
    if any(
        p.device != torch.device(device if device != "mps" else "mps:0")
        for p in model.model.parameters()
    ):
        raise RuntimeError("model placement mismatch")
    load = time.monotonic() - start
    for j in jobs:
        cfg = j.get("acceleration", {})
        if device != cfg.get("device", "cpu"):
            raise ValueError("mixed devices")
        threads = cfg.get("threads", 10)
        if torch.get_num_threads() != threads:
            torch.set_num_threads(threads)
        torch.manual_seed(j["seed"])
        tick = time.monotonic()
        step = 0

        def report(status, eta=None):
            write(
                STORE / "acceleration" / "progress.json",
                dict(
                    status=status,
                    device=device,
                    threads=threads,
                    step=step,
                    elapsed=round(time.monotonic() - tick, 1),
                    eta=eta,
                    updated=time.time(),
                    calibration=bool(cfg.get("trial")),
                ),
            )

        report("running")

        def progress(*_):
            nonlocal step
            step += 1
            if step % 20 == 0:
                elapsed = time.monotonic() - tick
                estimate = max(0, round(len(j["text"]) * 12.5 / 4.42 - step))
                report("running", round(estimate * elapsed / step))
                print(
                    device,
                    threads,
                    "step",
                    step,
                    "elapsed",
                    round(elapsed),
                    "ETA",
                    round(estimate * elapsed / step),
                    flush=True,
                )

        handle = model.model.talker.register_forward_hook(progress)
        try:
            with torch.inference_mode():
                waves, rate = model.generate_voice_design(
                    text=[j["text"]],
                    language=["Chinese"],
                    instruct=[j["instruct"]],
                    **j["options"],
                )
        except BaseException:
            report("failed")
            raise
        finally:
            handle.remove()
        w = waves[0]
        if rate != 24000 or len(w) == 0 or not np.isfinite(w).all():
            report("failed")
            raise ValueError("invalid audio")
        p = STORE / "raw" / digest(j)
        p.mkdir(parents=True, exist_ok=True)
        tmp = p / f"{os.getpid()}.wav"
        sf.write(tmp, w / max(1, np.max(np.abs(w)) * 1.02), rate)
        tmp.replace(p / "dry.wav")
        write(
            p / "run.json",
            dict(
                sha=sha(p / "dry.wav"),
                request=j,
                elapsed=time.monotonic() - start,
                load=load,
                inference=time.monotonic() - tick,
                device=device,
                threads=threads,
                batch=[digest(j)],
                seconds=len(w) / rate,
            ),
        )
        report("complete", 0)


if __name__ == "__main__":
    if sys.argv[1:] == ["probe"]:
        print(json.dumps(devices()))
    else:
        generate(json.load(sys.stdin))

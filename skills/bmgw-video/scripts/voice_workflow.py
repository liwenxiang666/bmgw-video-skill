from runtime import ROOT, python

"""Qwen narration orchestration. Run in the studio-film environment without network."""

import itertools
import json
from loudness import measurement
import math
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import numpy as np

import voice_profiles as vp
import acceleration as accel
from video_voice import match_loudness, needs_review, spoken_text, transcribe

HERE = Path(__file__).resolve().parent
AC = python(ROOT / "studio-acoustic/env")
RATE = 24000


def pcm(path):
    with wave.open(str(path)) as f:
        if (f.getnchannels(), f.getframerate(), f.getsampwidth()) != (1, RATE, 2):
            raise ValueError("音轨格式有误")
        return np.frombuffer(f.readframes(f.getnframes()), dtype="<i2")


def save_pcm(path, x):
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, RATE, 0, "NONE", ""))
        f.writeframes(x.astype("<i2").tobytes())


def raw(job):
    return vp.STORE / "raw" / vp.digest(job)


def take(role, job):
    return vp.STORE / "takes" / vp.digest([role, job, vp.PROCESSING, "full-context-v2"])


def checked(path):
    p = path / "check.json"
    if p.exists() and (path / "voice.wav").exists():
        data = vp.read(p)
        if (
            data["sha"] == vp.sha(path / "voice.wav")
            and Path(data["dry"]).exists()
            and data["drySha"] == vp.sha(data["dry"])
        ):
            return data
    return None


def rendered(job):
    p = raw(job)
    return (
        (p / "dry.wav").exists()
        and (p / "run.json").exists()
        and vp.read(p / "run.json")["request"] == job
        and vp.read(p / "run.json").get("sha") == vp.sha(p / "dry.wav")
    )


def synthesize(jobs):
    missing = {vp.digest(j): j for j in jobs if not rendered(j)}
    if not missing:
        return
    runtime = next(iter(missing.values())).get("acceleration", {}).get("runtime", "env")
    worker = accel.interpreter(runtime)
    if any(
        j.get("acceleration", {}).get("runtime", "env") != runtime
        for j in missing.values()
    ):
        raise ValueError("不能混用推理环境")
    if any(
        j["revision"] != vp.SOURCE["revision"] or j["model"] != vp.SOURCE["model"]
        for j in missing.values()
    ):
        raise ValueError("角色模型与本地模型不一致")
    if not worker.exists() or not (vp.QWEN / "model").exists():
        raise ValueError("未找到本地 Qwen3-TTS，停止制作")
    subprocess.run(
        [worker, HERE / "voice_synth.py"],
        input=json.dumps(list(missing.values())).encode(),
        stdout=sys.stderr,
        check=True,
    )


def listen_windows(samples, rows, target):
    """Partition an existing take for ASR only. Never splice the actual narration."""
    gaps = [
        (round((a["end"] + b["start"]) * RATE / 2), b["start"] - a["end"])
        for a, b in itertools.pairwise(rows)
    ]
    start = 0
    while len(samples) - start > (target + 3) * RATE:
        candidates = [
            (abs((at - start) / RATE - target) - 2 * min(gap, 0.8), at)
            for at, gap in gaps
            if target * 0.58 < (at - start) / RATE < target + 2.9
        ]
        end = min(candidates)[1] if candidates else start + target * RATE
        yield samples[start:end]
        start = end
    yield samples[start:]


def long_asr(file, text, rows):
    audio = pcm(file)
    passes = []
    with tempfile.TemporaryDirectory() as directory:
        for seconds in (10, 6):
            parts = []
            for i, part in enumerate(listen_windows(audio, rows, seconds)):
                path = Path(directory) / f"{seconds}-{i}.wav"
                save_pcm(path, part)
                transcript = transcribe(path)
                if transcript is None:
                    raise ValueError("离线转写不可用")
                parts.append(transcript)
            passes.append("".join(parts))
    return passes, all(not heard or needs_review(text, heard) for heard in passes)


def asr(file, text):
    heard = transcribe(file)
    if heard is None:
        raise ValueError("离线转写不可用")
    if heard and not needs_review(text, heard):
        return [heard], False
    with tempfile.TemporaryDirectory() as path:
        other = Path(path) / "pad.wav"
        save_pcm(other, np.pad(pcm(file), (3600, 5400)))
        second = transcribe(other)
    return [heard, second], not second or needs_review(text, second)


def drift(reference, stats):
    if not reference:
        return []
    delta = 12 * math.log2(stats["f0"] / reference["f0"])
    ratio = stats["centroid"] / reference["centroid"]
    if abs(delta) > 5 or not 0.625 < ratio < 1.6:
        return [f"与参考音高相差 {delta:+.1f} 半音，频谱重心比 {ratio:.2f}，复听音色"]
    return []


def break_detected(report):
    rows = report["syllables"]
    for e in report["after"]:
        if e["priority"] != "优先复听" or e["end"] - e["start"] < 0.32:
            continue
        for prev, row in itertools.pairwise(rows):
            if row.get("pauseMs", 0) <= 240 or abs(row["start"] - e["end"]) > 0.16:
                continue
            if row["offset"] and (
                e["start"] >= prev["end"] - 0.06
                or (prev["ms"] < 60 and all(p["level"] < -45 for p in prev["phones"]))
            ):
                return True
    return False


def audit_phrases(file, text, rows):
    """Check whole non-overlapping clauses on the same take, never replace audio."""
    audio = pcm(file)
    if not rows or "".join(r["char"] for r in rows) != re.sub("[^一-鿿]", "", text):
        return None
    # Boundaries come from alignment, not what the recognizer guesses.
    rests = [
        i
        for i in range(1, len(rows))
        if not rows[i]["offset"] and rows[i]["start"] - rows[i - 1]["end"] >= 0.12
    ]
    boundaries = [0, *rests, len(rows)]
    offsets = [
        0,
        *(round((rows[i]["start"] + rows[i - 1]["end"]) * RATE / 2) for i in rests),
        len(audio),
    ]
    # Prefer short clauses, but keep up to a full 33s of context for
    # utterance-initial tones, names and commands. Every sample must still be
    # covered exactly once, including intervening pauses.
    reach = {0: []}
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "phrase.wav"
        for j in range(1, len(offsets)):
            if j < len(offsets) - 1 and offsets[j + 1] - offsets[j] < RATE // 4:
                continue
            candidates = [
                i for i in reach if RATE * 1.8 <= offsets[j] - offsets[i] <= RATE * 33
            ]
            for i in sorted(
                candidates, key=lambda i: abs(offsets[j] - offsets[i] - RATE * 8)
            ):
                a, b = offsets[i], offsets[j]
                save_pcm(path, audio[a:b])
                heard = transcribe(path)
                target = "".join(r["char"] for r in rows[boundaries[i] : boundaries[j]])
                if heard and not needs_review(target, heard):
                    reach[j] = reach[i] + [
                        dict(startSample=a, endSample=b, heard=heard)
                    ]
                    break
    parts = reach.get(len(offsets) - 1)
    if parts and not needs_review(text, "".join(p["heard"] for p in parts)):
        return parts


def analyze(pairs):
    """Review whole takes. Only the recognizer uses windows."""
    if not pairs:
        return
    with tempfile.TemporaryDirectory() as path:
        temp = Path(path)
        inputs = temp / "input"
        inputs.mkdir()
        cfg = {}
        for i, (role, job) in enumerate(pairs):
            file = inputs / f"{i}.wav"
            match_loudness(raw(job) / "dry.wav", file)
            aligned = spoken_text(job["text"])
            file.with_suffix(".txt").write_text(aligned)
            cfg[str(i)] = {"reference": role.get("stats", {}), "text": aligned}
        vp.write(temp / "plan.json", cfg)
        subprocess.run(
            [AC, HERE / "voice_finish.py", temp], check=True, stdout=sys.stderr
        )
        for i, (role, job) in enumerate(pairs):
            file = temp / f"{i}.wav"
            report = vp.read(file.with_suffix(".json"))
            report["warnings"] += drift(role.get("stats"), report["stats"])
            aligned = cfg[str(i)]["text"]
            if len(aligned) > 96:
                heard, mismatch = long_asr(file, aligned, report["syllables"])
            else:
                heard, mismatch = asr(file, aligned)
            if mismatch and len(aligned) > 96:
                parts = audit_phrases(file, aligned, report["syllables"])
                if parts:
                    report["phraseAudit"] = parts
                    heard.append("".join(p["heard"] for p in parts))
                    report["warnings"].append(
                        "已按自然停顿复测同一条录音全文，原转写差异保留供核对"
                    )
                    mismatch = False
            if len(heard) > 1 and (mismatch or len(set(heard)) > 1):
                report["warnings"].append("多次转写需要核对")
            if report["after"]:
                report["warnings"].append("查看声学复听提示")
            broken = break_detected(report)
            dest = take(role, job)
            dest.mkdir(exist_ok=True, parents=True)
            dry = raw(job) / "dry.wav"
            report.update(
                dry=str(dry),
                drySha=vp.sha(dry),
                sha=vp.sha(file),
                run=vp.read(raw(job) / "run.json"),
                transcripts=heard,
                issue="读音或内容不一致"
                if mismatch
                else "明显词内断裂"
                if broken
                else "",
            )
            shutil.copyfile(file, dest / "voice.wav")
            vp.write(dest / "check.json", report)
            vp.record("check", id=role["id"], folder=str(dest), issue=report["issue"])


def paragraphs(opts):
    lines = opts.get("paragraphs") or [{"text": opts.get("text", "")}]
    if opts.get("continuous", True) is not True:
        raise ValueError("工作室配音须整稿一次合成，不能分段生成")
    text = ""
    for line in lines:
        if "pauseMs" in line or "after" in line:
            raise ValueError("请在整稿生成后按实际静音位置安排等待，不能按段停顿")
        words = spoken_text(line.get("reading") or line["text"])
        if not words.strip():
            raise ValueError("讲稿不能为空")
        if text and not text.endswith(tuple("，。！？")):
            text += "。"
        text += words
    return [{"text": text, "pauseMs": 0}]


def particle_ambiguity(script, attempts, rows):
    """A weak Mandarin structural particle can be written 的 in ASR.
    Require consistent evidence from both contexts on two different takes.
    Do not generalize to lexical 得 (obtain/must), omissions or adjacent edits.
    """
    if len(attempts) < 2:
        return False
    expected = re.sub("[^一-鿿]", "", script)
    heard = [t for a in attempts[-2:] for t in a["heard"]]
    if len(heard) != 4 or not all(heard) or len(set(heard)) != 1:
        return False
    recognized = re.sub("[，。！？、,.!? ]", "", heard[0])
    if len(expected) != len(recognized) or len(rows) != len(expected):
        return False
    diffs = [
        i for i, (a, b) in enumerate(zip(expected, recognized, strict=True)) if a != b
    ]
    return bool(diffs) and all(
        i > 0
        and expected[i] == "得"
        and recognized[i] == "的"
        and re.match("太|很|比较|特别|非常|更|真|这么|那么", expected[i + 1 :])
        and rows[i]["char"] == "得"
        and 50 <= rows[i]["ms"] <= 180
        and rows[i].get("f0")
        and rows[i]["pauseMs"] < 60
        for i in diffs
    )


def voice_request(role, text, attempt):
    # Keep the Mandarin syllable spelling for MFA, and let Qwen read the letters.
    performance = re.sub(r" +(?=[，。！？])", "", text.replace("诶艾", " A I ")).strip()
    job = vp.request(role, performance, attempt)
    if len(text) > 96:
        # Local codec runs at 12.5 frames/s. Allow a slow delivery and punctuation.
        units = len(re.sub("[，、。！？ ]", "", text))
        budget = max(
            1792, math.ceil((units / 3 + (len(text) - units) * 0.45 + 6) * 12.5)
        )
        if budget + 4 * len(performance) + 512 > 32768:
            raise ValueError("整稿超出本地模型上下文，请保留操作和规则并精简重复表述")
        job["options"] = dict(job["options"], max_new_tokens=budget)
    return job


def resolve(role, lines, *, condensed=False, config=None):
    if len(lines) != 1:
        raise ValueError("只允许一次合成完整旁白")
    original = text = lines[0]["text"]
    attempts = []
    for n in range(1 if condensed or config else 3):
        job = voice_request(role, text, n)
        if config:
            job["acceleration"] = config
        folder = take(role, job)
        rec = checked(folder)
        cached = bool(rec)
        if not cached:
            synthesize([job])
            analyze([(role, job)])
            rec = checked(folder)
        if not rec:
            raise ValueError("配音记录或干声损坏")
        attempt = dict(
            check=str(folder / "check.json"),
            cached=cached,
            issue=rec["issue"],
            seed=job["seed"],
            heard=rec["transcripts"],
        )
        attempts.append(attempt)
        if config and (
            rec["coverage"] != 1
            or rec["run"]["request"] != job
            or rec["issue"]
            or break_detected(rec)
            or drift(role["stats"], rec["stats"])
        ):
            raise ValueError("加速结果质检未通过")
        if break_detected(rec):
            attempt["issue"] = "词内长间隔与音素边界异常"
            text = (
                original.replace("。", "，").rstrip("，") + "。" if n == 0 else original
            )
            continue
        if rec["issue"] == "读音或内容不一致" and particle_ambiguity(
            original, attempts, rec["syllables"]
        ):
            warning = "结构助词得与的转写有差异，保留原稿并复听"
            attempt.update(issue="", review=warning)
            rec = dict(rec, warnings=[*rec["warnings"], warning])
        if not attempt["issue"]:
            return [(folder, rec)], [attempts]
        text = original.replace("，", "。", 1) if n == 0 else original
    vp.record("blocked", id=role["id"], attempts=[attempts], condensed=condensed)
    action = (
        "精简稿仍不合格，停止回传"
        if condensed
        else "两次重试后仍需核对，停止交付。保留所有步骤和规则，仅精简重复措辞后用 condensedRetry:true 整篇再配一次"
    )
    raise ValueError(f"{action}。{attempt['issue']}，详见 {attempt['check']}")


def measure(file):
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-i",
        file,
        "-af",
        "loudnorm=I=-17:TP=-2:print_format=json",
        "-f",
        "null",
        "-",
    ]
    log = subprocess.run(cmd, capture_output=True, text=True, check=True).stderr
    info = measurement(log)
    return {"lufs": float(info["input_i"]), "peak": float(info["input_tp"])}


def mix(source, dst):
    meta = match_loudness(source, dst)
    info = measure(dst)
    if info["peak"] > -2 or abs(info["lufs"] + 17) > 0.5:
        dst.unlink()
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-i",
                source,
                "-af",
                "loudnorm=I=-17:TP=-2.6:LRA=9",
                "-ar",
                "24000",
                dst,
            ],
            check=True,
        )
        info = measure(dst)
        meta["remix"] = True
    if info["peak"] > -2 or abs(info["lufs"] + 17) > 0.6:
        raise ValueError(f"响度或真峰值超限 {info}")
    return dict(**meta, **info)


def cues(rows, start, text):
    boundaries = {
        len(re.sub("[^一-鿿]", "", text[: m.start()]))
        for m in re.finditer("[，。！？]", text)
    }
    out = []
    i = 0
    while i < len(rows):
        j = i + 1
        while (
            j < len(rows)
            and rows[j]["start"] - rows[j - 1]["end"] < 0.29
            and (j - i < 15 or rows[j]["offset"] > 0)
        ):
            j += 1
        candidates = [k for k in boundaries if i + 4 <= k < j and len(rows) - k >= 4]
        if candidates and j < len(rows) and j - i >= 15:
            j = max(candidates)
        # Keep one- or two-character endings with their phrase, even mid-script.
        if j not in boundaries and j - i >= 15:
            for k in range(j, min(i + 18, j + 2, len(rows))):
                if rows[k]["start"] - rows[k - 1]["end"] >= 0.29:
                    break
                if (
                    k + 1 in boundaries
                    or k + 1 == len(rows)
                    or rows[k + 1]["start"] - rows[k]["end"] >= 0.29
                ):
                    j = k + 1
                    break
        # Keep the spoken letter pair together and use its display spelling.
        if j < len(rows) and rows[j - 1]["char"] + rows[j]["char"] == "诶艾":
            j += 1
        label = "".join(r["char"] for r in rows[i:j])
        out.append(
            {
                "start": round(start + rows[i]["start"], 3),
                "end": round(start + rows[j - 1]["end"], 3),
                "text": label.replace("诶艾", "AI"),
            }
        )
        i = j
    return out


def srt(rows):
    def stamp(t):
        s, ms = divmod(round(1000 * t), 1000)
        return f"{s // 3600:02}:{s // 60 % 60:02}:{s % 60:02},{ms:03}"

    return "\n".join(
        f"{i}\n{stamp(r['start'])} --> {stamp(r['end'])}\n{r['text']}\n"
        for i, r in enumerate(rows, 1)
    )


def trim_quiet(x, rows):
    """Shorten only confirmed digital silence. Keep real breaths and action waits."""
    cuts = []
    step = RATE // 100
    for prev, row in itertools.pairwise(rows):
        gap = row["start"] - prev["end"]
        if gap < 0.85 or row["offset"] or min(prev["ms"], row["ms"]) < 60:
            continue
        start = round((prev["end"] + 0.07) * RATE)
        end = round((row["start"] - 0.07) * RATE)
        block = x[start:end]
        # Only nearly silent runs below -66 dBFS qualify.
        quiet = (
            np.max(
                np.abs(
                    block[: len(block) // step * step].astype(float).reshape(-1, step)
                ),
                axis=1,
            )
            <= 16
        )
        edges = np.flatnonzero(np.diff(np.r_[False, quiet, False].astype(int))).reshape(
            -1, 2
        )
        if not len(edges):
            continue
        lo, hi = max(edges, key=lambda e: e[1] - e[0])
        length = min(int((gap - 0.56) * 100), int(hi - lo) - 4)
        if length < 6:
            continue
        a = start + (int(lo) + 2) * step
        cuts.append((a, a + length * step))
    if not cuts:
        return x, rows, []

    def adjust(t):
        return t - sum(b - a for a, b in cuts if b <= round(t * RATE)) / RATE

    for a, b in reversed(cuts):
        x = np.concatenate([x[:a], x[b:]])
    # Phones and edit evidence remain relative to the preserved pre-trim file.
    shifted = [
        dict(row, start=adjust(row["start"]), end=adjust(row["end"])) for row in rows
    ]
    return x, shifted, [{"start": a / RATE, "end": b / RATE} for a, b in cuts]


def continuity(samples, rows):
    """Compare adjacent passages. Phonetic content affects both metrics; flag for listening only."""
    readings = []
    alerts = []
    begin = 0
    for end, row in enumerate(rows, 1):
        # Keep short endings in the last measurement rather than silently dropping them.
        if end < len(rows) and (
            end - begin < 24
            or len(rows) - end < 12
            or (end - begin < 42 and rows[end]["start"] - row["end"] < 0.16)
        ):
            continue
        part = rows[begin:end]
        begin = end
        hz = [r["f0"] for r in part if r.get("f0")]
        if len(hz) < 12:
            continue
        lo, hi = part[0]["start"], row["end"]
        a = samples[round(lo * RATE) : round(hi * RATE)].astype(float) / 32768
        if len(a) < 720:
            continue
        frames = np.lib.stride_tricks.sliding_window_view(a, 720)[::240]
        active = frames[np.mean(frames**2, axis=1) > 10**-3.5]
        if not len(active):
            continue
        power = np.mean(abs(np.fft.rfft(active * np.hanning(720))) ** 2, axis=0)
        ratio = 10 * math.log10(
            (power[60:180].sum() + 1e-12) / (power[3:60].sum() + 1e-12)
        )
        pitch = float(np.median(hz))
        if readings:
            last = readings[-1]
            change = 12 * math.log2(pitch / last["pitchHz"])
            if abs(change) > 4 or abs(ratio - last["highDb"]) > 4:
                alerts.append(
                    f"{lo:.2f}s 前后音高变化 {change:+.1f} 半音，高低频能量比变化 {ratio - last['highDb']:+.1f} dB，请复听衔接"
                )
        readings.append(
            {
                "start": round(lo, 3),
                "end": round(hi, 3),
                "pitchHz": round(pitch, 1),
                "highDb": round(ratio, 2),
            }
        )
    return readings, alerts


def extend_silence(samples, rows, waits):
    """Lengthen a verified rest after a spoken character, preserving the take."""
    changes = []
    shifted = [dict(r) for r in rows]
    previous = 0
    for item in waits:
        k, ms = item["afterChar"], item["addMs"]
        if (
            type(k) is not int
            or not previous < k < len(rows)
            or type(ms) is not int
            or not 0 < ms <= 30000
            or rows[k]["offset"]
        ):
            raise ValueError("等待须按升序指定合法的词间位置及毫秒数")
        previous = k
        lo = round((shifted[k - 1]["end"] + 0.018) * RATE)
        hi = round((shifted[k]["start"] - 0.018) * RATE)
        # Require a 12.5 ms quiet neighbourhood and a near-zero crossing.
        picks = range(lo + 150, hi - 150, 36)

        def peak(i):
            return int(np.max(np.abs(samples[i - 150 : i + 150].astype(float))))

        if not picks or peak(at := min(picks, key=peak)) > 90:
            raise ValueError(f"第{k}字后无可靠静音，请调整操作时序")
        at += int(np.argmin(np.abs(samples[at - 72 : at + 73].astype(float)))) - 72
        if abs(int(samples[at])) > 16:
            raise ValueError(f"第{k}字后没有可安全延长的静音")
        n = round(ms * RATE / 1000)
        samples = np.concatenate(
            [samples[:at], np.zeros(n, dtype=samples.dtype), samples[at:]]
        )
        changes.append(dict(afterChar=k, sample=at, count=n))
        for r in shifted[k:]:
            r["start"] += n / RATE
            r["end"] += n / RATE
    return samples, shifted, changes


def _assemble(role, lines, file, waits=(), *, condensed=False, config=None):
    takes, attempts = resolve(role, lines, condensed=condensed, config=config)
    ((folder, rec),) = takes
    (line,) = lines
    samples, rows, cuts = trim_quiet(pcm(folder / "voice.wav"), rec["syllables"])
    samples, rows, additions = extend_silence(samples, rows, waits)
    warnings = list(rec["warnings"])
    for i, (a, b) in enumerate(itertools.pairwise(rows)):
        if (
            b["start"] - a["end"] > 0.45
            and a["ms"] < 100
            and not a.get("f0")
            and a.get("phones")
            and max(p["level"] for p in a["phones"]) < -35
        ):
            warnings.append(
                f"{a['start']:.2f}s 第{i + 1}字疑似对齐到气声，请按波形核对字幕入点"
            )
    if cuts:
        warnings.append("已缩短过长的纯静音，请复核节奏")
    src = file.with_name("combined.wav")
    save_pcm(src, samples)
    readings, alerts = continuity(samples, rows)
    if alerts and config:
        raise ValueError("加速后声音连续性异常")
    segment = dict(
        **line,
        start=round(rows[0]["start"], 4),
        end=round(rows[-1]["end"], 4),
        stats=rec["stats"],
        edits=rec["edits"],
        quietCuts=cuts,
        waits=additions,
        origin=0,
        dry=rec["dry"],
        attempts=attempts[0],
        coverage=rec["coverage"],
        run=rec["run"],
        after=rec["after"],
    )
    return dict(
        continuity=readings,
        segments=[segment],
        timeline=cues(rows, 0, line["text"]),
        warnings=warnings + alerts,
        mix=mix(src, file),
        retryCount=len(attempts[0]) - 1,
        cached=attempts[0][-1]["cached"],
    )


def assemble(role, lines, file, waits=(), *, condensed=False):
    if len(lines) != 1:
        raise ValueError("只允许一次合成完整旁白")
    with accel.lock():
        profile = {}
        if role["id"] == "z2":
            base = voice_request(role, lines[0]["text"], 0)
            previous = checked(take(role, base))
            if (
                not previous
                or previous["issue"]
                or previous.get("run", {}).get("request") != base
            ):
                profile = accel.select()
            if profile.get("status") == "approved":
                cfg = dict(profile["candidate"], fingerprint=profile["fingerprint"])
                try:
                    return _assemble(
                        role, lines, file, waits, condensed=condensed, config=cfg
                    )
                except (
                    ArithmeticError,
                    RuntimeError,
                    ValueError,
                    subprocess.SubprocessError,
                    OSError,
                ) as error:
                    file.unlink(missing_ok=True)
                    # Never resume a partial take or retry a failed accelerator on this run.
                    profile = accel.save(
                        dict(profile, status="failed", reason=str(error)[-300:])
                    )
        result = _assemble(role, lines, file, waits, condensed=condensed)
        if profile.get("status") in ("pending", "failed"):
            result["acceleration"] = profile
        return result


def render(opts, dest, preview=False):
    start = time.monotonic()
    spec = vp.plan(opts)
    if spec and spec.get("skip"):
        return {"skipped": True}
    if not spec:
        raise ValueError("请指定角色或教学演示类型")
    role = vp.profile(spec)
    if not role["confirmed"] and not preview:
        raise ValueError("新角色请先 voice-preview，用户试听确认后才能配音")
    if preview and role["confirmed"]:
        raise ValueError("请直接使用已确认角色")
    lines = paragraphs(opts)
    if preview and (len(lines) != 1 or not 28 <= len(lines[0]["text"]) <= 68):
        raise ValueError("试听请提供一段约四十五字的讲稿")
    report = dest.with_suffix(".voice.json")
    timing = dest.with_suffix(".narration.srt")
    if dest.suffix != ".wav" or any(p.exists() for p in (dest, report, timing)):
        raise ValueError("请使用新的 WAV 和记录路径")
    dest.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as path:
        file = Path(path) / "final.wav"
        exact = False
        result = assemble(
            role,
            lines,
            file,
            opts.get("waits", []),
            condensed=opts.get("condensedRetry", False),
        )
        duration = round(len(pcm(file)) / RATE, 4)
        if preview:
            if not 9 <= duration <= 16:
                raise ValueError(f"短样 {duration} 秒，请调整讲稿至约十至十五秒")
            result["token"] = vp.preview(
                role, file, lines[0]["text"], result["segments"][0]["stats"]
            )
        result.update(
            sha=vp.sha(file),
            engine="qwen",
            speaker=role["id"],
            role=role,
            preview=preview,
            script=lines,
            original=opts,
            duration=duration,
            elapsedSeconds=round(time.monotonic() - start, 3),
            exact=exact,
        )
        rec = result["segments"][0].get("run", {})
        result["performance"] = {
            k: rec.get(k) for k in ("device", "threads", "load", "inference", "seconds")
        }
        if not preview:
            vp.register_take(result)
        timing.write_text(srt(result["timeline"]))
        vp.write(report, result)
        file.replace(dest)
    vp.record(
        "preview" if preview else "use",
        id=role["id"],
        version=role["version"],
        description=role["description"],
        report=str(report),
        sha=result["sha"],
    )
    return dict(
        file=str(dest),
        record=str(report),
        srt=str(timing),
        **{
            k: result[k]
            for k in (
                "engine",
                "speaker",
                "duration",
                "warnings",
                "retryCount",
                "cached",
                "exact",
                "elapsedSeconds",
                "acceleration",
                "performance",
                "token",
            )
            if k in result
        },
    )


if __name__ == "__main__":
    print(
        json.dumps(
            render(json.load(sys.stdin), Path(sys.argv[1]), sys.argv[2] == "preview"),
            ensure_ascii=False,
        )
    )

"""Offline Mandarin alignment and acoustic review. No ASR or source-name features."""

from runtime import ROOT, bins, WIN
import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from collections import defaultdict
from pathlib import Path

import jieba
import numpy as np
import parselmouth as pm
from scipy.io import wavfile

HOME = ROOT / "studio-acoustic"
SR = 24000


def save(p, data):
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))


def script(path):
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix == ".json":
        text = "".join(p["text"] for p in json.loads(text)["paragraphs"])
    text = re.sub(r"[\s，。！？、：；“”‘’,.?!:;…「」《》（）()\-]", "", text)
    if not re.fullmatch("[一-鿿]+", text):
        raise ValueError("请提供已展开数字和外语的普通话汉字讲稿")
    return text


def dictionary(chars, destination):
    lex = defaultdict(set)
    for line in (
        (HOME / "mandarin_mfa/dictionary/mandarin_china_mfa.dict")
        .read_text()
        .splitlines()
    ):
        fields = line.split()
        if fields and fields[0] in chars:
            lex[fields[0]].add(" ".join(fields[5:]))
        # Our local MFA dictionary lists 覆盖, but lacks isolated 覆.
        # Only borrow the verified first syllable from this specific entry.
        if "覆" in chars and fields[:1] == ["覆盖"] and fields[5:7] == ["f", "u˥˩"]:
            lex["覆"].add(" ".join(fields[5:7]))
    missing = chars - lex.keys()
    if missing:
        raise ValueError("词典缺字，不能可靠对齐 " + "".join(sorted(missing)))
    # Each syllable is an independent token, allowing medial silence. Retain
    # lexical word boundaries separately, never insert a pause at punctuation.
    with destination.open("w") as out:
        for ch in sorted(chars):
            for pron in sorted(lex[ch]):
                print(token(ch), pron, sep="\t", file=out)


def token(ch):
    return "u" + format(ord(ch), "x")


def prepare(source, txt, temp):
    corpus = temp / "corpus"
    corpus.mkdir()
    files = sorted(source.glob("*.wav")) if source.is_dir() else [source]
    if not files or (txt and source.is_dir()):
        raise ValueError("需要单一音轨及讲稿，或 WAV 与同名 TXT 的目录")
    items = {}
    for i, file in enumerate(files):
        stem = f"clip{i:04d}"
        text = script(txt or file.with_suffix(".txt"))
        label = file.with_suffix(".speaker")
        speaker = (
            label.read_text().strip()
            if label.is_file() and label.read_text().strip()
            else stem
        )
        wav = temp / (stem + ".wav")
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-i",
                file,
                "-ac",
                "1",
                "-ar",
                str(SR),
                wav,
            ],
            check=True,
        )
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-i",
                wav,
                "-ar",
                "16000",
                corpus / wav.name,
            ],
            check=True,
        )
        (corpus / (stem + ".lab")).write_text(" ".join(map(token, text)))
        items[stem] = (file, text, speaker)
    dictionary(set("".join(x[1] for x in items.values())), temp / "chars.dict")
    return items


def align(temp):
    root = HOME / "local"
    env = dict(
        os.environ,
        PATH=os.pathsep.join([*map(str, bins(root)), os.environ["PATH"]]),
        MFA_ROOT_DIR=str(temp / "state"),
        HF_HUB_OFFLINE="1",
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        NUMBA_NUM_THREADS="1",
    )
    env.pop("PYTHONPATH", None)
    args = [
        root / ("Scripts/mfa.exe" if WIN else "bin/mfa"),
        "align",
        temp / "corpus",
        temp / "chars.dict",
        HOME / "mandarin_mfa.zip",
        temp / "aligned",
        "--output_format",
        "json",
        "--no_tokenization",
        "--clean",
        "--num_jobs",
        "2",
        "--speaker_characters",
        "8",
    ]
    with (temp / "alignment.log").open("w") as log:
        result = subprocess.run(
            args, env=env, stdout=log, stderr=log, check=False, timeout=900
        )
    if result.returncode:
        raise RuntimeError((temp / "alignment.log").read_text()[-2000:])


def intervals(mask):
    return np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2)


def spectrum(x):
    frames = np.lib.stride_tricks.sliding_window_view(x, 480)[::120]
    db = 10 * np.log10(np.mean(frames**2, axis=1) + 1e-12)
    power = abs(np.fft.rfft(frames * np.hanning(480))) ** 2
    hz = np.fft.rfftfreq(480, 1 / SR)
    total = power.sum(axis=1) + 1e-15
    centroid = power @ hz / total
    high = power[:, hz >= 3000].sum(axis=1) / total
    return db, centroid, high


def gaps(db):
    reference = np.percentile(db, 95)
    return [
        (a * 0.005 + 0.010, b * 0.005 + 0.010)
        for a, b in intervals(db < reference - 40)
        if a and b < len(db) and b - a > 20
    ]


def median(values):
    good = [float(v) for v in values if np.isfinite(v) and v > 0]
    return round(float(np.median(good)), 2) if good else None


def track(x):
    sound = pm.Sound(x, sampling_frequency=SR)
    initial = sound.to_pitch(time_step=0.005, pitch_floor=70, pitch_ceiling=500)
    center = median(initial.selected_array["frequency"])
    if not center:
        raise ValueError("未找到有效基频")
    pitch = sound.to_pitch(
        time_step=0.005,
        pitch_floor=max(65, center * 0.48),
        pitch_ceiling=min(600, center * 2.2),
    )
    formants = sound.to_formant_burg(
        time_step=0.005, maximum_formant=5500 if center > 175 else 5000
    )
    return center, pitch, formants


def lexical(text):
    words = []
    for word in jieba.lcut(text, HMM=False):
        words.extend([(word, i) for i in range(len(word))])
    return words


def inspect_clip(x, text, aligned):
    tiers = json.loads(aligned.read_text())["tiers"]

    def entries(label):
        return next(t["entries"] for k, t in tiers.items() if k.lower().endswith(label))

    words = [w for w in entries("words") if w[2] not in ("", "sil", "<eps>")]
    phones = entries("phones")
    if [w[2] for w in words] != list(map(token, text)):
        raise ValueError("字级对齐结果与讲稿不符")
    db, centroid, high = spectrum(x)
    ref = float(np.percentile(db, 95))
    center, pitch, formants = track(x)
    pt = pitch.xs()
    freq = pitch.selected_array["frequency"]
    cuts = gaps(db)
    rows = []
    findings = []
    for i, ((start, end, _), (word, offset)) in enumerate(
        zip(words, lexical(text), strict=True)
    ):
        row = {
            "char": text[i],
            "word": word,
            "offset": offset,
            "start": start,
            "end": end,
            "ms": round((end - start) * 1000),
            "phones": [],
        }
        local = [
            (a, b, p)
            for a, b, p in phones
            if start <= (a + b) / 2 < end and p not in ("", "sil", "spn")
        ]
        if i:
            row["pauseMs"] = round((start - words[i - 1][1]) * 1000)
            gap = next(
                (
                    (a, b)
                    for a, b in cuts
                    if a < start + 0.04
                    and b > words[i - 1][1] - 0.04
                    and (a + b) / 2 > words[i - 1][0]
                    and (a + b) / 2 < end
                ),
                None,
            )
            if gap:
                a, b = gap
                row["gapBeforeMs"] = round((b - a) * 1000)
                # Exclude aspirated stops and weak but sustained frication.
                ia, ib = round((a - 0.01) / 0.005), round((b - 0.01) / 0.005)
                depth = round(ref - float(np.median(db[ia:ib])), 1)
                closure = not local or (
                    local[0][2].startswith(("p", "t", "k", "ʈ")) and row["pauseMs"] < 80
                )
                clear = (
                    not closure
                    and depth >= 46
                    and float(np.mean(high[ia:ib] > 0.6)) < 0.45
                )
                if offset and clear:
                    findings.append(
                        {
                            "priority": "优先复听",
                            "type": "词内低能量中断",
                            "word": word,
                            "boundary": text[i - 1 : i + 1],
                            "start": round(a, 3),
                            "end": round(b, 3),
                            "evidence": f"词内低能量持续{row['gapBeforeMs']}毫秒，中位能量低于参考{depth}分贝",
                        }
                    )
                elif offset or b - a > 0.85:
                    findings.append(
                        {
                            "priority": "一般提示",
                            "type": "衔接待核实",
                            "word": word,
                            "start": round(a, 3),
                            "end": round(b, 3),
                            "evidence": f"低能量{row['gapBeforeMs']}毫秒，需排除辅音或操作等待",
                        }
                    )
        for a, b, p in local:
            lo = max(0, round((a - 0.01) / 0.005))
            hi = max(lo + 1, round((b - 0.01) / 0.005))
            vals = db[lo:hi]
            if not len(vals):
                continue
            ph = {
                "phone": p,
                "start": a,
                "end": b,
                "ms": round((b - a) * 1000),
                "level": round(float(np.median(vals)) - ref, 2),
            }
            if len(vals) > 1:
                ph["spectralShiftHz"] = round(
                    float(
                        np.percentile(centroid[lo:hi], 90)
                        - np.percentile(centroid[lo:hi], 10)
                    )
                )
            if "̩" not in p and re.search("[ɕsʂʐfxzʃ]", p):
                ph.update(
                    centroidHz=round(float(np.median(centroid[lo:hi]))),
                    highRatio=round(float(np.mean(high[lo:hi])), 3),
                    onsetDbMs=round(
                        float(np.max(vals) - vals[0]) / max(5.0, 5.0 * np.argmax(vals)),
                        3,
                    ),
                )
            if re.search("[aeiouyɤəɛɔɑɚʊɪɿɨɻ̩]", p) and b - a >= 0.035:
                times = np.linspace(a + 0.2 * (b - a), b - 0.2 * (b - a), 5)
                for j in [1, 2]:
                    curve = [formants.get_value_at_time(j, t) for t in times]
                    ph[f"f{j}"] = median(curve)
                    ph[f"f{j}Track"] = [median([v]) for v in curve]
                ph["f0Track"] = [
                    median(freq[(pt >= l) & (pt < r)])
                    for l, r in zip(np.linspace(a, b, 4), np.linspace(a, b, 4)[1:])
                ]
                values = [v for v in ph["f0Track"] if v]
                if len(values) > 1:
                    ph["toneST"] = round(12 * np.log2(values[-1] / values[0]), 2)
            row["phones"].append(ph)
        row["f0"] = median(freq[(pt >= start) & (pt < end)])
        if i and rows[-1]["f0"] and row["f0"]:
            row["stepST"] = round(12 * np.log2(row["f0"] / rows[-1]["f0"]), 2)
        if i >= 4:
            row["windowCps"] = round(5 / max(0.01, end - rows[-4]["start"]), 2)
        rows.append(row)
    duration = len(x) / SR
    return {
        "duration": round(duration, 4),
        "coverage": sum(bool(r["phones"]) for r in rows) / len(text),
        "pitchHz": center,
        "syllables": rows,
        "findings": findings,
        "lowEnergyMs": [[round(a * 1000), round(b * 1000)] for a, b in cuts],
    }


def compare(records):
    # Same voice and lexical position. Equal PCM snippets count only once.
    groups = defaultdict(list)
    limits = {
        "spectralShiftHz": (1500, "频谱变化"),
        "windowCps": (1.5, "五字局部语速"),
        "pauseMs": (120, "衔接间隔"),
        "ms": (30, "音节时长"),
        "stepST": (5, "相邻音高变化"),
        "centroidHz": (1200, "声母频谱重心"),
        "highRatio": (0.22, "声母高频占比"),
        "onsetDbMs": (1.5, "起音变化"),
        "f1": (180, "韵母F1"),
        "f2": (350, "韵母F2"),
        "toneST": (5, "韵母音高变化"),
        "level": (8, "音素能量"),
    }
    for rec in records:
        for i, r in enumerate(rec["syllables"]):
            key = (rec["speaker"], r["word"], r["offset"])
            for item in [r] + r["phones"]:
                for name in limits:
                    if item.get(name) is not None:
                        context = (
                            "".join(
                                t["char"] for t in rec["syllables"][max(0, i - 4) : i]
                            )
                            if name == "windowCps"
                            else (
                                rec["syllables"][i - 1]["char"]
                                if name in ("stepST", "pauseMs") and i
                                else ""
                            )
                        )
                        groups[key + (context, item.get("phone", ""), name)].append(
                            (rec, i, item[name])
                        )
    for key, items in groups.items():
        name = key[-1]
        floor, label = limits[name]
        for rec, i, v in items:
            r = rec["syllables"][i]
            peers = {
                other["syllables"][j]["pcm"]: u
                for other, j, u in items
                if other is not rec and other["syllables"][j]["pcm"] != r["pcm"]
            }
            if len(peers) < 3:
                continue
            r.setdefault("compared", []).append(name)
            vals = np.array(list(peers.values()))
            med = np.median(vals)
            if abs(v - med) > max(floor, 4.5 * np.median(abs(vals - med))):
                rec["findings"].append(
                    {
                        "priority": "一般提示",
                        "type": label,
                        "word": r["word"],
                        "metric": name,
                        "phone": key[-2],
                        "value": v,
                        "median": float(med),
                        "references": len(vals),
                        "start": r["start"],
                        "end": r["end"],
                        "evidence": f"{r['char']} {v}，同音色同位置中位数 {med:.2f}，参考数 {len(vals)}",
                    }
                )
    for rec in records:
        rec["comparedChars"] = sum(bool(r.get("compared")) for r in rec["syllables"])
        rec["comparison"] = (
            "证据不足" if not rec["comparedChars"] else "仅限有对照的音素"
        )
        rec["status"] = next(
            (
                p
                for p in ("优先复听", "一般提示")
                if any(e["priority"] == p for e in rec["findings"])
            ),
            "未发现明显异常" if rec["comparedChars"] else "证据不足",
        )


def plot_regions(regions, destination):
    """Each region consists of a label, PCM samples, syllables and time span."""
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.font_manager import FontProperties
    from scipy.signal import stft

    font = Path("/usr/share/fonts/opentype/source-han-cjk/SourceHanMono.ttc")
    prop = FontProperties(fname=font) if font.exists() else None
    fig, axes = plt.subplots(
        len(regions) * 2,
        1,
        figsize=(13, len(regions) * 2.4 + 0.5),
        layout="constrained",
    )
    for n, (label, x, rows, start, end) in enumerate(regions):
        top, bottom = axes[n * 2 : n * 2 + 2]
        i, j = round(start * SR), round(end * SR)
        y = x[i:j].astype(float)
        y /= max(1e-9, abs(y).max())
        top.plot((i + np.arange(len(y))) / SR, y, color="#177378", lw=0.38)
        top.set_ylim(-1.06, 1.52)
        top.set_ylabel(label, rotation=0, labelpad=26, weight="bold")
        top.set_xticks([])
        f, t, s = stft(y, SR, nperseg=480, noverlap=360)
        z = 20 * np.log10(abs(s) + 1e-9)
        bottom.pcolormesh(
            start + t,
            f / 1000,
            z,
            cmap="magma",
            vmin=z.max() - 65,
            vmax=z.max(),
            shading="auto",
            rasterized=True,
        )
        bottom.set_ylim(0, 9)
        bottom.set_ylabel("kHz")
        for ax in (top, bottom):
            ax.set_xlim(start, end)
            ax.spines[:].set_visible(False)
        top.set_yticks([])
        for k, r in enumerate(rows):
            c = (r["start"] + r["end"]) / 2
            if start < c < end:
                top.text(
                    c, 1.14, r["char"], ha="center", fontproperties=prop, fontsize=11
                )
                if r.get("gapBeforeMs") and k:
                    color = "#ef6232" if r["offset"] else "#458ad6"
                    for ax in (top, bottom):
                        ax.axvspan(
                            rows[k - 1]["end"], r["start"], color=color, alpha=0.32
                        )
        bottom.set_xlabel("s")
    fig.savefig(destination, dpi=120)
    plt.close(fig)


def scan(items, temp, dest):
    reports = []
    for stem, (path, text, speaker) in items.items():
        tick = time.monotonic()
        x = wavfile.read(temp / (stem + ".wav"))[1].astype(float) / 32768
        grid = next((temp / "aligned").rglob(stem + ".json"), None)
        if not grid:
            raise ValueError("缺少对齐结果 " + stem)
        rec = inspect_clip(x, text, grid)
        rec.update(
            speaker=speaker,
            file=path.name,
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        )
        for r in rec["syllables"]:
            a, b = round(r["start"] * SR), round(r["end"] * SR)
            mid = (a + b) // 2
            r["pcm"] = hashlib.sha256(x[mid - 120 : mid + 120].tobytes()).hexdigest()[
                :16
            ]
        rec["analysisSeconds"] = round(time.monotonic() - tick, 3)
        reports.append(rec)
    compare(reports)
    for rec in reports:
        file = Path(rec["file"])
        x = None
        snippets = {}
        for i, event in enumerate(rec["findings"]):
            if x is None:
                stem = next(s for s, item in items.items() if item[0].name == file.name)
                x = wavfile.read(temp / (stem + ".wav"))[1]
            a = max(0, round((event["start"] - 1.4) * SR))
            b = round((event["end"] + 1.4) * SR)
            if (a, b) in snippets:
                event["clip"] = snippets[a, b]
                continue
            event["clip"] = snippets[a, b] = f"{file.stem}-{i:02d}.wav"
            wavfile.write(dest / event["clip"], SR, x[a:b])
            if event["priority"] == "优先复听":
                event["plot"] = Path(event["clip"]).with_suffix(".png").name
                plot_regions(
                    [("PCM", x, rec["syllables"], a / SR, min(b, len(x)) / SR)],
                    dest / event["plot"],
                )
    return reports


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--script", type=Path)
    args = cli.parse_args()
    t = time.monotonic()
    if args.output.exists():
        raise FileExistsError(args.output)
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        items = prepare(args.source, args.script, tmp)
        start = time.monotonic()
        align(tmp)
        aligned = time.monotonic() - start
        args.output.mkdir(parents=True)
        results = scan(items, tmp, args.output)
        save(
            args.output / "report.json",
            {
                "alignmentSeconds": round(aligned, 3),
                "totalSeconds": round(time.monotonic() - t, 3),
                "tracks": results,
            },
        )


if __name__ == "__main__":
    main()

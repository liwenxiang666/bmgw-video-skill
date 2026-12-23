"""Offline acoustic pass. Only attenuate verified gaps and vowel tails."""

import json
import re
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.io import wavfile

import audio_check as ac

SR = ac.SR


def level(x):
    return float(10 * np.log10(np.mean(x * x) + 1e-12))


def features(x, chars):
    center, pitch, _ = ac.track(x)
    hz = pitch.selected_array["frequency"]
    db, centroid, _ = ac.spectrum(x)
    active = db > np.percentile(db, 95) - 24
    gaps = [round((b - a) * 1000) for a, b in ac.gaps(db)]
    return {
        "f0": center,
        "pitchRange": np.percentile(hz[hz > 0], [10, 90]).round(1).tolist(),
        "centroid": float(np.median(centroid[active]).round(1)),
        "cps": round(chars * SR / len(x), 2),
        "pauseMs": gaps,
        "seconds": round(len(x) / SR, 4),
    }


def soften(x, rows, script, reference):
    db, _, high = ac.spectrum(x)
    _, pitch, _ = ac.track(x)
    pt = pitch.xs()
    f0 = pitch.selected_array["frequency"]
    changes = []
    warnings = []
    envelope = np.zeros(len(x))

    def apply(kind, start, end, amount, fade, word):
        i, j = round(start * SR), round(end * SR)
        a, b = [min(round(t * SR), (j - i) // 2) for t in fade]
        if min(a, b) < 2 or envelope[i:j].any():
            return
        env = np.ones(j - i)
        env[:a] = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, a))
        env[-b:] = 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, b))
        envelope[i:j] = -amount * env
        changes.append(
            {
                "type": kind,
                "word": word,
                "start": round(start, 4),
                "end": round(end, 4),
                "db": round(amount, 2),
            }
        )

    boundaries = {
        len(re.sub("[^一-鿿]", "", script[: m.start()]))
        for m in re.finditer("[，。！？、；]", script)
    }
    ref = float(np.percentile(db, 95))
    # Scale by local speech level, never assume a particular sex or pitch.
    for i, s in enumerate(rows):
        nxt = rows[i + 1] if i + 1 < len(rows) else None
        end = s["end"]
        gap = nxt["start"] - end if nxt else len(x) / SR - end
        intra = nxt and nxt["offset"] > 0
        if gap > 0.9:
            warnings.append(f"{s['word']}后长停顿 {gap:.2f}s")
        if gap >= 0.26 and not intra:
            a, b = end + 0.045, end + gap - 0.045
            voiced = f0[(pt >= a) & (pt < b)]
            l, h = round(a / 0.005), round(b / 0.005) - 2
            peak = float(db[l:h].max())
            if peak > ref - 38:
                if (
                    len(voiced)
                    and np.mean(voiced > 0) < 0.05
                    and peak < ref - 14
                    and float(np.mean(high[l:h] > 0.72)) < 0.35
                    and np.sum(db[l:h] > ref - 36) >= 9
                ):
                    target = ref - reference.get("breathDrop", 36)
                    amount = min(18.0, peak - target)
                    if amount >= 3:
                        apply("breath", a, b, amount, (0.045, 0.045), s["word"])
                else:
                    warnings.append(f"{end:.2f}s 空隙边界或气声不确定，保留复听")
        if i < 2 or intra or (i + 1 not in boundaries and gap < 0.095):
            continue
        vowel = next((p for p in s["phones"] if p.get("f1") and p.get("f2")), None)
        if not vowel or end - vowel["start"] < 0.065:
            warnings.append(f"{s['word']}收音边界不确定，未处理")
            continue
        a, b, c = [round(t * SR) for t in [rows[i - 2]["start"], s["start"], end]]
        uplift = level(x[b:c]) - level(x[a:b])
        amount = min(3.0, (uplift + reference.get("tailDrop", 4)) * 0.55)
        if amount >= 0.8:
            start = vowel["start"] + 0.003
            apply(
                "tail",
                start,
                end + min(0.035, max(-0.003, gap - 0.012)),
                amount,
                ((end - start) * 0.46, 0.018),
                s["word"],
            )
    return x * 10 ** (envelope / 20), changes, warnings


def process(folder):
    config = json.loads((folder / "plan.json").read_text())
    with tempfile.TemporaryDirectory() as path:
        temp = Path(path)
        items = ac.prepare(folder / "input", None, temp)
        ac.align(temp)
        for stem, (file, text, _) in items.items():
            grid = next((temp / "aligned").rglob(stem + ".json"))
            x = wavfile.read(temp / (stem + ".wav"))[1].astype(float) / 32768
            rec = ac.inspect_clip(x, text, grid)
            settings = config[file.stem]
            if rec["coverage"] < 1:
                raise ValueError("音素覆盖不足，请检查讲稿")
            result, edits, warnings = soften(
                x, rec["syllables"], settings["text"], settings["reference"]
            )
            # The post pass uses the original alignment, since gain changes never move speech.
            checked = ac.inspect_clip(result, text, grid)
            rows = checked["syllables"]
            destination = folder / file.name
            wavfile.write(destination, SR, np.rint(result * 32768).astype("<i2"))
            ac.save(
                destination.with_suffix(".json"),
                {
                    "before": rec["findings"],
                    "after": checked["findings"],
                    "edits": edits,
                    "warnings": warnings,
                    "stats": features(result, len(text)),
                    "syllables": rows,
                    "coverage": checked["coverage"],
                },
            )


if __name__ == "__main__":
    process(Path(sys.argv[1]))

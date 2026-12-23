import sys

"""Evidence for a local OpenFilm render, checked again at registration."""

import hashlib
import json
import re
import subprocess
import time
from pathlib import Path

import promo
import video_works as lib
import voice_profiles as voices


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inventory(folder):
    result = {}
    for p in sorted(folder.rglob("*")):
        rel = p.relative_to(folder)
        if set(rel.parts) & {".openfilm", ".git", "node_modules"}:
            continue
        lib.check(not p.is_symlink(), "请将素材复制到工程内")
        if p.is_file() and rel.as_posix() not in ("production.json", "quality.json"):
            result[rel.as_posix()] = digest(p)
    return result


def subtitles(path, duration, rows=None, vtt=False):
    if not path.exists():
        return 0
    end = 0
    blocks = re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig").strip())
    if vtt:
        lib.check(blocks.pop(0).strip() == "WEBVTT" and blocks, "字幕轨格式无效")
        if blocks[0].startswith("STYLE\n") and "-->" not in blocks[0]:
            blocks.pop(0)
            lib.check(blocks, "缺少字幕正文")
    for block in blocks:
        if vtt:
            # Cue layout and inline emphasis do not belong to the spoken transcript.
            block = re.sub(
                r"(?m)^(.*?-->[ \t]*\d+:\d\d:\d\d\.\d{3})(?:[ \t]+(?:line|align|position|size|vertical):[^\s]+)+$",
                r"\1",
                block,
            )
        m = re.fullmatch(
            r"(?:\d+\n)?(\d+:\d\d:\d\d[,.]\d{3})\s*-->\s*(\d+:\d\d:\d\d[,.]\d{3})\n(.+)",
            block,
            re.S,
        )
        lib.check(m and m[3].strip(), "字幕格式或正文有误")

        def seconds(t):
            h, minute, s, ms = map(int, re.split("[:,.]", t))
            return h * 3600 + minute * 60 + s + ms / 1000

        start, stop = seconds(m[1]), seconds(m[2])
        lib.check(end <= start < stop <= duration + 0.05, "字幕重叠或超出成片")
        if rows is not None:
            words = re.sub(r"</?(?:c(?:\.[\w-]+)*|b|i|u)>", "", m[3]) if vtt else m[3]
            lib.check(words.strip(), "字幕正文为空")
            rows.append((start, stop, words))
        end = stop
    return len(blocks)


def validate(work, folder, quality, review=None, *, base=None):
    rules = dict(work.get("requirements", {}))
    if base or work.get("job", {}).get("voice"):
        spec = voices.for_work(work, base)
        if spec:
            rules["narration"] = not spec.get("skip", False)
    primary = quality["outputs"][0]
    if "aspect" in rules:
        a, b = map(int, rules["aspect"].split(":"))
        lib.check(
            abs(primary["width"] - primary["height"] * a / b) <= 2,
            "主片画面比例不符合 " + rules["aspect"],
        )
    for o in quality["outputs"]:
        lib.check(
            rules.get("minSeconds", 0) - 0.05
            <= o["duration"]
            <= rules.get("maxSeconds", float("inf")) + 0.05,
            "成片时长不符合要求",
        )
        if rules.get("narration"):
            lib.check(o["audio"], "要求配音，成片缺少音轨")
    if review is not None and "narration" in rules:
        lib.check(review.get("narration") is rules["narration"], "配音与需求不一致")
    if "captions" in rules:
        tracks = json.loads(lib.kernel("read", folder))["tracks"]
        sources = [
            t["captions"]["src"]
            for t in tracks
            if t.get("captions") and not t.get("hidden")
        ]
        if not rules["captions"]:
            lib.check(not sources and not quality["cues"], "要求无字幕")
            return
        lib.check(
            quality["cues"] and "captions.vtt" in sources,
            "请提供 captions.srt 并使用可见的 captions.vtt 字幕轨",
        )
        a, b = [], []
        subtitles(folder / "captions.srt", primary["duration"], a)
        subtitles(folder / "captions.vtt", primary["duration"], b, True)
        lib.check(a == b, "字幕轨与 SRT 不一致")


def narration_source(work, base, folder, *, approved=False):
    """Validate against the same single-take contract in produce and publish."""
    tracks = json.loads(lib.kernel("read", folder))["tracks"]
    spec = voices.for_work(work, base) or {}
    required = work.get("requirements", {}).get("narration")
    if spec:
        required = not spec.get("skip")
    master = {}
    voices.active(folder, tracks, spec, required is not False, master=master)
    if not master:
        lib.check(required is not True, "需要合成旁白，请确认角色并附上整稿凭据")
        return {}
    lib.check(not approved, "整稿配音请直接渲染，不能另用预混成片")
    path = folder / "narration.srt"
    cues = []
    lib.check(
        subtitles(
            path if path.exists() else folder / "captions.srt",
            master["at"] + master["duration"] + 0.3,
            cues,
        ),
        "整稿旁白缺少逐句时间轴",
    )
    script = lib.load((folder / master["file"]).with_suffix(".voice.json"))["script"][
        0
    ]["text"]
    text = "".join(line for _, _, line in cues)

    def plain(s):
        return re.sub(r"[^一-鿿a-zA-Z0-9]", "", s)

    if plain(text) != plain(script):
        spoken = subprocess.check_output(
            [
                sys.executable,
                "-B",
                "-c",
                "from film_speech import spoken_text; import sys; print(spoken_text(sys.stdin.read()))",
            ],
            input=text,
            text=True,
            cwd=Path(__file__).resolve().parent,
            timeout=60,
        )
        lib.check(
            plain(spoken) == plain(script), "旁白时间轴与整篇配音讲稿不符，请核对全文"
        )
    return master


def match_recording(folder, master, outputs):
    if not master:
        return {}
    path = folder / "narration.srt"
    cues = []
    subtitles(
        path if path.exists() else folder / "captions.srt", outputs[0]["duration"], cues
    )
    result = {}
    for output in outputs:
        result[output["file"]] = json.loads(
            subprocess.check_output(
                [
                    sys.executable,
                    lib.ENGINE.parent / "check_master.py",
                    folder / output["file"],
                    folder / master["file"],
                    str(master["at"]),
                ],
                input=json.dumps(cues).encode(),
                timeout=1200,
            )
        )
    return result

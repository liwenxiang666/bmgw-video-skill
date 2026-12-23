"""Build local OpenFilm components, without inventing scenes or operation results."""

import html
import json
import re
import shutil
from pathlib import Path
from video_works import check

BASE = Path(__file__).parent / "tools/video/teaching"
OVERLAY = "overlay80"
SIZES = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080)}


def caption_geometry(w, h):
    # V4 portrait and the shorter desktop/square stage, in stage pixels.
    check((w, h) in SIZES.values(), "教学画幅无效")
    if h == 1920:
        return dict(font=54, stroke=6, top=1480, bottom=1600, walker=1750, rail=1836)
    return dict(font=40, stroke=4, top=820, bottom=912, walker=948, rail=1016)


def caption_style(g):
    return (
        'STYLE\n::cue { font-family: "Noto Sans CJK SC", sans-serif; color: white; '
        f"font-size: {g['font']}px; font-weight: 700; background-color: transparent; "
        f"-webkit-text-stroke: {g['stroke']}px rgba(17,16,24,0.91); "
        "paint-order: stroke fill; text-shadow: 0 2px 5px rgba(13,11,22,0.68); }\n"
        "::cue(.key) { color: #ff8fba; }"
    )


def write_captions(folder):
    """Style the editable track. Keep existing emphasis, never change the SRT."""
    from video_delivery import subtitles

    data = json.loads((folder / "teaching/lesson.json").read_text())
    check(data.get("captionLayout") == OVERLAY, "请先升级教学组件，再生成悬浮字幕")
    srt = folder / "captions.srt"
    vtt = folder / "captions.vtt"
    check(not vtt.is_symlink(), "字幕轨不能为符号链接")
    rows = []
    last = data["steps"][-1]["end"]
    check(subtitles(srt, last, rows), "请先按实际旁白准备 captions.srt")
    words = [r[2] for r in rows]
    if vtt.exists():
        previous = []
        subtitles(vtt, last, previous, True)
        check(
            [r[2] for r in previous] == words,
            "字幕正文已变化，请先核对 VTT 与 SRT 和关键词",
        )
        words = [
            b.split("-->", 1)[1].split("\n", 1)[1]
            for b in re.split(r"\n\s*\n", vtt.read_text().strip())
            if "-->" in b
        ]
    check(
        len(words) == len(rows) and all("\n" not in w for w in words),
        "底部字幕请拆分成单行短句",
    )
    g = caption_geometry(data["w"], data["h"])
    blocks = ["WEBVTT", caption_style(g)]
    times = re.findall(
        r"(\d+:\d\d:\d\d[,.]\d{3})\s*-->\s*(\d+:\d\d:\d\d[,.]\d{3})", srt.read_text()
    )
    check(len(times) == len(rows), "字幕时间码有误")
    for (a, b), word in zip(times, words):
        blocks.append(
            f"{a} --> {b}".replace(",", ".") + " line:80% align:center\n" + word
        )
    vtt.write_text("\n\n".join(blocks) + "\n")


def plan(work):
    if work["kind"] != "教学演示":
        return None
    brief = work.get("brief", "")
    # A reference screenshot or PDF is not the screen being demonstrated.
    orientations = {
        a["width"] > a["height"]
        for a in work.get("assets", [])
        if (a.get("duration") or 0) > 0
        and a.get("width")
        and a.get("height")
        and a["width"] != a["height"]
    }
    if re.search(r"竖屏|竖版", brief):
        wide = False
    elif re.search(r"横屏|横版", brief):
        wide = True
    elif len(orientations) == 1:
        wide = next(iter(orientations))
    else:
        wide = re.search(r"电脑|桌面|PC端|网页版", brief, re.I)
    aspect = work.get("requirements", {}).get("aspect") or ("16:9" if wide else "9:16")
    return dict(
        version=2,
        project=work["project"],
        aspect=aspect,
        captionLayout=OVERLAY,
        captionLine="80%",
        captionGeometry=caption_geometry(*SIZES[aspect]),
        guide=str(BASE / "README.md"),
        coverTime=4.8,
        motion=dict(
            title="immediate", conditional=["searches", "branches", "examples"]
        ),
        required=bool(work.get("tutorialVersion")),
    )


def check_sequences(data, clips=None):
    """Clip ids come from the visible Film tracks. State times are local to each shot."""

    def shot(name):
        check(isinstance(name, str) and name.strip(), "请指定镜头 ID")
        if clips is not None:
            check(name in clips and len(clips[name]) == 1, "缺少唯一可见镜头 " + name)
            return clips[name][0]

    for search in data.get("searches", []):
        span = shot(search["clip"])
        query = search["query"]
        states = search["states"]
        check(
            isinstance(query, str)
            and query.strip()
            and len(states) >= 3
            and states[0] == [0, "", "empty"],
            "搜索须从空框开始",
        )
        check(states[-2][1] == query, "须先输入完整关键词，再展示最终结果")
        check(states[-1][1:] == [query, "result"], "搜索结果必须匹配完整关键词")
        previous = -1
        prefix = ""
        for i, (t, value, kind) in enumerate(states):
            check(
                t - previous >= 0.06
                and query.startswith(value)
                and value.startswith(prefix)
                and len(value) - len(prefix) <= 1,
                "搜索输入倒退、重复或联想过早",
            )
            if 0 < i < len(states) - 1:
                check(
                    value
                    and kind in ("typing", "suggest")
                    and (value != prefix or states[i - 1][2] != kind),
                    "搜索输入或联想状态异常",
                )
            previous, prefix = t, value
        if span:
            check(span[1] - span[0] >= previous + 0.4, "搜索结果停留过短")
        for key in ("field", "list"):
            x, y, w, h = search[key]
            check(
                w >= 12
                and h >= 12
                and 0 <= x < x + w <= data["w"]
                and 0 <= y < y + h <= data["h"],
                "搜索复核区域超出画面",
            )
    for branch in data.get("branches", []):

        def filled(key):
            value = branch.get(key)
            return isinstance(value, str) and bool(value.strip())

        check(
            all(filled(k) for k in ("condition", "entry", "action"))
            and filled("result") != filled("gap")
            and all(filled(k) for k in ("result", "gap") if k in branch),
            "分支须交代条件、入口、操作及结果或缺口",
        )
        path = [shot(branch[k]) for k in ("entry", "action", "result") if branch.get(k)]
        if clips is not None:
            check(
                all(a[0] <= b[0] for a, b in zip(path, path[1:])),
                "分支入口与操作结果顺序不符",
            )
    for row in data.get("examples", []):
        span = shot(row["clip"])
        check(row["unit"] > 0 and row["steps"], "请补充计算示例")
        last = -1
        for t, n, total in row["steps"]:
            check(
                t >= 0
                and t > last
                and type(n) is int
                and n >= 0
                and n * row["unit"] == total,
                "示例时序或计算错误",
            )
            last = t
        if span:
            check(last + 0.4 <= span[1] - span[0], "计算示例停留过短")
        if row.get("payment"):
            pay = shot(row["payment"])
            if pay:
                check(span[1] <= pay[0] + 0.001, "计算示例与实际付款须分镜")


def validate(data):
    check_sequences(data)
    w, h = data["w"], data["h"]
    steps = data["steps"]
    check(
        steps and 3.4 < data["coverTime"] < steps[0]["start"],
        "请在片名完整展示时取封面",
    )
    last = steps[0]["start"]
    length = steps[-1]["end"] - last
    for step in steps:
        check(last == step["start"] and step["end"] > last, "章节应连续")
        check(
            0 < len(step["label"])
            and (step["end"] - last) * w >= (len(step["label"]) * 38 + 10) * length,
            "章节短名过长",
        )
        last = step["end"]
    first = steps[0]["start"]
    prev = first
    for a, b in data["cards"]:
        check(a >= prev, "白卡重叠或顺序不正确")
        prev = b
        check(
            all(t + 0.21 <= a or t - 0.56 >= b for t, _, _ in data["taps"])
            and all(v <= a or u >= b for u, v, *_ in data["lines"]),
            "白卡和操作指引重叠",
        )
        check(first <= a < b <= last, "白卡超出正片")
    overlay = data.get("captionLayout") == OVERLAY
    if overlay:
        g = caption_geometry(w, h)

    def action_y(y):
        if not overlay:
            return 0 <= y < h * 0.81
        return 0 <= y < g["walker"] and (
            data.get("captions") is False or y < g["top"] or y >= g["bottom"]
        )

    for t, x, y in data["taps"]:
        check(
            first <= t <= last and 0 <= x < w and action_y(y),
            f"{t} 秒点击位置与字幕或章节冲突，请重新构图并更新坐标",
        )
    for a, b, x, y, x2 in data["lines"]:
        check(
            first <= a < b <= last and b - a >= 0.5 and 0 <= x < x2 < w and action_y(y),
            "划线须在停稳后留足时间",
        )
    check(data["person"] in ("neutral", "therapist", "custom"), "无效人物")


def title_assets(data):
    device = data.get("device", "desktop" if data.get("desktop") else "both")
    names = {
        "phone": ["hero-phone"],
        "instrument": ["instrument"],
        "desktop": ["instrument"],
        "both": ["instrument", "hero-phone"],
    }
    check(
        device in names and (not data.get("desktop") or device == "desktop"),
        "片名 device 应为 phone、instrument、desktop 或 both，不能与 desktop 冲突",
    )
    return names[device]


def build(folder, spec):
    dst = folder / "teaching"
    check(not dst.exists(), "请先归档上一版 teaching，避免覆盖修改")
    w, h = SIZES[spec["aspect"]]
    check(
        spec["project"] == "宝妈来客"
        and not spec.get("logo")
        and spec.get("person", "therapist") == "therapist"
        and w != h,
        "请使用宝妈来客横版或竖版",
    )
    known = True
    data = dict(
        cards=[],
        taps=[],
        lines=[],
        coverTime=4.8,
        person="therapist" if known else "neutral",
    )
    data.update(spec, w=w, h=h, captionLayout=OVERLAY)
    validate(data)
    title = (BASE / "parts/title.html").read_text()
    for field in ["subject", "action"]:
        check(0 < len(data[field]) <= 24, "请填写简短的两行片名")
        title = title.replace("{{" + field + "}}", html.escape(data[field]))
    assets = title_assets(data)
    title = title.replace("['instrument','hero-phone']", json.dumps(assets))
    if data.get("device") == "phone":
        title = title.replace("url(assets/instrument.png)", "none").replace(
            "</style>",
            """#machine{display:none}#phone{left:315px;top:750px;width:450px;height:920px}
@media(orientation:landscape){#hero{left:1070px;top:0;zoom:1}#phone{left:180px;top:100px;width:430px;height:880px}}
</style>""",
        )
    elif assets == ["instrument"]:
        title = title.replace("url(assets/hero-phone.png)", "none").replace(
            "</style>",
            """#phone{display:none}#glass{background:none}
#machine{left:-162px;top:835px;width:1220px;height:772px}
#machine div{background-size:cover;border-radius:32px;clip-path:none;border:12px solid #22232a}
@media(orientation:landscape){#hero{zoom:1;left:0;top:0;transform-origin:center}
#machine{left:935px;top:205px;width:1110px;height:702px}
#copy{font-size:101px;top:392px}#cut{top:335px}}
</style>""",
        )
    shutil.copytree(BASE / "parts", dst)
    (dst / "title.html").write_text(title)
    (dst / "assets").mkdir()
    for mode in ["intro", "end"]:
        if known and w != h and not data.get("logo"):
            shutil.copytree(
                BASE / "brand" / ("wide" if w > h else "vertical") / mode, dst / mode
            )
        else:
            (dst / mode).mkdir()
            (dst / mode / "brand.html").write_text(
                (BASE / "fallback.html")
                .read_text()
                .replace("TAIL", str(mode == "end").lower())
            )
    (dst / "lesson.json").write_text(json.dumps(data, ensure_ascii=False, indent=2))
    (dst / "config.js").write_text(
        "window.lesson=" + json.dumps(data) + ";window.handoff=window.lesson.handoff;"
    )
    if (
        data.get("captions") is not False
        and (folder / "captions.srt").is_file()
        and not (folder / "captions.vtt").exists()
    ):
        write_captions(folder)


def check_tracks(work, folder, data):
    from video_works import kernel
    from video_delivery import subtitles
    import voice_profiles

    doc = json.loads(kernel("read", folder))
    check(doc["stage"] == dict(w=data["w"], h=data["h"]), "教学画幅与实际画布不一致")
    tracks = [t for t in doc["tracks"] if not t.get("hidden")]
    visible = {}
    clips = {}
    for track in tracks:
        cursor = 0
        for clip in track["clips"]:
            start = clip.get("at", cursor)
            lo, hi = (clip.get("time", []) + [None, None])[:2]
            speed = clip.get("speed", 1)
            cursor = (
                None
                if start is None or hi is None
                else start + (hi - (lo or 0)) / speed
            )
            src = clip["src"]
            if (
                not clip.get("disabled")
                and start is not None
                and cursor is not None
                and not src.lower().endswith((".wav", ".mp3", ".aac", ".m4a", ".flac"))
            ):
                clips.setdefault(clip.get("id"), []).append((start, cursor))
            if clip.get("disabled") or not src.startswith("teaching/"):
                continue
            check(
                (folder / src).is_file() and not (folder / src).is_symlink(),
                "教学组件缺失 " + src,
            )
            check(
                start is not None
                and cursor is not None
                and speed == 1
                and not lo
                and not clip.get("reverse"),
                "请为教学组件指定实际起点和完整的 #t=0,时长",
            )
            visible.setdefault(src, []).append((start, cursor))

    for cid in clips:
        if not (
            data.get("input")
            and re.fullmatch(
                "(?:search|findProgramSearch)(?:[-_0-9].*)?", cid or "", re.I
            )
        ):
            continue
        check(
            any(row["clip"] == cid for row in data.get("searches", [])),
            "搜索自动输入镜头缺少 searches 状态序列",
        )
    check_sequences(data, clips)

    def component(*names):
        times = [r for name in names for r in visible.get("teaching/" + name, [])]
        check(len(times) == 1, "需且只需一个可见组件 " + names[0])
        return times[0]

    first, last = data["steps"][0]["start"], data["steps"][-1]["end"]

    def near(a, b):
        return abs(a - b) < 0.035

    i, j = component("intro/brand.html", "intro/film.html")
    a, b = component("title.html")
    c, d = component("timeline.html")
    e, f = component("end/brand.html", "end/film.html")
    check(
        near(i, 0)
        and near(j, 3.4)
        and near(a, j)
        and near(b, first)
        and near(b - a, 2.267)
        and near(c, 0)
        and near(d, last)
        and near(e, last)
        and near(f - e, 3.2),
        "片头、片名、章节或片尾时序与教学规范不符",
    )
    check(1.06 <= data["coverTime"] - a <= 1.8, "请在产品和片名完整定格后取封面")
    cards = sorted(
        r
        for name in ["mobile", "machine"]
        for r in visible.get("teaching/" + name + ".html", [])
    )
    check(
        len(cards) == len(data["cards"])
        and all(
            near(a, s) and near(b, t) and near(b - a, 2.4)
            for (a, b), (s, t) in zip(cards, data["cards"])
        ),
        "白卡和进度条隐藏区间不一致",
    )
    if data.get("input"):
        component("entry.html")
    for name in title_assets(data):
        check(
            (folder / "teaching/assets" / (name + ".png")).is_file(),
            "片名缺少真实产品画面 " + name,
        )
    if data.get("logo"):
        check((folder / "teaching/assets/logo.png").is_file(), "项目标志缺失")
    rules = work.get("requirements", {})
    wanted = voice_profiles.for_work(work, work.get("job", {}).get("base"))
    narrated = not wanted.get("skip", False) if wanted else rules.get("narration", True)
    if narrated:
        voice_profiles.active(
            folder,
            [
                dict(t, clips=[c for c in t["clips"] if not c.get("disabled")])
                for t in tracks
            ],
            wanted,
            True,
        )
    captions = [t["captions"]["src"] for t in tracks if t.get("captions")]
    need = rules.get("captions", True)
    check(
        captions == (["captions.vtt"] if need else []),
        "教学字幕应为唯一可见的 captions.vtt 轨",
    )
    for name, required in [
        ("captions.srt", need),
        ("captions.vtt", need),
        ("narration.srt", narrated),
    ]:
        if not required:
            continue
        rows = []
        check(
            subtitles(folder / name, last, rows, name.endswith("vtt")), "缺少 " + name
        )
        check(rows[0][0] >= first - 0.04, "品牌及片名期间请停旁白和字幕")
        if name == "captions.srt":
            expected = rows
        if name == "captions.vtt":
            check(rows == expected, "字幕文本或时间不一致")
            if data.get("captionLayout") == OVERLAY:
                g = caption_geometry(data["w"], data["h"])
                text = (folder / name).read_text(encoding="utf-8-sig")
                cues = [line for line in text.splitlines() if "-->" in line]
                check(
                    len(cues) == len(rows)
                    and all(
                        re.fullmatch(
                            r"\d+:\d\d:\d\d\.\d{3}\s*-->\s*\d+:\d\d:\d\d\.\d{3} line:80% align:center",
                            c,
                        )
                        for c in cues
                    ),
                    "悬浮字幕须全程固定在 80% 高度，请用 tutorial.py 工程目录 --captions",
                )
                check(
                    re.split(r"\n\s*\n", text.strip())[1] == caption_style(g),
                    "请用 tutorial.py 工程目录 --captions 恢复透明描边字幕",
                )
                check_focus(data, rows, g)
        for start, end, words in rows:
            check(
                all(end <= a or start >= b for a, b in cards), "白卡期间请停旁白和字幕"
            )
            if name != "narration.srt":
                check(
                    "\n" not in words
                    and len(re.sub("<[^>]+>", "", words))
                    <= (18 if data["w"] == 1080 else 38),
                    "底部字幕请拆分成单行短句",
                )


def check_focus(data, rows, g):
    """Protect whole fields and results, including those without a pointer."""
    w = data["w"]
    for a, b, x, y, width, height in data.get("focusAreas", []):
        check(
            0 <= a < b <= data["steps"][-1]["end"]
            and 0 <= x < x + width <= w
            and 0 <= y < y + height <= g["rail"],
            f"{a} 秒关键区域越界或进入章节条",
        )
        if y >= g["bottom"] or y + height <= g["top"]:
            continue
        for start, end, words in rows:
            if a < end and b > start:
                half = len(words) * g["font"] / 2 + g["stroke"] + 8
                check(
                    x >= w / 2 + half or x + width <= w / 2 - half,
                    f"{max(a, start):.2f} 秒字幕可能遮挡关键区域，请调整镜头并重测",
                )


def preflight(work, folder, review=None):
    path = folder / "teaching/lesson.json"
    check(path.is_file(), "请按 teaching/README.md 生成教学组件")
    data = json.loads(path.read_text())
    if (work.get("tutorialVersion") or 0) >= 2 or (
        work.get("tutorialVersion") and not work.get("versions")
    ):
        check(
            data.get("captionLayout") == OVERLAY,
            "请使用新版教学组件生成固定高度悬浮字幕",
        )
    if data.get("captionLayout") == OVERLAY:
        # Catch a legacy timeline copied into a new edit, including its wide media rule.
        timeline = (path.parent / "timeline.html").read_text()
        for rule in re.findall(r"\b(?:main|nav)\s*\{([^{}]*)\}", timeline, re.I):
            for bg in re.findall(
                r"\bbackground(?:-color|-image)?\s*:\s*([^;}]+)", rule, re.I
            ):
                check(
                    bg.strip().lower() in ("transparent", "none"),
                    "请去掉章节层的字幕底带和渐变，操作画面需延伸至章节条",
                )
    title = (path.parent / "title.html").read_text()
    delay = re.search(r"enter\s*=\s*E\(t,\s*([0-9.]+)\s*,", title)
    check(
        not delay or float(delay[1]) <= 0.1,
        "旧片名存在延迟入场，请用新版片名组件重建，保留项目布局",
    )
    validate(dict(data, captions=work.get("requirements", {}).get("captions", True)))
    check(data["project"] == work["project"], "请使用本项目品牌")
    check(
        (folder / "teaching/config.js").read_text()
        == "window.lesson="
        + json.dumps(data)
        + ";window.handoff=window.lesson.handoff;",
        "教学配置不一致，请重新生成",
    )
    check(not list(folder.glob("variant-*.mp4")), "教学只交付一个 MP4")
    check_tracks(work, folder, data)
    if data["person"] == "custom":
        check((folder / "teaching/assets/walk.png").is_file(), "缺少项目人物")
    if review is not None:
        review.setdefault("cover", dict(time=data["coverTime"]))
        check(
            review["cover"] == dict(time=data["coverTime"]), "请使用教程名称完整展示帧"
        )
        if data.get("input") or data.get("simulations"):
            check(
                review.get("simulations") and (folder / "comparison.jpg").is_file(),
                "请提交模拟时间和 comparison.jpg 对照",
            )


def dark_intervals(movie, first, last):
    """Ignore the persistent rail and subtitles when checking for missing picture."""
    import subprocess

    scan = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-nostats",
            "-threads",
            "3",
            "-i",
            movie,
            "-an",
            "-vf",
            "crop=iw:ih*0.65:0:0,scale=128:72,blackdetect=d=0.01:pix_th=0.05:pic_th=0.985",
            "-f",
            "null",
            "-",
        ],
        stderr=subprocess.PIPE,
        text=True,
        timeout=7200,
        check=True,
    )
    return [
        (float(a), float(b))
        for a, b in re.findall(
            r"black_start:([0-9.]+) black_end:([0-9.]+)", scan.stderr
        )
        if float(a) < last - 0.001 and float(b) > first + 0.001
    ]


def title_motion(movie):
    """Only evaluate the first 0.4 s of motion, never the deliberate cover hold."""
    import subprocess

    size = 160 * 90
    buf = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-threads",
            "2",
            "-ss",
            "3.4",
            "-i",
            movie,
            "-frames:v",
            "14",
            "-vf",
            "scale=160:90",
            "-pix_fmt",
            "gray",
            "-f",
            "rawvideo",
            "-",
        ],
        timeout=60,
    )
    check(len(buf) == 14 * size, "片名运动检查帧不足")
    return [
        round(
            sum(abs(x - y) for x, y in zip(buf[i - size : i], buf[i : i + size]))
            / size,
            3,
        )
        for i in range(size, len(buf), size)
    ]


def inspect_searches(folder, data):
    """Verify the actual appearance of query and list before/after the input."""
    import subprocess
    from video_works import kernel

    if not data.get("searches"):
        return []
    doc = json.loads(kernel("read", folder))
    shots = {
        c["id"]: c
        for t in doc["tracks"]
        if not t.get("hidden")
        for c in t["clips"]
        if c.get("id") and not c.get("disabled")
    }
    results = []
    for row in data["searches"]:
        clip = shots[row["clip"]]
        start = clip.get("at")
        check(start is not None, "搜索镜头须设置绝对起始时间 at")
        states = row["states"]
        probes = [min(0.15, states[1][0] / 2)]
        probes.extend((a[0] + b[0]) / 2 for a, b in zip(states[1:], states[2:]))
        probes.append(states[-1][0] + 0.25)
        indices = [round(t * 30) for t in probes]
        select = "+".join("eq(n\\," + str(i) + ")" for i in indices)
        # One decode per search. Ignore captions and cursor position outside the specified areas.
        w, h = data["w"] // 3, data["h"] // 3
        frames = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-threads",
                "2",
                "-ss",
                str(start),
                "-i",
                folder / "movie.mp4",
                "-an",
                "-frames:v",
                str(len(indices)),
                "-vf",
                f"select={select},scale={w}:{h}",
                "-fps_mode",
                "passthrough",
                "-pix_fmt",
                "gray",
                "-f",
                "rawvideo",
                "-",
            ],
            timeout=120,
        )
        check(len(frames) == w * h * len(indices), "无法读取完整搜索镜头")

        def region(index, key):
            x, y, bw, bh = (round(v / 3) for v in row[key])
            return b"".join(
                frames[j : j + bw]
                for j in (index * w * h + r * w + x for r in range(y, y + bh))
            )

        def diff(i, j, key):
            a, b = region(i, key), region(j, key)
            return round(sum(abs(x - y) for x, y in zip(a, b)) / len(a), 3)

        last = len(indices) - 1
        field = diff(0, last, "field")
        listing = diff(0, last, "list")
        check(
            min(field, listing) > 0.55,
            "搜索框或列表首尾近似相同，请检查是否提前展示最终结果",
        )
        for i, (_, value, kind) in enumerate(states[1:-1], 1):
            if kind == "suggest":
                check(
                    diff(0, i, "list") > 0.55, "搜索联想与空态近似，请复核联想出现时序"
                )
            if value != row["query"]:
                check(diff(last, i, "list") > 0.55, "未输完就出现最终结果，请检查列表")
            if value != states[i - 1][1]:
                check(diff(i - 1, i, "field") > 0.15, "搜索框未随输入变化")
            if value == row["query"]:
                check(diff(0, i, "field") > 0.55, "完整关键词尚未显示")
        results.append(
            dict(
                clip=row["clip"],
                times=[round(start + t, 3) for t in probes],
                fieldChange=field,
                listChange=listing,
            )
        )
    return results


def inspect_render(folder, has_audio=True):
    """Sample decoded MP4, independently of markup. Findings are review hints."""
    import subprocess

    data = json.loads((folder / "teaching/lesson.json").read_text())
    movie = folder / "movie.mp4"
    warnings = []

    def pixels(t):
        image = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-threads",
                "2",
                "-ss",
                str(t),
                "-i",
                movie,
                "-frames:v",
                "1",
                "-vf",
                "scale=192:108",
                "-pix_fmt",
                "gray",
                "-f",
                "rawvideo",
                "-",
            ],
            timeout=60,
        )
        check(len(image) == 192 * 108, "无法读取教学成片检查帧")
        return image

    motion = []
    searches = []
    if movie.is_file():
        motion = title_motion(movie)
        searches = inspect_searches(folder, data)
        check(
            sum(d > 0.55 for d in motion[:9]) >= 4
            and all(max(motion[i : i + 4]) > 0.55 for i in range(10)),
            "片名开场连续停滞，请修正入场时序后重新渲染",
        )
        for start, stop in dark_intervals(
            movie, data["steps"][0]["start"], data["steps"][-1]["end"]
        ):
            warnings.append(f"{start:.3f}–{stop:.3f} 秒操作区近黑，请逐帧核对切点")
    overlay = data.get("captionLayout") == OVERLAY
    if overlay:
        g = caption_geometry(data["w"], data["h"])
        review_y = g["top"] - 2 * g["font"]
    else:
        review_y = data["h"] * (0.67 if data["w"] > data["h"] else 0.73)
    for label, points in [("点击", data["taps"]), ("划线", data["lines"])]:
        for point in points:
            if point[2 if label == "点击" else 3] >= review_y:
                zone = "悬浮字幕附近" if overlay else "字幕渐变区"
                warnings.append(
                    f"{point[0]:.2f} 秒{label}进入{zone}，请复核目标文字是否清晰"
                )
    cover = pixels(data["coverTime"])
    ink = sum(cover[y * 192 + x] < 125 for y in range(9, 54) for x in range(9, 92))
    if ink < 36:
        warnings.append("标题区域深色内容过少，请复核片名及封面")
    cards = []
    for start, end in data["cards"]:
        footer = pixels((start + end) / 2)[-192 * 4 :]
        white = sum(p > 210 for p in footer) / len(footer)
        wave = (
            subprocess.check_output(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-nostdin",
                    "-ss",
                    str(start + 0.04),
                    "-i",
                    movie,
                    "-t",
                    str(end - start - 0.08),
                    "-map",
                    "0:a:0?",
                    "-vn",
                    "-ac",
                    "1",
                    "-ar",
                    "16000",
                    "-f",
                    "s16le",
                    "-",
                ],
                timeout=60,
            )
            if has_audio
            else b""
        )
        peak = max(map(abs, memoryview(wave).cast("h")), default=0)
        cards.append(
            dict(start=start, end=end, whiteFraction=round(white, 4), peakPCM=peak)
        )
        if white < 0.85 or peak > 327:
            warnings.append(f"{start:.2f} 秒白卡底部或声音异常，请复核进度条和旁白")
    return dict(
        titleMotion=motion,
        searchSamples=searches,
        coverTime=data["coverTime"],
        titleDarkPixels=ink,
        cards=cards,
        warnings=warnings,
    )


def cut_time(seconds):
    """Place a picture edit safely between 30 fps samples, even after ms rounding."""
    frame = round(seconds * 30)
    return max(0, round((frame - 0.25) / 30, 6))


def command(args):
    import commands

    help_text = "tutorial.py 工程目录 (spec.json | --captions)"
    if args in (["--help"], ["-h"]):
        print(help_text)
        return
    if args == ["--version"]:
        print(commands.VERSION)
        return
    if len(args) != 2:
        raise commands.Usage(help_text)
    if args[1] == "--captions":
        write_captions(Path(args[0]))
    else:
        build(Path(args[0]), json.loads(Path(args[1]).read_text(encoding="utf8")))


if __name__ == "__main__":
    import sys, commands

    sys.exit(commands.execute(command, sys.argv[1:]))

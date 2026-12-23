"""Local, versioned production. Paths in work metadata are always relative."""

import json, re, shutil, sys, subprocess, time
from pathlib import Path
import commands, work_files
from tempfile import TemporaryDirectory
import video_delivery as vd, tutorial, promo
from video_works import check, load, kernel, probe, ENGINE
from video_delivery import digest


def save(p, obj):
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf8")
    tmp.replace(p)


def route(text):
    text = re.sub(r"\s+", "", text)
    # A request to leave out subtitles/voice or keep a shot isn't a ban on making a film.
    if re.search(
        r"只(?:需要|需|想|做|要)?(?:分析|评审|评估|审片|出方案|讨论|看一下|给建议)"
        r"|只(?:给我|提供|想要|需要).{0,30}(?:修改建议|修改意见|评审意见|优化建议|剪辑方案)"
        r"|(?:不用|不要|不需要|先不|暂不|(?<!分)别)(?:实际|直接)?(?:剪[辑片]?|制作|生成|导出|动手|改动|修改|执行|渲染)(?:视频|成片|工程|文件|MP4|了|[，。！？,!.]|$)"
        r"|^(?:请|帮我)?(?:评估|分析|评审|审片)(?!.*(?:然后|之后|再|并)(?:做|剪|生成|制作))",
        text,
        re.I,
    ):
        return "分析"
    if re.search(
        r"改稿|上一版|上一条|继续(?:做|制作|剪|上次|编辑)|续做|重新配音|保留旧版"
        r"|(?:修改|调整|修订|重剪|改一下|优化)(?:一下)?(?:已交付|之前|现有|《|这条|这个|第[一二三四五六七八九十0-9]+步)"
        r"|(?:已交付|现有|之前的|这条|《[^》]+》).{0,14}(?:改成|修改|调整|重剪|改一下|换掉|替换|删掉)",
        text,
    ):
        return "续改"
    a = re.search("教学|教程|操作演示|操作指南|使用演示", text)
    b = re.search("宣传|广告片|推广|功能介绍", text)
    return "请明确用途" if bool(a) == bool(b) else "教学演示" if a else "产品宣传"


def create(req):
    check(
        isinstance(req, dict)
        and all(
            isinstance(req.get(k), str) and req[k].strip() for k in ("title", "brief")
        ),
        "请提供作品名称 title 和需求 brief",
    )
    check(
        isinstance(req.get("assets"), list)
        and all(isinstance(p, str) and p.strip() for p in req["assets"]),
        "assets 须为素材路径数组",
    )
    check(isinstance(req.get("requirements", {}), dict), "requirements 须为对象")
    check(route(req["brief"]) != "分析", "仅分析请求不创建工程")
    title = req["title"]
    check(
        0 < len(title) <= 60
        and not re.search(r'[<>:"/\\|?*\x00-\x1f]', title)
        and title.strip(" .") == title
        and not re.match(r"(?i)^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", title),
        "请使用合法片名",
    )
    kind = req.get("kind", route(req["brief"]))
    check(kind in ("教学演示", "产品宣传"), kind)
    teach = kind == "教学演示"
    r = dict(narration=teach, captions=teach)
    r.update(req.get("requirements", {}))
    import voice_profiles

    if voice_profiles.skip(req["brief"], r["narration"]):
        r["narration"] = False
    if r["narration"]:
        r["voice"] = {"id": "z2", "version": 1}
    paths = [Path(x).resolve(strict=True) for x in req["assets"]]
    check(paths and all(p.is_file() for p in paths), "请补充素材")
    check(
        len(set(p.name.casefold() for p in paths)) == len(paths), "素材重名，请先区分"
    )
    check(
        all(
            p.suffix.lower()
            in ".mp4 .mov .m4v .webm .jpg .jpeg .png .webp .wav .m4a .mp3 .pdf .txt .srt .md".split()
            for p in paths
        ),
        "仅接受媒体和资料",
    )
    manifest = {p.name: digest(p) for p in paths}
    root = Path("视频作品").resolve() / title
    path = root / "作品信息.json"
    if path.exists():
        w = load(path)
        check(
            (w["inputs"], w["brief"], w["kind"], w["requirements"])
            == (manifest, req["brief"], kind, r),
            "同名作品已有不同需求，请改稿或换名",
        )
        if w["stage"] == "已交付":
            work_files.delivered(root, w)
        return root
    root.mkdir(parents=True)
    try:
        src = root / "素材"
        src.mkdir()
        for p in paths:
            shutil.copyfile(p, src / p.name)
        work = dict(
            kind=kind,
            title=title,
            project="宝妈来客",
            brief=req["brief"],
            requirements=r,
            inputs=manifest,
            versions=[],
            stage="剪辑制作",
            tutorialVersion=2 if teach else None,
            promoVersion=None if teach else 3,
        )
        folder = root / ("V1" if teach else "短样") / "可编辑工程"
        folder.mkdir(parents=True)
        media = [
            src / p.name
            for p in paths
            if p.suffix.lower() not in [".txt", ".md", ".srt", ".pdf"]
        ]
        (folder / "assets").mkdir()
        if media:
            kernel(
                "add",
                folder,
                *[shutil.copyfile(p, folder / "assets" / p.name) for p in media],
            )
        save(path, work)
    except Exception:
        shutil.rmtree(root, ignore_errors=True)
        raise
    return root


def look(op, target, *times):
    report = json.loads(kernel(op, target, *map(str, times)))
    check(report["ok"] and report["files"], "Film Look 未生成画面")
    return report["lines"]


def run(root, op, args):
    state = root / "作品信息.json"
    w = load(state)
    check(
        root.name == w["title"]
        and all(x["id"] == f"V{i}" for i, x in enumerate(w["versions"], 1)),
        "作品名称或版本目录异常",
    )
    if op == "portable":
        check(w["stage"] == "已交付", "请先完成交付")
    if op in ("verify", "resume", "revise", "portable") and w["stage"] == "已交付":
        info = work_files.delivered(root, w)
        if op == "verify":
            return info
        if op == "portable":
            last = w["versions"][-1]
            if w["requirements"].get("narration") and not last.get("voiceReceipt"):
                f = root / last["id"] / "可编辑工程"
                receipt = work_files.archive_voice(root, w, f)
                # Earlier release records may predate the render policy.
                last["voiceReceipt"] = receipt
                if not info.get("policy", {}).get("voice"):
                    last["legacyVoice"] = vd.narration_source(w, None, f)
                save(state, w)
            return dict(version=last["id"], voiceReceipt=last.get("voiceReceipt"))
    teach = w["kind"] == "教学演示"
    sample = not teach and not w.get("promoSample", {}).get("confirmed")
    number = len(w["versions"]) + 1
    v = root / ("短样" if sample else "V" + str(number))
    f = v / "可编辑工程"
    movie = f / "movie.mp4"
    q = v / "验收记录.json"

    def update(stage):
        w["stage"] = stage
        save(state, w)
        return w

    if op in ("resume", "show"):
        return w
    if op == "revise":
        check(
            w["versions"] and w["stage"] == "已交付" and args,
            "请提供已交付作品和修改要求",
        )
        work_files.copy_edit(root / w["versions"][-1]["id"] / "可编辑工程", f)
        w["changes"] = args[0]
        return update("剪辑制作")
    if op == "confirm":
        check(
            sample
            and w["stage"] == "等待短样确认"
            and args[0]
            == digest(movie)
            == w["promoSample"]["sha256"]
            == digest(v / "短样.mp4"),
            "短样或确认指纹不符",
        )
        work_files.copy_edit(f, root / "V1" / "可编辑工程")
        w["promoSample"]["confirmed"] = True
        return update("剪辑制作")
    check(f.is_dir(), "请先创建作品或使用 revise")
    if op == "gap":
        w["missing"] = args[0]
        return update("待补充素材")
    if op == "voice":
        check(w["requirements"]["narration"], "本片无旁白")
        from setup_runtime import voice

        dest = f / "assets" / (args[1] if len(args) > 1 else "voice.wav")
        check(dest.resolve().parent == (f / "assets").resolve(), "旁白路径错误")
        check(dest.suffix == ".wav", "请使用 WAV 文件名")
        opts = dict(load(Path(args[0])), voice={"id": "z2", "version": 1})
        check(
            (isinstance(opts.get("text"), str) and opts["text"].strip())
            or (isinstance(opts.get("paragraphs"), list) and opts["paragraphs"]),
            "请提供完整讲稿 text",
        )
        voice()
        import voice_workflow, voice_profiles

        result = voice_workflow.render(opts, dest)
        if not result.get("skipped"):
            voice_profiles.archive_take(root, dest)
        return result
    check(op in ("sample", "produce", "verify", "deliver"), "未知操作")
    check(op != "sample" or sample, "仅宣传首版需做样")
    check(not sample or op in ("sample", "verify"), "请先确认短样")
    review = load(Path(args[0])) if op == "deliver" else None
    source = vd.inventory(f)
    if teach:
        tutorial.preflight(w, f, review)
        d = load(f / "teaching/lesson.json")
        times = [
            1,
            3.5,
            4.8,
            *[s["start"] + 0.1 for s in d["steps"]],
            *[t[0] for t in d["taps"]],
        ]
    elif sample:
        spec = load(f / "promo.json")
        promo.check_project(f, spec, 3)
        times = [x["at"] for x in spec["shots"]]
    else:
        times = promo.preflight(w, f, review=review)
        check(
            w["promoSample"]["sha256"] == digest(root / "短样" / "短样.mp4"),
            "已认可短样发生变化",
        )
        doc = json.loads(kernel("read", f))
        clips = [
            c
            for t in doc["tracks"]
            if not t.get("hidden")
            for c in t["clips"]
            if not c.get("disabled")
        ]
        for name in ["intro", "end"]:
            check(
                any(c["src"] == f"promo-brand/{name}/film.html" for c in clips),
                "缺少品牌动画",
            )
    if op in ("sample", "produce"):
        master = vd.narration_source(w, None, f)
        times = sorted(set(times + list(map(float, args))))
        policy = dict(
            moments=times,
            requirements=w["requirements"],
            voice=master,
            tools=[
                digest(x)
                for x in (
                    ENGINE,
                    ENGINE.with_name("render-policy.mjs"),
                    Path(__file__),
                    Path(vd.__file__),
                    Path(__file__).with_name("package-lock.json"),
                )
            ],
        )
        if (
            q.is_file()
            and movie.is_file()
            and w["stage"] == ("等待短样确认" if sample else "逐镜复核")
        ):
            prior = load(q)
            if prior.get("policy") == policy and prior.get("files") == source:
                if sample:
                    check(
                        digest(v / "短样.mp4")
                        == w["promoSample"]["sha256"]
                        == digest(movie),
                        "短样已变化",
                    )
                else:
                    vd.validate(w, f, prior)
                return dict(w, reused=True)
        start = time.monotonic()
        preview = look("look", f, *times)
        tmp = f / ".render.mp4"
        tmp.unlink(missing_ok=True)
        ready = time.monotonic()
        rendered = json.loads(kernel("render", f, tmp))
        done = time.monotonic()
        subprocess.run(
            ["ffmpeg", "-v", "error", "-xerror", "-i", tmp, "-f", "null", "-"],
            check=True,
        )
        meta = probe(tmp)
        stream = json.loads(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=avg_frame_rate,nb_frames",
                    "-of",
                    "json",
                    tmp,
                ]
            )
        )["streams"][0]
        from fractions import Fraction

        check(Fraction(stream["avg_frame_rate"]) == 30, "必须使用 30 fps")
        if teach:
            expected = d["steps"][-1]["end"] + 3.2
            check(
                abs(int(stream["nb_frames"]) - round(expected * 30)) <= 1
                and abs(meta["duration"] - expected) < 0.06,
                "实际帧数与教程时间线不符，检查各镜头 at 及片尾",
            )
        tmp.replace(movie)
        meta["file"] = movie.name
        meta["audio"] = bool(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "a",
                    "-show_entries",
                    "stream=index",
                    "-of",
                    "csv=p=0",
                    movie,
                ]
            )
        )
        info = dict(
            outputs=[meta],
            preview=preview,
            full=look("full", movie),
            cues=vd.subtitles(f / "captions.srt", meta["duration"]),
        )
        if sample:
            check(9.95 <= meta["duration"] <= 12.05, "短样须为10至12秒")
        else:
            vd.validate(w, f, info)
        if teach:
            info["teachingSamples"] = tutorial.inspect_render(f, meta["audio"])
        if not teach and not sample:
            promo.preflight(w, f, duration=meta["duration"])
        info["voice"] = vd.match_recording(f, master, [meta])
        info["files"] = vd.inventory(f)
        check(
            {k: x for k, x in info["files"].items() if k != "movie.mp4"}
            == {k: x for k, x in source.items() if k != "movie.mp4"},
            "渲染时工程发生改变",
        )
        info["policy"] = policy
        info["performance"] = dict(
            previewSeconds=round(ready - start, 3),
            render=rendered,
            validationSeconds=round(time.monotonic() - done, 3),
        )
        save(q, info)
        w.pop("missing", None)
        if sample:
            shutil.copyfile(movie, v / "短样.mp4")
            w["promoSample"] = dict(sha256=digest(movie), confirmed=False)
        return update("等待短样确认" if sample else "逐镜复核")
    info = load(q)
    check(info["files"] == source, "工程或成片已变化，请重新制作")
    if op == "verify":
        return info
    check(
        w["stage"] == "逐镜复核"
        and review.get("approved") is True
        and all(review.get(k) for k in ["picture", "sound", "captions"]),
        "请先完成复核",
    )
    vd.validate(w, f, info, review)
    at = review["cover"]["time"]
    check(0 <= at < info["outputs"][0]["duration"], "封面超出时间范围")
    with TemporaryDirectory(dir=v) as tmp:
        cover = Path(tmp) / "封面.jpg"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-ss",
                str(at),
                "-i",
                movie,
                "-frames:v",
                "1",
                "-q:v",
                "1",
                cover,
            ],
            check=True,
        )
        check(cover.stat().st_size > 0)
        return work_files.commit_delivery(root, w, v, movie, review, cover, save)


def main(args):
    op, args = commands.parse(args)
    if op.startswith("accel-"):
        import acceleration

        if op in ("accel-calibrate", "accel-batch"):
            from setup_runtime import voice

            voice(retry=op == "accel-calibrate")
        return acceleration.command([op, *args])
    if op == "route":
        return route(args[0])
    if op == "doctor":
        from setup_runtime import doctor

        return doctor()
    if op == "create":
        req = load(Path(args[0]))
        check(req, "请提供至少一个作品需求")
        return [str(create(x)) for x in (req if isinstance(req, list) else [req])]
    root = Path(args[0]).resolve()
    if not (root / "作品信息.json").is_file():
        raise FileNotFoundError(f"未找到作品信息 {root}")
    if op in ("show", "resume"):
        return run(root, op, args[1:])
    from filelock import FileLock

    with FileLock(str(root / ".lock"), timeout=0):
        return run(root, op, args[1:])


if __name__ == "__main__":
    sys.exit(commands.cli(main, sys.argv[1:]))

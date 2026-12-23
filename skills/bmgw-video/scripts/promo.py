"""Promotion handoff. Sample films live outside the library and never become versions."""

import hashlib
import json
import math
import shutil
from pathlib import Path
from urllib.parse import unquote

import promo_research as research
import video_works as lib

KIT = lib.ENGINE.parent / "promo"
MARKETING = ("pain", "promise", "benefit", "action")
AUDIO_ROLES = ("music", "effect", "brand", "voice", "source")


def plan(work):
    if not work.get("promoVersion"):
        return None
    sample = work.get("promoSample") or {}
    return {
        "version": work["promoVersion"],
        **(
            {
                "marketing": list(MARKETING),
                "audioRoles": list(AUDIO_ROLES),
                "review": ["silentReview", "mixReview"],
            }
            if work["promoVersion"] >= 3
            else {}
        ),
        "guide": str(KIT / "README.md"),
        "catalog": str(KIT / "catalog.json"),
        "sample": sample,
        "stage": "制作全片"
        if sample.get("confirmed")
        else "等待短样确认"
        if sample
        else "制作短样",
        "research": {
            "requiredForMotion": work["promoVersion"] == 2,
            "index": str(research.CACHE),
            "feeds": list(research.FEEDS),
            "report": "promo-research.json",
            "command": "python P/promo.py search",
            "localFirst": True,
        },
        "spec": "promo.json",
        "hotspots": False,
        "fps": 30,
    }


def fingerprint(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def audible_media(root, folder, parents=()):
    """Follow active clips in the timeline and nested Film projects."""
    lib.check(folder not in parents, "宣传片时间线循环引用")
    tracks = json.loads(lib.kernel("read", folder))["tracks"]
    for track in tracks:
        if track.get("hidden") or track.get("muted"):
            continue
        for clip in track.get("clips", []):
            if clip.get("disabled") or clip.get("muted") or clip.get("volume") == 0:
                continue
            path = (folder / unquote(clip["src"])).resolve()
            lib.check(path.is_relative_to(root), "素材必须在工程内")
            if path.name == "film.html":
                yield from audible_media(root, path.parent, parents + (folder,))
            elif path.suffix.lower() in {
                ".wav",
                ".m4a",
                ".mp3",
                ".ogg",
                ".flac",
                ".weba",
                ".aac",
                ".mp4",
                ".webm",
                ".mov",
                ".m4v",
                ".mkv",
            }:
                yield path


def check_message_and_audio(folder, spec):
    marketing = spec.get("marketing")
    lib.check(isinstance(marketing, dict), "请填写营销主张、痛点、收益和行动入口")
    for key in MARKETING:
        lib.text(marketing.get(key), 500)
    claims = set()
    for shot in spec["shots"]:
        if shot.get("claim"):
            claim = lib.text(shot["claim"], 500)
            name = lib.text(shot.get("source"), 500)
            lib.check(
                name in spec["materials"] and (folder / name).stat().st_size,
                "卖点证据必须是已登记的非空素材",
            )
            claims.add(claim)
    lib.check(marketing["promise"].strip() in claims, "核心营销主张未关联证据镜头")

    root = folder.resolve()
    music = []
    other = set()
    for path in audible_media(root, root):
        name = path.relative_to(root).as_posix()
        role = spec["materials"].get(name, {}).get("audioRole")
        lib.check(role in AUDIO_ROLES, "请标注声音用途 " + name)
        if role == "music":
            music.append(path)
        else:
            other.add(path)
    lib.check(len(music) <= 1, "主配乐只能在时间线上出现一次")
    if music:
        digest = fingerprint(music[0])
        lib.check(
            all(
                fingerprint(p) != digest
                for p in other
                if p.stat().st_size == music[0].stat().st_size
            ),
            "主配乐与其他音轨内容重复",
        )


def check_project(folder, spec, version):
    lib.check(
        version in (2, 3) and spec.get("version", 2) == version, "请核对宣传工程版本"
    )
    research.verify(folder, spec, optional=version >= 3)
    if version >= 3:
        check_message_and_audio(folder, spec)


def preflight(work, folder, *, duration=None, review=None):
    sample = work.get("promoSample") or {}
    lib.check(
        sample.get("confirmed") is True and sample.get("sha256"),
        "请先展示短样并取得用户确认",
    )
    path = folder / "promo.json"
    lib.check(path.is_file(), "缺少宣传片分镜 promo.json")
    spec = lib.load(path)
    lib.check(
        isinstance(spec, dict) and spec.get("sample") == sample["sha256"],
        "分镜未对应已确认短样",
    )
    for field in ("audience", "brand", "concept", "style"):
        lib.text(spec.get(field), 500)
    shots = spec.get("shots")
    lib.check(isinstance(shots, list) and shots, "请登记宣传镜头")
    last = -1
    proof = False
    for shot in shots:
        lib.check(isinstance(shot, dict))
        at = shot.get("at")
        lib.check(
            type(at) in (float, int)
            and math.isfinite(at)
            and at >= 0
            and at > last
            and (duration is None or at < duration),
            "宣传镜头时间无效",
        )
        last = at
        lib.text(shot.get("intent"), 500)
        if shot.get("claim"):
            lib.text(shot["claim"], 500)
            source = (folder / lib.text(shot.get("source"), 500)).resolve()
            lib.check(
                source.is_relative_to(folder.resolve()) and source.is_file(),
                "宣传卖点缺少本地证据素材",
            )
            proof = True
    lib.check(proof, "至少一个卖点需要对应真实素材")
    if work.get("promoVersion", 1) >= 2:
        check_project(folder, spec, work["promoVersion"])
    if duration is not None:
        lib.check(
            fingerprint(folder / "movie.mp4") != sample["sha256"],
            "短样不能作为正式成片",
        )
    if review is not None:
        cover = review.get("cover")
        time = cover.get("time") if isinstance(cover, dict) else None
        lib.check(
            type(time) in (int, float)
            and math.isfinite(time)
            and time > 0
            and (duration is None or time < duration),
            "请指定宣传主视觉封面时间",
        )
        lib.text(review.get("promoReview"), 3000)
        if work["promoVersion"] >= 3:
            for key in ("silentReview", "mixReview"):
                lib.text(review.get(key), 3000)
    return [item["at"] for item in shots]


def prepare(folder, brand=None):
    """Install standalone, locally editable motion helpers without touching the timeline."""
    folder.mkdir(exist_ok=True, parents=True)
    target = folder / "promo-motion.js"
    lib.check(not target.exists(), "已存在宣传组件，请在新目录生成后合并")
    if brand:
        lib.check(not (folder / "promo-brand").exists(), "品牌组件已存在")
        shutil.copytree(
            KIT.parent / "teaching" / "brand" / brand, folder / "promo-brand"
        )
    shutil.copyfile(KIT / "motion.js", target)


def command(argv):
    import argparse, commands

    class Parser(argparse.ArgumentParser):
        def error(self, message):
            raise commands.Usage(message)

    if argv == ["--version"]:
        print(commands.VERSION)
        return

    if argv[:1] in (["sync"], ["search"], ["check"]):
        op = argv[0]
        cli = Parser(prog="promo.py " + op)
        if op == "sync":
            cli.parse_args(argv[1:])
            result = research.sync()
        elif op == "check":
            cli.add_argument("folder", type=Path)
            folder = cli.parse_args(argv[1:]).folder
            spec = lib.load(folder / "promo.json")
            lib.check(isinstance(spec, dict), "宣传分镜应为对象")
            check_project(folder, spec, spec.get("version", 2))
            result = {"verified": True}
        else:
            cli.add_argument("queries", nargs="+")
            cli.add_argument("--category")
            cli.add_argument("--limit", type=int, choices=range(1, 31), default=6)
            cli.add_argument("--offline", metavar="REASON", type=lib.text)
            cli.add_argument("--output", type=Path)
            args = cli.parse_args(argv[1:])
            result = research.search(
                args.queries, args.category, args.offline, args.limit
            )
            if args.output:
                lib.check(
                    args.output.name == "promo-research.json",
                    "请保存到 promo-research.json",
                )
                research.write(args.output, result)
        return result
    parser = Parser(
        description=__doc__,
        epilog="另有 search、sync、check 子命令，分别用 --help 查询",
    )
    parser.add_argument("folder", type=Path)
    parser.add_argument("--baoma", choices=("vertical", "wide"))
    args = parser.parse_args(argv)
    prepare(args.folder, args.baoma)


if __name__ == "__main__":
    import sys, commands

    sys.exit(commands.execute(command, sys.argv[1:]))

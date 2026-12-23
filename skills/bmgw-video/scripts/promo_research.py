"""Public metadata only. The network layer takes no project data or query text."""

import hashlib
import json
import os
import re
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from http.client import HTTPException
from pathlib import Path

import video_works as lib

KIT = lib.ENGINE.parent / "promo"
CACHE = lib.ROOT / "promo-v2"
PARK = "zinan92/park-studio/main/src/park_studio/bundled_catalog/catalog/"
CRAFT = "Vincentwei1021/video-shotcraft"
EFFECT = "gongnyang/awesome-ai-motion"
CASES = "guanmo-ai/awesome-ai-motion"
FEEDS = {
    "park-shots": PARK + "motions.json",
    "park-effects": PARK + "motion-styles.json",
    "park-cases": PARK + "video-cases.json",
    "shots": CRAFT + "/main/gallery/api/library.json",
    "effects": EFFECT + "/main/index.json",
    "cases": CASES + "/main/data/cases.json",
}
RAW = "https://raw.githubusercontent.com/"
MAX_BYTES = 16 * 1024 * 1024


def normalize(feed, data):
    kind = feed.split("-")[-1]
    park = feed.startswith("park-")
    records = data["cards"] if kind == "shots" else data if park else data[kind]
    lib.check(isinstance(records, list) and records, "目录无记录")
    result = []
    for entry in records:
        if kind == "shots":
            key = entry["name"]
            title = entry.get("zh") or key
            group = entry["category"]
            summary = entry["summary"] + " " + entry.get("use", "")
            url = f"https://github.com/{CRAFT}/blob/main/references/shots/{group}/{key}.md"
        elif kind == "effects":
            key = entry["id"].removeprefix("aim-") if park else entry["slug"]
            title, group, summary = (
                (entry["name"], entry["cat"], entry["sum"])
                if park
                else (
                    entry["en"],
                    entry["family"],
                    entry.get("oneLinerEn") or entry["en"],
                )
            )
            url = f"https://github.com/{EFFECT}/tree/main/effects/{key}"
        else:
            key = str(entry["id"])
            title = entry["title"]
            group, summary = (
                (entry["cat"], entry["sum"] or title)
                if park
                else (entry["category"], entry["summary"] or title)
            )
            url = (
                entry.get("post")
                or f"https://github.com/{CASES}/blob/main/data/cases.json"
            )
            source = entry.get("source")
            if isinstance(source, dict):
                url = source.get("url") or source.get("postUrl") or url
        lib.check(
            all(
                isinstance(v, str) and v.strip()
                for v in (title, group, key, summary, url)
            )
            and url.startswith("https://"),
            "无效目录条目",
        )
        result.append(
            {
                "id": kind + ":" + key,
                "title": title[:140],
                "category": group[:64],
                "summary": summary[:240],
                "url": url,
            }
        )
    return result


def write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=path.parent, delete=False, mode="w", encoding="utf8"
    ) as fp:
        tmp = Path(fp.name)
        try:
            json.dump(payload, fp, ensure_ascii=False, indent=2)
            fp.flush()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def update(feed):
    try:
        with urllib.request.urlopen(RAW + FEEDS[feed], timeout=12) as response:
            raw = response.read(MAX_BYTES + 1)
        lib.check(len(raw) <= MAX_BYTES, "目录过大")
        items = normalize(feed, json.loads(raw))
        record = {
            "source": RAW + FEEDS[feed],
            "sha256": hashlib.sha256(raw).hexdigest(),
            "updated": datetime.now(UTC).isoformat(),
            "count": len(items),
        }
        write(CACHE / (feed + ".json"), dict(record, items=items))
        return dict(record, status="online")
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        EOFError,
        HTTPException,
        RecursionError,
    ) as error:
        return {
            "status": "unavailable",
            "reason": type(error).__name__,
            "source": RAW + FEEDS[feed],
        }


def sync():
    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(FEEDS, pool.map(update, FEEDS)))


def index():
    book = lib.load(KIT / "catalog.json")
    rows = {
        "local:" + k: {
            "id": "local:" + k,
            "title": k,
            "category": "local",
            "summary": v,
            "url": "catalog.json",
            "feeds": ["local"],
        }
        for k, v in book["recipes"].items()
    }
    for item in book.get("sound", []):
        rows["sound:" + item["id"]] = dict(
            item, id="sound:" + item["id"], category="sound", feeds=["local"]
        )
    for feed in FEEDS:
        path = CACHE / (feed + ".json")
        if not path.is_file():
            continue
        try:
            entries = lib.load(path)["items"]
            for item in entries:
                prior = rows.get(item["id"])
                if prior:
                    prior["feeds"].append(feed)
                    if not item["url"].endswith("/data/cases.json"):
                        prior["url"] = item["url"]
                    if item["title"] != prior["title"]:
                        prior["summary"] += " " + item["title"]
                else:
                    rows[item["id"]] = dict(item, feeds=[feed])
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return rows


def rank(rows, query, category=None, limit=6):
    words = re.findall(r"[\w-]+", query.lower())

    def score(row):
        title = (row["id"] + " " + row["title"]).lower()
        desc = row["summary"].lower()
        matches = sum(w in title or w in desc for w in words)
        return 8 * matches + sum(
            6 * (w in title) + 2 * (w in desc) + (w in row["category"].lower())
            for w in words
        )

    scored = [
        (score(r), r)
        for r in rows.values()
        if (not category and r["category"] != "sound")
        or category in (r["category"], r["id"].split(":")[0])
    ]
    return [r for n, r in sorted(scored, key=lambda pair: -pair[0])[:limit] if n]


def search(queries, category=None, offline=None, limit=6):
    def select():
        rows = index()
        return {q: rank(rows, q, category, limit) for q in queries}

    local = select()
    sources = {} if offline else sync()
    return {
        "version": 2,
        "at": datetime.now(UTC).isoformat(),
        "category": category,
        "local": {q: [r["id"] for r in hits] for q, hits in local.items()},
        "sources": sources,
        "offline": offline,
        "results": local if offline else select(),
    }


def verify(folder, spec, *, optional=False):
    # Sources are declarations checked against files, never an automatic license grant.
    lib.check(isinstance(spec, dict), "宣传分镜应为对象")
    files = spec.get("materials")
    lib.check(isinstance(files, dict), "请登记宣传素材来源")
    for path in folder.rglob("*"):
        rel = path.relative_to(folder)
        if not path.is_file() or any(
            p in (".openfilm", ".git", "node_modules") for p in rel.parts
        ):
            continue
        if len(rel.parts) == 1 and re.fullmatch(
            r"movie\.mp4|variant-[a-z0-9_-]+\.mp4", path.name
        ):
            continue
        if path.suffix.lower() not in (
            ".mp4",
            ".webm",
            ".mov",
            ".m4v",
            ".mkv",
            ".wav",
            ".ogg",
            ".flac",
            ".m4a",
            ".aac",
            ".mp3",
            ".js",
            ".mjs",
            ".html",
            ".css",
            ".svg",
            ".gif",
            ".png",
            ".webp",
            ".jpeg",
            ".jpg",
            ".woff",
            ".woff2",
            ".ttf",
            ".otf",
            ".glb",
            ".gltf",
            ".obj",
            ".avif",
            ".weba",
            ".apng",
            ".json",
        ):
            continue
        if rel.as_posix() in (
            "promo.json",
            "promo-research.json",
            "production.json",
            "quality.json",
        ):
            continue
        lib.check(rel.as_posix() in files, "未登记素材来源 " + rel.as_posix())
    for name, record in files.items():
        p = (folder / name).resolve()
        lib.check(
            p.is_relative_to(folder.resolve())
            and p.is_file()
            and isinstance(record, dict),
            "素材文件无效 " + name,
        )
        lib.check(
            record.get("origin") in ("original", "project", "external"),
            "来源不明 " + name,
        )
        if record["origin"] != "external":
            continue
        for field in ("source", "license", "credit", "version"):
            lib.text(record.get(field), 1000)
        lib.check(
            record["source"].startswith("https://")
            and record.get("commercial") is True
            and record.get("reviewed") is True
            and record["license"].lower().strip()
            not in ("unknown", "none", "未核实", "不明")
            and not re.search(
                r"\bnc\b|non[- ]?commercial|非商业|禁止商用|不可商用|仅限个人|仅供学习|待核实|未知",
                record["license"],
                re.IGNORECASE,
            ),
            "外部素材商用授权未确认 " + name,
        )
        proof = (folder / lib.text(record.get("proof"), 500)).resolve()
        lib.check(
            proof.is_relative_to(folder.resolve())
            and proof.is_file()
            and proof != p
            and proof.stat().st_size > 0,
            "缺少授权凭据 " + name,
        )
        with p.open("rb") as stream:
            lib.check(
                hashlib.file_digest(stream, "sha256").hexdigest()
                == record.get("sha256"),
                "素材版本已变更 " + name,
            )
    lib.check(
        isinstance(spec.get("shots"), list)
        and spec["shots"]
        and all(isinstance(s, dict) for s in spec["shots"]),
        "请登记宣传镜头",
    )
    animated = [s for s in spec["shots"] if s.get("motion") is not False]
    if optional:
        # Origin and licensing are mandatory even when no catalog was queried.
        animated = [s for s in animated if s.get("motion") not in ("original", "reuse")]
        if not animated:
            return
    if not animated:
        lib.text(spec.get("noMotionReason"), 500)
        return
    path = folder / "promo-research.json"
    lib.check(path.is_file(), "缺少动效检索记录")
    report = lib.load(path)
    lib.check(
        isinstance(report, dict)
        and report.get("version") == 2
        and isinstance(report.get("local"), dict)
        and isinstance(report.get("results"), dict)
        and report["results"]
        and report["local"].keys() == report["results"].keys(),
        "动效检索记录不完整",
    )
    if report.get("offline"):
        lib.text(report["offline"], 500)
    else:
        sources = report.get("sources")
        lib.check(
            isinstance(sources, dict)
            and all(
                isinstance(sources.get(k), dict)
                and sources[k].get("source") == RAW + v
                and (
                    (
                        sources[k].get("status") == "online"
                        and re.fullmatch("[0-9a-f]{64}", str(sources[k].get("sha256")))
                    )
                    or (
                        sources[k].get("status") == "unavailable"
                        and sources[k].get("reason")
                    )
                )
                for k, v in FEEDS.items()
            ),
            "缺少在线检索或降级说明",
        )
    for shot in animated:
        motion = shot.get("motion")
        lib.check(
            isinstance(motion, dict)
            and isinstance(motion.get("query"), str)
            and motion["query"] in report["results"],
            "镜头未关联动效检索",
        )
        candidates = report["results"][motion["query"]]
        lib.check(
            report.get("category") != "sound"
            and isinstance(candidates, list)
            and (
                motion.get("pick") == "original"
                or any(
                    isinstance(c, dict)
                    and c.get("id")
                    and c["id"] == motion.get("pick")
                    for c in candidates
                )
            ),
            "选用动效未命中",
        )
        lib.text(motion.get("why"), 500)

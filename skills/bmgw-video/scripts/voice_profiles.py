from runtime import ROOT

"""Shared configuration for local VoiceDesign roles."""

import os

import hashlib
import json
import re
from pathlib import Path
from shutil import copyfile
from time import time
from uuid import uuid4

STORE = Path(os.getenv("STUDIO_VOICE_STORE", ROOT / "voice"))
QWEN = ROOT / "studio-film-qwen"
REF = Path(__file__).resolve().parent / "tools/video/z2"
SOURCE = json.loads((REF / "source.json").read_text())
ROLES = {
    "z2": (
        "Z2 教学女讲师",
        "三十岁左右的女性门店讲师，明亮清透、温暖柔和的中高音，声音有实体感，标准普通话，干净自然，语速适中。你是耐心的店长，正陪新同事第一次操作。亲切地边看边说，语句连贯，重要操作说仔细，补充说明一带而过，看到结果时微笑着把话说完。",
    ),
    "trainer-m": (
        "沉稳男讲师",
        "四十岁左右的男性培训讲师，标准普通话，温厚结实的中低音，沉稳从容。面对一位新同事，边看边指导，关键动作清楚连读，句尾自然收轻。",
    ),
    "professional": (
        "专业女性旁白",
        "三十五岁左右的女性旁白，中音通透，标准普通话，清晰、知性、克制。自然介绍产品，语句连贯，重点明确，收尾柔和。",
    ),
    "energetic": (
        "活力型讲解员",
        "二十五岁左右的年轻女性，明亮清爽的中高音，标准普通话。像给朋友分享新品一样热情，节奏轻快，咬字清楚，微笑着自然收尾。",
    ),
    "story-m": (
        "故事型男旁白",
        "四十岁左右的男性叙述者，标准普通话，温和低沉，有画面感。坐下来向朋友讲故事，叙述舒展，情绪含蓄，收尾轻柔。",
    ),
}


def digest(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def request(role, text, attempt=0):
    return {
        "model": role.get("model", SOURCE["model"]),
        "revision": role.get("revision", SOURCE["revision"]),
        "options": role.get("options", SOURCE["options"]),
        "seed": role.get("seed", SOURCE["seed"]) + attempt,
        "text": text,
        "instruct": role["description"],
    }


PROCESSING = {"version": 1, "breathLimit": 18, "tailLimit": 3, "lufs": -17, "peak": -2}


def sha(f):
    return hashlib.sha256(Path(f).read_bytes()).hexdigest()


def read(f):
    return json.loads(Path(f).read_text())


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix("." + uuid4().hex)
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    tmp.replace(path)


def record(event, **data):
    STORE.mkdir(parents=True, exist_ok=True)
    with (STORE / "events.jsonl").open("a") as out:
        print(
            json.dumps(dict(event=event, time=time(), **data), ensure_ascii=False),
            file=out,
        )


def latest(gender):
    log = STORE / "events.jsonl"
    if log.exists():
        for line in reversed(log.read_text().splitlines()):
            row = json.loads(line)
            if row["event"] in ("confirm", "use") and (
                not gender or gender in row["description"]
            ):
                return {"id": row["id"], "version": row["version"]}
    if gender == "女":
        return {"id": "z2"}
    raise ValueError("没有匹配的已确认历史角色，请指定角色")


def skip(brief, narration=None):
    if narration is False or re.search(
        r"(?:不要|无需|不需要|不加|去掉|取消|不带|无)(?:任何|新增|中文|男声|女声)?(?:旁白|配音|解说)",
        brief,
    ):
        return {"skip": True}
    if re.search(
        "保留(?:视频|素材|现场)?原声|只用原声|原声不变|保留原音", brief
    ) and not re.search(
        "(?:加|加上|需要|同时|保留)(?:中文|一条|男声|女声)?(?:配音|旁白|讲解)", brief
    ):
        return {"skip": True}
    return {}


def select(brief, kind="", narration=None):
    if skip(brief, narration):
        return {"skip": True}
    if re.search("上次|上回|之前那个", brief) and re.search(
        "男声|女声|男讲师|女讲师|配音|音色|旁白", brief
    ):
        return latest("男" if "男" in brief else "女" if "女" in brief else "")
    # Prefer an explicitly named, saved role over a generic gender hint.
    matches = [read(path) for path in (STORE / "roles").glob("*/*.json")]
    named = [r for r in matches if r.get("confirmed") and r["name"] in brief]
    if named:
        pick = max(named, key=lambda r: (len(r["name"]), r["version"]))
        return {"id": pick["id"], "version": pick["version"]}
    for pat, r in [
        (r"(?i)z2|教学女讲师", "z2"),
        ("故事型男|男声讲故事", "story-m"),
        ("男讲师|男声|男性旁白", "trainer-m"),
        ("活力|年轻有朝气", "energetic"),
        ("专业女|女性旁白|女声|女讲师", "professional"),
    ]:
        if re.search(pat, brief):
            return {"id": r}
    if kind == "教学演示" or re.search("教学视频|操作教程|教程视频|教学演示", brief):
        return {"id": "z2"}
    if narration or re.search("讲解|配音|旁白|解说", brief):
        return {
            "id": "professional"
            if kind == "产品宣传"
            else "story-m"
            if "故事" in brief
            else "professional"
        }
    return {}


def validate(spec):
    if not isinstance(spec, dict) or set(spec) - {
        "id",
        "version",
        "description",
        "name",
        "skip",
    }:
        raise ValueError("配音角色配置无效")
    if "skip" in spec:
        if spec != {"skip": True} or spec["skip"] is not True:
            raise ValueError("跳过配音时无需角色配置")
        return spec
    if "id" not in spec and "description" not in spec:
        raise ValueError("请指定角色或描述")
    if not re.fullmatch("[a-z][a-z0-9-]{0,48}", str(spec.get("id", "custom"))):
        raise ValueError("角色编号无效")
    if type(spec.get("version", 1)) != int or spec.get("version", 1) < 1:
        raise ValueError("角色版本无效")
    for k in ("name", "description"):
        if k in spec and (
            not isinstance(spec[k], str) or not 1 <= len(spec[k].strip()) <= 600
        ):
            raise ValueError("角色描述无效")
    return spec


def profile(spec):
    spec = validate(spec)
    desc = spec.get("description")
    rid = spec.get("id", "custom-" + digest(desc)[:12])
    if rid in ROLES and desc and desc != ROLES[rid][1]:
        if spec.get("version", 1) != 1:
            raise ValueError("指定版本不允许改写角色")
        rid = "custom-" + digest(desc)[:12]
    ver = spec.get("version", 1)
    if rid in ROLES and ver != 1:
        raise ValueError("未知预设版本")
    file = STORE / "roles" / rid / f"{ver}.json"
    if file.exists() and rid != "z2":
        r = read(file)
        if desc and r["description"] != desc:
            raise ValueError("该版本已存在，请使用新版本")
        return r
    if rid not in ROLES and not desc:
        raise ValueError("找不到该角色版本")
    name, desc = ROLES.get(rid, (spec.get("name", rid), desc))
    result = {
        "id": rid,
        "name": name,
        "version": ver,
        "description": desc,
        "confirmed": rid == "z2",
        "processing": PROCESSING,
        "model": SOURCE["model"],
        "revision": SOURCE["revision"],
        "seed": SOURCE["seed"],
        "options": SOURCE["options"],
    }
    if rid == "z2":
        result.update(
            stats=read(REF / "stats.json"),
        )
        result["sha"] = digest(result)
    return result


def catalog():
    custom = [
        read(f)
        for f in sorted((STORE / "roles").glob("*/*.json"))
        if f.parent.name not in ROLES
    ]
    return [profile({"id": key}) for key in ROLES] + custom


def preview(role, audio, script, stats):
    if role["confirmed"]:
        raise ValueError("该角色已确认，不能覆盖原始参考")
    token = digest([role, sha(audio), script])
    folder = STORE / "previews" / token
    folder.mkdir(exist_ok=True, parents=True)
    copyfile(audio, folder / "sample.wav")
    write(
        folder / "profile.json",
        dict(
            role,
            stats=stats,
            text=script,
            reference=str(folder / "sample.wav"),
            sha=sha(audio),
        ),
    )
    return token


def confirm(token):
    if not re.fullmatch("[0-9a-f]{64}", token):
        raise ValueError("试听编号无效")
    r = read(STORE / "previews" / token / "profile.json")
    original = {
        k: v for k, v in r.items() if k not in ("stats", "text", "reference", "sha")
    }
    if (
        r["sha"] != sha(r["reference"])
        or digest([original, r["sha"], r["text"]]) != token
    ):
        raise ValueError("试听或角色信息已改变")
    dest = STORE / "roles" / r["id"] / f"{r['version']}.json"
    if dest.exists():
        if read(dest)["sha"] != r["sha"]:
            raise ValueError("角色已确认，不能覆盖")
        return read(dest)
    r.update(confirmed=True, confirmedAt=time())
    write(dest, r)
    record("confirm", **r)
    return r


def plan(opts):
    rules = opts.get("requirements", {})
    brief = opts.get("brief", "")
    flag = opts.get("narration", rules.get("narration"))
    if skip(brief, flag):
        return {"skip": True}
    spec = opts.get("voice", rules.get("voice"))
    if spec is None:
        spec = select(brief, opts.get("kind", ""), flag)
        if not spec:
            return {}
    spec = validate(spec)
    if spec.get("skip"):
        return spec
    return {"version": 1, **spec}


def for_work(work, base):
    job = work.get("job", {})
    if job.get("voice") and job.get("base") == base:
        return job["voice"]
    prev = next((v for v in work["versions"] if v["id"] == base), {})
    for note in reversed(prev.get("notes", [])):
        if note.get("state") == "已处理":
            continue
        content = note["text"]
        if skip(content):
            return {"skip": True}
        if re.search("换成|改用|更换为", content):
            content = re.split("换成|改用|更换为", content)[-1]
        if re.search(
            "男声|女声|讲师|[zZ]2|音色|原声|换.*旁白|活力|旁白|配音", content
        ) and not re.search(
            "音色不变|不换|(?:保留|沿用)(?:原来|当前|原有|这次|上次)?的?(?:男声|女声|配音|旁白|音色)",
            content,
        ):
            change = select(content)
            if (
                change.get("skip")
                or re.search("男声|女声|讲师|[zZ]2|活力|换成|改用|新增|加上", content)
                and change
            ):
                return plan({"voice": change})
    if prev:
        return prev.get("voice", {})
    return plan(work)


NARRATION_POLICY = "single-take-v1"


def take_record(row):
    # Bind the complete receipt (including script, source and edits) to the
    # actual output. Use a separate record per export of a cached waveform.
    fingerprint = digest(row)
    return STORE / "masters" / row["sha"] / (fingerprint + ".json")


def register_take(row):
    row["policy"] = NARRATION_POLICY
    validate_origin(row)
    write(take_record(row), {"sha": row["sha"], "policy": NARRATION_POLICY})


def validate_origin(row, proof=None):
    lines = row.get("script", [])
    if len(lines) != 1:
        raise ValueError("旁白必须是整篇一次合成的录音")
    if row.get("exact"):
        raise ValueError("请完整合成")
    segments = row.get("segments", [])
    if len(segments) != 1:
        raise ValueError("当前录音有多个合成来源，须整篇重配")
    part = segments[0]
    run = part["run"]
    request_id = digest(run["request"])
    folder = proof if proof is not None else STORE / "raw" / request_id

    def words(text):
        return re.sub(r"[^一-鿿a-zA-Z0-9]", "", text.replace("诶艾", "AI"))

    if (
        words(run["request"]["text"]) != words(part["text"])
        or part["text"] != lines[0]["text"]
        or part["coverage"] != 1
        or not (folder / "run.json").is_file()
        or read(folder / "run.json") != run
        or not (folder / "dry.wav").is_file()
        or sha(folder / "dry.wav") != run["sha"]
    ):
        raise ValueError("整篇配音的原始干声或合成记录不一致")


def proof_path(project, row):
    return project / "旁白凭据" / digest(row)


def archive_take(project, wav):
    """Keep a verified copy independent of the installation. Never import into STORE."""
    from tempfile import TemporaryDirectory

    row = read(wav.with_suffix(".voice.json"))
    if sha(wav) != row["sha"] or row.get("preview") or row.get("engine") != "qwen":
        raise ValueError("旁白与合成记录不符")
    target = proof_path(project, row)
    if not target.exists():
        check_single_take(row, {})
        run = row["segments"][0]["run"]
        raw = STORE / "raw" / digest(run["request"])
        target.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=target.parent) as tmp:
            folder = Path(tmp) / "proof"
            folder.mkdir()
            for name in ("dry.wav", "run.json"):
                copyfile(raw / name, folder / name)
            copyfile(take_record(row), folder / "master.json")
            write(folder / "receipt.json", {"receipt": digest(row)})
            check_single_take(row, {}, folder)
            folder.rename(target)
    check_single_take(row, {}, target)
    return digest(row)


def check_single_take(row, clip, proof=None):
    if (
        clip.get("time") not in (None, [], [0], [0, None])
        or clip.get("reverse")
        or clip.get("speed", 1) != 1
    ):
        raise ValueError("整篇旁白只能以原速完整使用，不能切片、变速或倒放")
    validate_origin(row, proof)
    if proof is not None and read(proof / "receipt.json") != {"receipt": digest(row)}:
        raise ValueError("随片旁白凭据与本稿不一致")
    record = take_record(row) if proof is None else proof / "master.json"
    if (
        row.get("policy") != NARRATION_POLICY
        or not record.is_file()
        or read(record) != {"sha": row["sha"], "policy": NARRATION_POLICY}
    ):
        raise ValueError("缺少整稿合成凭据或记录已修改，请用完整讲稿重新生成")


def active(folder, tracks, wanted, has_voice, *, verified=None, master=None):
    from urllib.parse import unquote

    roles = set()
    count = 0
    for track in tracks:
        if track.get("hidden") or track.get("muted"):
            continue
        for clip in track.get("clips", []):
            if clip.get("disabled") or clip.get("volume") == 0 or clip.get("muted"):
                continue
            wav = (folder / unquote(clip["src"])).resolve()
            if wav.suffix.lower() != ".wav" or not wav.is_relative_to(folder.resolve()):
                continue
            report = wav.with_suffix(".voice.json")
            if not report.is_file():
                if wav.is_file() and (STORE / "masters" / sha(wav)).is_dir():
                    raise ValueError("工作室旁白缺少同名 .voice.json")
                continue
            row = read(report)
            count += 1
            if count != 1:
                raise ValueError("只允许一个完整旁白片段，禁止多份配音或重复引用")
            if row.get("engine") != "qwen":
                if row.get("engine") in ("vits", "kokoro"):
                    raise ValueError(
                        "旧版合成旁白仅供历史工程播放，新交付请使用整稿配音"
                    )
                continue
            role = row["role"]
            current = profile({"id": role["id"], "version": role["version"]})
            if (
                row.get("preview")
                or not current["confirmed"]
                or current["sha"] != role.get("sha")
                or row["sha"] != sha(wav)
            ):
                raise ValueError("试听、未确认或被更改的语音不能交付")
            proof = (
                proof_path(folder.parent.parent, row)
                if folder.name == "可编辑工程"
                else None
            )
            check_single_take(row, clip, proof if proof and proof.exists() else None)
            if master is not None:
                master.update(
                    file=wav.relative_to(folder.resolve()).as_posix(),
                    sha=row["sha"],
                    receipt=digest(row),
                    policy=NARRATION_POLICY,
                    at=clip.get("at", 0),
                    duration=row["duration"],
                )
            roles.add((role["id"], role["version"]))
            if verified is not None:
                verified[wav.relative_to(folder.resolve()).as_posix()] = row["sha"]
    if len(roles) > 1:
        raise ValueError("同一视频只支持一个配音角色")
    if not has_voice or wanted.get("skip"):
        if roles or (wanted.get("skip") and has_voice):
            raise ValueError("配音与原声要求冲突")
        if wanted and not wanted.get("skip"):
            raise ValueError("缺少指定旁白")
        return {"skip": True}
    if wanted:
        p = profile(wanted)
        if (p["id"], p["version"]) not in roles:
            raise ValueError("请使用已指定旁白及对应的 .voice.json 记录")
    if roles:
        rid, ver = roles.pop()
        return {"id": rid, "version": ver}
    return {}

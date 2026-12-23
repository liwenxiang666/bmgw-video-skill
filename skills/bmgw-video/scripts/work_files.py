"""Transactions and verification for local, versioned deliveries."""

import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import video_delivery as vd
import voice_profiles as vp
from video_works import load


class IncompleteDelivery(ValueError):
    pass


def copy_edit(source, target):
    """Exclude only the root render and cache. Asset filenames are unrestricted."""

    def ignore(directory, names):
        return (
            {".openfilm", "movie.mp4", ".render.mp4"}
            if Path(directory) == source
            else set()
        )

    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise FileExistsError(f"目标工程已存在，停止覆盖 {target}")
    with TemporaryDirectory(dir=target.parent) as tmp:
        staged = Path(tmp) / "copy"
        shutil.copytree(source, staged, ignore=ignore)
        staged.rename(target)


def check_archive(root, folder, master, receipt):
    wav = (folder / master["file"]).resolve()
    if not wav.is_relative_to(folder.resolve()):
        raise IncompleteDelivery("旁白路径超出工程")
    row = load(wav.with_suffix(".voice.json"))
    if vp.digest(row) != receipt or vd.digest(wav) != row["sha"]:
        raise IncompleteDelivery("旁白或凭据发生变化")
    vp.check_single_take(row, {}, vp.proof_path(root, row))


def archive_voice(root, work, folder):
    master = vd.narration_source(work, None, folder)
    if not master:
        return None
    return vp.archive_take(root, folder / master["file"])


def delivered(root, work):
    last = work["versions"][-1]
    folder = root / last["id"]
    output = folder / (root.name + ".mp4")
    edit = folder / "可编辑工程"
    try:
        if not edit.is_dir() or output.relative_to(root).as_posix() != last["file"]:
            raise IncompleteDelivery("成片路径或工程异常")
        names = ("封面.jpg", "复核.json", "验收记录.json")
        for name in names:
            path = folder / name
            if not path.is_file() or not path.stat().st_size:
                raise IncompleteDelivery("缺少或损坏 " + name)
            if "artifacts" in last and vd.digest(path) != last["artifacts"][name]:
                raise IncompleteDelivery("交付文件发生变化 " + name)
        if load(folder / "复核.json").get("approved") is not True:
            raise IncompleteDelivery("缺少复核通过记录")
        info = load(folder / "验收记录.json")
        files = vd.inventory(edit)
        files["movie.mp4"] = vd.digest(output)
        if files != info["files"] or files["movie.mp4"] != last["sha256"]:
            raise IncompleteDelivery("交付后工程或成片已变化")
        if last.get("voiceReceipt"):
            check_archive(
                root,
                edit,
                last.get("legacyVoice") or info["policy"]["voice"],
                last["voiceReceipt"],
            )
        return info
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise IncompleteDelivery(
            f"{last['id']} 交付不完整，请从备份恢复后再验证。{exc}"
        ) from exc


def commit_delivery(root, work, v, movie, review, cover, save):
    """Publish metadata last. Keep the render until all other writes succeed."""
    receipt = (
        archive_voice(root, work, movie.parent)
        if work["requirements"].get("narration")
        else None
    )
    output = v / (work["title"] + ".mp4")
    with TemporaryDirectory(dir=v) as tmp:
        staged = Path(tmp)
        shutil.copyfile(movie, staged / output.name)
        shutil.copyfile(cover, staged / "封面.jpg")
        save(staged / "复核.json", review)
        sha = vd.digest(staged / output.name)
        if sha != load(v / "验收记录.json")["files"]["movie.mp4"]:
            raise IncompleteDelivery("复制的成片与验收记录不符")
        for name in (output.name, "封面.jpg", "复核.json"):
            (staged / name).replace(v / name)
    artifacts = {
        name: vd.digest(v / name) for name in ("封面.jpg", "复核.json", "验收记录.json")
    }
    work["versions"].append(
        dict(
            id=v.name,
            file=output.relative_to(root).as_posix(),
            sha256=sha,
            artifacts=artifacts,
            voiceReceipt=receipt,
            changes=work.pop("changes", "首版"),
        )
    )
    work["stage"] = "已交付"
    save(root / "作品信息.json", work)
    movie.unlink(missing_ok=True)
    return work

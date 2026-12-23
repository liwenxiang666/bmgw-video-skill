"""Full integration with synthetic inputs. Run from a temporary workspace."""

import sys, subprocess, json, shutil
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/bmgw-video/scripts")
)
import tutorial, video, promo
from runtime import ROOT
from video_works import load

im = Path("演示 图片.png")
subprocess.run(
    [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "color=#838acc:s=540x960",
        "-frames:v",
        "1",
        "-threads",
        "1",
        im,
    ],
    check=True,
)
wide = "wide" in sys.argv
device = "desktop" if wide else "phone"
asset = "instrument" if wide else "hero-phone"
w, h = (1920, 1080) if wide else (1080, 1920)
v = "横版教学" if wide else "竖版教程"
root = video.create(
    dict(
        title=v,
        brief="生成教学视频",
        requirements=dict(narration=False),
        assets=[str(im)],
    )
)
f = root / "V1/可编辑工程"
(f / "captions.srt").write_text(
    "1\n00:00:05,800 --> 00:00:07,500\n选择蓝色方块\n", encoding="utf8"
)
tutorial.build(
    f,
    dict(
        project="宝妈来客",
        subject="色彩演示",
        device=device,
        action="选择蓝色",
        aspect="16:9" if wide else "9:16",
        steps=[dict(label="选择", start=5.667, end=7.8)],
        focusAreas=[[5.8, 7.5, 100, 100, 200, 200]],
        taps=[[6.6, 180, 180]],
    ),
)
shutil.copyfile(im, f / "teaching/assets" / f"{asset}.png")
(
    f / "film.html"
).write_text(f"""<!doctype html><html><head><meta name="viewport" content="width={w}, height={h}"></head><body>
<section><track kind="captions" src="captions.vtt"></section>
<section><iframe id="guide" src="teaching/timeline.html#t=0,7.8"></iframe></section>
<section><iframe id="start" at="0" src="teaching/intro/film.html#t=0,3.4"></iframe>
<iframe id="title" at="3.4" src="teaching/title.html#t=0,2.267"></iframe>
<img id="picture" at="5.667" src="teaching/assets/{asset}.png#t=0,2.133">
<iframe id="end" at="7.8" src="teaching/end/film.html#t=0,3.2"></iframe></section></body></html>""")
video.main(["produce", str(root), "6.3", "9.9"])
print(video.main(["verify", str(root)])["outputs"])

assert video.main(["produce", str(root), "6.3", "9.9"])["reused"]
assert video.main(["verify", str(root)])["performance"]["render"]["seconds"] > 0

review = root / "review.json"
video.save(
    review,
    dict(approved=True, narration=False, picture="test", sound="test", captions="test"),
)
video.main(["deliver", str(root), str(review)])
video.main(["verify", str(root)])
for name in ("封面.jpg", "复核.json", "验收记录.json", root.name + ".mp4"):
    item = root / "V1" / name
    data = item.read_bytes()
    for op in ("resume", "verify"):
        item.unlink()
        try:
            video.main([op, str(root)])
        except video.work_files.IncompleteDelivery:
            pass
        else:
            raise AssertionError((name, op))
        item.write_bytes(data + b"changed")
        try:
            video.main([op, str(root)])
        except video.work_files.IncompleteDelivery:
            pass
        else:
            raise AssertionError((name, op, "changed"))
        item.write_bytes(data)
assert video.main(["resume", str(root)])["stage"] == "已交付"

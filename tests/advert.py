import sys, subprocess
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/bmgw-video/scripts")
)
import video, promo
from video_works import load

im = Path("虚构色板.png")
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
root = video.create(dict(title="色板宣传", brief="产品宣传", assets=[str(im)]))
f = root / "短样/可编辑工程"
promo.prepare(f, "vertical")
# A nested user file may have the same name as the renderer output.
(f / "assets/movie.mp4").write_bytes(b"source")


def build(sample=None):
    intro = (
        '<iframe id="intro" at="0" src="promo-brand/intro/film.html#t=0,3.4"></iframe>'
        if sample
        else ""
    )
    end = (
        '<iframe id="out" at="13.4" src="promo-brand/end/film.html#t=0,3.2"></iframe>'
        if sample
        else ""
    )
    (f / "film.html").write_text(
        f'<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=1080, height=1920"></head><body><section>{intro}<img id="card" at="{3.4 if sample else 0}" src="assets/虚构色板.png#t=0,10">{end}</section></body></html>',
        encoding="utf8",
    )
    files = {
        p.relative_to(f).as_posix(): dict(origin="original", audioRole="brand")
        for p in f.rglob("*")
        if p.is_file() and ".openfilm" not in p.parts and p.name != "promo.json"
    }
    video.save(
        f / "promo.json",
        dict(
            version=3,
            sample=sample,
            brand="宝妈来客",
            style="测试",
            concept="色板",
            audience="测试",
            marketing=dict(
                pain="找色", promise="显示蓝色", benefit="查看", action="首页"
            ),
            materials=files,
            shots=[
                dict(
                    at=3.4 if sample else 0,
                    intent="色板",
                    claim="显示蓝色",
                    source="assets/虚构色板.png",
                    motion=False,
                )
            ],
        ),
    )


build()
w = video.main(["sample", str(root), "1", "5"])
assert w["stage"] == "等待短样确认"
try:
    video.main(["confirm", str(root), "invalid"])
except ValueError:
    pass
else:
    raise AssertionError()
key = w["promoSample"]["sha256"]
video.main(["confirm", str(root), key])
f = root / "V1/可编辑工程"
assert (f / "assets/movie.mp4").read_bytes() == b"source" and not (
    f / "movie.mp4"
).exists()
build(key)
video.main(["produce", str(root), "1", "8", "16"])
video.save(
    root / "qa.json",
    dict(
        approved=True,
        narration=False,
        picture="test",
        sound="test",
        captions="test",
        promoReview="test",
        silentReview="test",
        mixReview="test",
        cover=dict(time=6),
    ),
)
video.main(["deliver", str(root), str(root / "qa.json")])
assert video.main(["verify", str(root)])["outputs"][0]["audio"]
video.main(["revise", str(root), "改稿测试"])
assert (root / "V2/可编辑工程/film.html").exists()

assert (root / "V2/可编辑工程/assets/movie.mp4").read_bytes() == b"source"

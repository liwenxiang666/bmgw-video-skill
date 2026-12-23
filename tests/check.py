from pathlib import Path
import sys, tempfile, os

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/bmgw-video/scripts")
)
import video, tutorial

assert video.route("产品宣传片") == "产品宣传"
assert video.route("操作演示") == "教学演示"
assert video.route("只分析教学视频") == "分析"
assert video.route("上一版音乐太多") == "续改"
with tempfile.TemporaryDirectory() as d:
    old = Path.cwd()
    os.chdir(d)
    try:
        Path("资料.txt").write_text("test")
        req = [
            dict(title=n, brief="教学视频", assets=["资料.txt"]) for n in ("一", "二")
        ]
        video.save(Path("batch.json"), req)
        a = video.main(["create", "batch.json"])
        assert a == video.main(["create", "batch.json"]) and len(set(a)) == 2
        assert video.main(["gap", a[0], "补结果"])["stage"] == "待补充素材"
        assert video.main(["resume", a[0]])["missing"] == "补结果"
        for title in ("../逃逸", "CON", "a:b", ""):
            try:
                video.create(dict(req[0], title=title))
            except ValueError:
                pass
            else:
                raise AssertionError(title)
    finally:
        os.chdir(old)

import voice_profiles

preset = voice_profiles.profile({"id": "z2", "version": 1})
key = preset.pop("sha")
assert key == voice_profiles.digest(preset)

from loudness import measurement

assert (
    measurement('prefix\n{ "input_i":"-12.4", "input_tp":"-2.0"}\nsize=1KiB {end}')[
        "input_tp"
    ]
    == "-2.0"
)

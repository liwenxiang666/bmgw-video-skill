from pathlib import Path
import sys

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/bmgw-video/scripts")
)
import voice_workflow

r = voice_workflow.render(
    {
        "voice": {"id": "z2", "version": 1},
        "text": "打开首页，点击右上角的添加按钮。输入名称，再点保存。回到列表，就能看到刚刚添加的记录。",
    },
    Path.cwd() / "test.wav",
)
assert r["duration"] > 3

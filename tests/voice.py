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

# Use the actual delivery gate after synthesis, including the source receipt.
import voice_profiles
import json

receipt = json.loads(Path(r["record"]).read_text())
voice_profiles.check_single_take(receipt, {"at": 5.8})
voice_profiles.active(
    Path.cwd(),
    [{"clips": [{"src": "test.wav", "at": 5.8}]}],
    {"id": "z2", "version": 1},
    True,
)

# A fresh machine must be able to validate an archived take, including its dry WAV.
from unittest.mock import patch
import tempfile, shutil

with tempfile.TemporaryDirectory() as d:
    project = Path(d) / "source"
    edit = project / "V1/可编辑工程"
    edit.mkdir(parents=True)
    for name in ("test.wav", "test.voice.json"):
        shutil.copyfile(name, edit / name)
    voice_profiles.archive_take(project, edit / "test.wav")
    moved = Path(d) / "destination"
    shutil.copytree(project, moved)
    with patch.object(voice_profiles, "STORE", Path(d) / "empty"):
        assert (
            voice_profiles.active(
                moved / "V1/可编辑工程",
                [{"clips": [{"src": "test.wav", "at": 5.8}]}],
                {"id": "z2", "version": 1},
                True,
            )["id"]
            == "z2"
        )

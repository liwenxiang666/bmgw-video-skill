"""Exercise real whole-script routing without touching the installed voice profile."""

from pathlib import Path
from unittest.mock import patch
import tempfile, sys

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/bmgw-video/scripts")
)
import voice_workflow as wf
import acceleration as a

with (
    tempfile.TemporaryDirectory() as directory,
    patch.object(a, "STATE", Path(directory)),
    patch.object(wf, "checked", return_value=None),
    patch.object(a.vp, "STORE", Path(directory)),
):
    args = (
        a.vp.profile({"id": "z2"}),
        [dict(text="测试整稿。")],
        Path(directory) / "take.wav",
    )
    with (
        patch.object(a, "select", return_value={"status": "pending"}),
        patch.object(wf, "_assemble", return_value={}) as render,
    ):
        wf.assemble(*args)
        assert not render.call_args.kwargs.get("config")
    with (
        patch.object(
            a,
            "select",
            return_value={
                "status": "approved",
                "candidate": dict(device="mps"),
                "fingerprint": "fake",
            },
        ),
        patch.object(wf, "_assemble", side_effect=[RuntimeError("oom"), {}]) as render,
    ):
        wf.assemble(*args)
        assert (
            render.call_count == 2
            and render.call_args_list[0].kwargs["config"]["device"] == "mps"
        )
        assert (
            not render.call_args.kwargs.get("config") and a.read()["status"] == "failed"
        )
    j = wf.voice_request(args[0], args[1][0]["text"], 0)
    assert wf.raw(j) != wf.raw(dict(j, acceleration=a.CPU))

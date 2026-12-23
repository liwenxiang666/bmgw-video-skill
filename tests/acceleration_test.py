"""All writes, including simulated user approvals, are confined to temporary stores."""

import sys, unittest, tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/bmgw-video/scripts")
)
import acceleration as a, setup_runtime as setup


class Acceleration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.enterContext(patch.object(a, "STATE", self.path))
        self.enterContext(patch.object(a.vp, "STORE", self.path))
        self.enterContext(patch.object(a.vp, "QWEN", self.path / "envs"))
        self.device = {
            "system": "Linux",
            "gpu": [{"id": "8086:4908", "driver": "i915"}],
            "nvidia": "",
            "cores": 12,
        }
        self.enterContext(patch.object(a, "hardware", return_value=self.device))
        self.key = a.runtime_key(self.device)

    def test_compatible_packages(self):
        h = self.device
        self.assertEqual(a.packages(h), [])
        for driver, ram, cap, expected in [
            (559, 12000, 8.0, []),
            (565, 11000, 8.0, ["cu126"]),
            (580, 16000, 12, ["cu128"]),
            (580, 8192, 8.6, []),
        ]:
            self.assertEqual(
                a.packages(dict(h, nvidia=f"GPU, {driver}.73, {ram}, {cap}")), expected
            )
        self.assertEqual(
            a.packages(dict(h, system="Windows", gpu=["Intel Arc A770"])), ["xpu"]
        )
        self.assertEqual(a.packages(dict(h, system="Darwin", gpu=["Metal"])), [])
        self.assertEqual(a.choose_cpu(6), [4, 6, 10])

    def test_probe(self):
        path = a.interpreter("env")
        path.parent.mkdir(parents=True)
        path.touch()
        with patch.object(
            a.subprocess,
            "check_output",
            return_value='[{"device":"cuda:0","freeGiB":4},{"device":"cuda:1","freeGiB":12}]',
        ):
            configs, issues = a.probe(self.device)
        self.assertEqual(configs, [dict(device="cuda:1", runtime="env")])
        self.assertEqual(len(issues), 1)

    def test_isolated_install(self):
        with (
            patch.object(setup, "base_voice"),
            patch.object(setup, "ROOT", self.path),
            patch.object(setup, "Q", self.path / "q"),
            patch.object(a, "packages", return_value=["cu128"]),
            patch.object(setup.shutil, "disk_usage", return_value=MagicMock(free=0)),
            patch.object(setup, "env") as env,
        ):
            setup.voice()
            env.assert_not_called()
            with (
                patch.object(
                    setup.shutil, "disk_usage", return_value=MagicMock(free=40 * 2**30)
                ),
                patch.object(setup, "pip") as pip,
                patch.object(setup, "run"),
            ):
                (self.path / "q/gpu-cu128").mkdir(parents=True)
                setup.voice()
                env.assert_not_called()
                setup.voice(retry=True)
                self.assertEqual(
                    pip.call_args_list[0].args[-1],
                    "https://download.pytorch.org/whl/cu128",
                )
                self.assertTrue((self.path / "q/gpu-cu128/ready").exists())

    def pending(self):
        cfg = dict(a.CPU, threads=6)

        def sample(name, seconds):
            f = self.path / name
            f.write_bytes(name.encode())
            return dict(
                path=str(f),
                sha=a.vp.sha(f),
                seconds=seconds,
                script="同稿",
                f0=231,
                centroid=500,
                duration=3,
                pauses=[240],
            )

        ref = sample("original", 50)
        other = sample("candidate", 40)
        return a.save(
            dict(
                fingerprint=self.key,
                status="pending",
                original=ref,
                sample=other,
                candidate=cfg,
                token=a.vp.digest([self.key, cfg, ref["sha"], other["sha"]]),
            )
        )

    def test_quality(self):
        row = self.pending()
        for field, value in [
            ("f0", 280),
            ("duration", 4),
            ("centroid", 650),
            ("seconds", 47),
            ("script", "其他"),
            ("pauses", [480]),
        ]:
            self.assertFalse(
                a.candidate_ok(row["original"], dict(row["sample"], **{field: value}))
            )

    def test_confirmation(self):
        pending = self.pending()
        self.assertEqual(a.select()["status"], "pending")
        with self.assertRaises(ValueError):
            a.confirm("wrong")
        self.assertEqual(a.confirm(pending["token"])["status"], "approved")
        self.assertEqual(a.select()["status"], "approved")
        with patch.object(a, "calibrate", return_value={"status": "new"}):
            self.device.update(cores=8)
            self.assertEqual(a.select()["status"], "new")
        a.command(["accel-reset"])
        self.assertEqual(a.select()["status"], "disabled")

    def test_modified(self):
        pending = self.pending()
        Path(pending["sample"]["path"]).write_bytes(b"changed")
        with self.assertRaises(ValueError):
            a.confirm(pending["token"])
        self.device.update(cores=16)
        with self.assertRaises(ValueError):
            a.confirm(pending["token"])

    def test_calibration_error(self):
        with patch.object(
            a, "calibrate", side_effect=RuntimeError("out of memory")
        ) as trial:
            self.assertEqual(a.select()["status"], "failed")
            self.assertEqual(a.select()["status"], "failed")
            trial.assert_called_once()

    def test_gpu_first(self):
        m = MagicMock()
        m.voice_request.return_value = {"text": "same"}
        m.raw.return_value = self.path
        a.vp.write(self.path / "run.json", {"inference": 12})
        with (
            patch.dict(sys.modules, voice_workflow=m),
            patch.object(
                a,
                "probe",
                return_value=([dict(device="mps", threads=2, runtime="env")], []),
            ),
            patch.object(a, "compare_sample", return_value=dict(seconds=50, sha="x")),
            patch.object(a, "candidate_ok", return_value=True),
        ):
            row = a.calibrate(self.device, self.key)
            self.assertEqual(row["status"], "pending")
            self.assertEqual(row["candidate"]["device"], "mps")


if __name__ == "__main__":
    unittest.main()

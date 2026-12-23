"""Offline regressions. Uses only temporary synthetic footage/receipts."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
K = HERE.parent / "skills/bmgw-video/scripts"
sys.path.insert(0, str(K))
import video
import tutorial
import voice_profiles as vp
import work_files as wf


class Regression(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "作品"
        self.f = self.root / "V1/可编辑工程"
        self.f.mkdir(parents=True)

    def test_film_diagnostics(self):
        import io
        import video_works

        diagnostic = '✗ clip "entry-home-message" at 1.6s: undefined opacity'
        for payload, expected in [
            (json.dumps({"lines": ["private", diagnostic]}).encode(), True),
            (b"private", False),
            (b'{"lines":null}', False),
        ]:
            error = subprocess.CalledProcessError(1, ["node"], output=payload)
            with (
                patch.object(subprocess, "check_output", side_effect=error),
                patch("sys.stderr", new_callable=io.StringIO) as log,
            ):
                with self.assertRaises(subprocess.CalledProcessError):
                    video_works.kernel("look")
                self.assertEqual(diagnostic in log.getvalue(), expected)
                self.assertNotIn("private", log.getvalue())

    def test_intents(self):
        cases = json.loads((HERE / "intents.json").read_text(encoding="utf8"))
        for expected, requests in cases.items():
            for text in requests:
                with self.subTest(text=text):
                    self.assertEqual(video.route(text), expected)
                    if expected == "分析":
                        with self.assertRaisesRegex(ValueError, "仅分析"):
                            video.create(
                                dict(
                                    title="只读", brief=text, assets=[], kind="教学演示"
                                )
                            )
        print(sum(map(len, cases.values())), "route cases")
        with self.assertRaisesRegex(ValueError, "仅分析"):
            video.create(
                dict(
                    title="不要生成", brief="只评审教学视频", assets=[], kind="教学演示"
                )
            )

    def test_cli(self):
        def run(*args, script="video.py"):
            return subprocess.run(
                [sys.executable, "-X", "utf8", K / script, *args],
                capture_output=True,
                encoding="utf8",
                cwd=self.root,
            )

        self.assertIn("portable", run("--help").stdout)
        self.assertIn("需求.json", run("create", "--help").stdout)
        for script in ["tutorial.py", "promo.py"]:
            self.assertEqual(run("--help", script=script).returncode, 0)
            self.assertEqual(
                run("--version", script=script).stdout.strip(), video.commands.VERSION
            )
            self.assertEqual(
                json.loads(run(script=script).stderr)["error"]["code"], "USAGE"
            )
        self.assertEqual(run("--version").stdout.strip(), video.commands.VERSION)
        self.assertEqual(json.loads(run("route", "继续制作").stdout), "续改")
        for args, code in [
            ([], "USAGE"),
            (["unknown"], "USAGE"),
            (["route"], "USAGE"),
            (["produce", ".", "nan"], "USAGE"),
            (["accel-batch"], "USAGE"),
            (["show", "no"], "NOT_FOUND"),
            (["verify", "."], "NOT_FOUND"),
        ]:
            res = run(*args)
            self.assertNotEqual(res.returncode, 0)
            self.assertFalse(res.stdout)
            self.assertEqual(json.loads(res.stderr)["error"]["code"], code)

    def test_copy(self):
        for name in (
            "movie.mp4",
            "assets/movie.mp4",
            "assets/sub/movie.mp4",
            ".openfilm/cache/test",
        ):
            p = self.f / name
            p.parent.mkdir(exist_ok=True, parents=True)
            p.write_text(name)
        target = self.root / "V2/可编辑工程"
        with (
            patch.object(shutil, "copytree", side_effect=OSError("disk full")),
            self.assertRaises(OSError),
        ):
            wf.copy_edit(self.f, target)
        self.assertFalse(target.exists())
        wf.copy_edit(self.f, target)
        self.assertFalse((target / "movie.mp4").exists())
        self.assertFalse((target / ".openfilm").exists())
        for name in ("assets/movie.mp4", "assets/sub/movie.mp4"):
            self.assertEqual((target / name).read_text(), name)
        with self.assertRaises(FileExistsError):
            wf.copy_edit(self.f, target)

    def test_device(self):
        for kind, names in {
            "phone": ["hero-phone"],
            "instrument": ["instrument"],
            "desktop": ["instrument"],
            "both": ["instrument", "hero-phone"],
        }.items():
            spec = dict(
                device=kind,
                project="宝妈来客",
                aspect="9:16",
                subject="使用",
                action="操作",
                steps=[dict(label="演示", start=5.667, end=8)],
            )
            f = self.f / kind
            tutorial.build(f, spec)
            title = (f / "teaching/title.html").read_text()
            for asset in ("instrument", "hero-phone"):
                self.assertEqual("assets/" + asset + ".png" in title, asset in names)
            self.assertEqual(tutorial.title_assets(spec), names)
        self.assertEqual(tutorial.title_assets({}), ["instrument", "hero-phone"])
        self.assertEqual(tutorial.title_assets({"desktop": True}), ["instrument"])
        with self.assertRaises(ValueError):
            tutorial.title_assets({"device": "other"})

    def test_archive(self):
        # Test the same voice gate before and after migration without downloading a model.
        wav = self.f / "test.wav"
        wav.write_bytes(b"rendered")
        text = "完整讲稿"
        run = dict(request=dict(text=text))
        row = dict(
            engine="qwen",
            role=vp.profile({"id": "z2"}),
            sha=vp.sha(wav),
            script=[dict(text=text)],
            segments=[dict(text=text, run=run, coverage=1)],
            duration=3,
        )
        with patch.object(vp, "STORE", self.root.parent / "old"):
            raw = vp.STORE / "raw" / vp.digest(run["request"])
            raw.mkdir(parents=True)
            (raw / "dry.wav").write_bytes(b"dry")
            run["sha"] = vp.sha(raw / "dry.wav")
            vp.write(raw / "run.json", run)
            vp.register_take(row)
            vp.write(wav.with_suffix(".voice.json"), row)
            self.assertEqual(vp.archive_take(self.root, wav), vp.digest(row))
        new = self.root.parent / "moved"
        shutil.copytree(self.root, new)
        folder = new / "V1/可编辑工程"
        proof = vp.proof_path(new, row)
        clip = {"src": "test.wav"}

        def check():
            return vp.active(
                folder, [{"clips": [clip]}], {"id": "z2", "version": 1}, True
            )

        with patch.object(vp, "STORE", self.root.parent / "empty"):
            self.assertEqual(check()["id"], "z2")
            for name in ["dry.wav", "run.json", "master.json", "receipt.json"]:
                path = proof / name
                orig = path.read_bytes()
                path.write_bytes(b"{}")
                with self.assertRaises(ValueError):
                    check()
                path.write_bytes(orig)
            clip["speed"] = 1.1
            with self.assertRaises(ValueError):
                check()
            self.assertFalse(vp.STORE.exists())

    def test_interrupted_delivery(self):
        w = dict(
            title=self.root.name,
            versions=[],
            requirements={"narration": False},
            stage="逐镜复核",
        )
        v = self.f.parent
        movie = self.f / "movie.mp4"
        movie.write_bytes(b"fake")
        cover = self.root / "test.jpg"
        cover.write_bytes(b"image")
        video.save(v / "验收记录.json", dict(files={"movie.mp4": video.digest(movie)}))

        def save(p, obj):
            if p.name == "作品信息.json":
                raise OSError("disk full")
            video.save(p, obj)

        with self.assertRaises(OSError):
            wf.commit_delivery(self.root, w, v, movie, dict(approved=True), cover, save)
        self.assertTrue(movie.is_file())
        self.assertFalse((self.root / "作品信息.json").exists())


if __name__ == "__main__":
    unittest.main()

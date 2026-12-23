"""Local maintainer check against a separately supplied studio checkout."""

from pathlib import Path
import sys, hashlib

src = Path(sys.argv[1]) / "design-studio"
dst = Path(__file__).resolve().parents[1] / "skills/bmgw-video/scripts"
changed = []
for shared in ["acceleration.py", "voice_synth.py", "loudness.py"]:
    if (src / shared).read_bytes() != (dst / shared).read_bytes():
        changed.append(shared)
for p in [
    "teaching/brand",
    "teaching/parts",
    "promo/motion.js",
    "promo/catalog.json",
    "z2/stats.json",
    "render-policy.mjs",
]:
    path = Path("tools/video") / p

    def files(base):
        f = base / path
        return {
            i.relative_to(base): hashlib.sha256(i.read_bytes()).hexdigest()
            for i in (f.rglob("*") if f.is_dir() else [f])
            if i.is_file()
        }

    if files(src) != files(dst):
        changed.append(p)
for name, expected in (
    __import__("json")
    .loads(Path(__file__).with_name("baseline.json").read_text())
    .items()
):
    if hashlib.sha256((src / name).read_bytes()).hexdigest() != expected:
        changed.append(name)
if changed:
    sys.exit("需人工同步并复测 " + ", ".join(changed))
print("模板和上游规则基线一致")

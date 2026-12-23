"""Prepare a short real source interval for repeatable offline Film scrubbing."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile


def build(source, folder, start, duration, play):
    if not (0 <= start and 0 < duration <= 2 and 0 < play <= 8):
        raise ValueError("仅用于两秒内的真实短镜头，请检查时间参数")
    if folder.exists():
        raise FileExistsError(folder)
    count = round(duration * 30)
    if not count:
        raise ValueError("至少需要一帧")
    with tempfile.TemporaryDirectory(dir=folder.parent) as temp:
        parent = Path(temp)
        frames = parent / "frames"
        frames.mkdir()
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-threads",
                "3",
                "-ss",
                str(start),
                "-i",
                source.resolve(),
                "-vf",
                "fps=30",
                "-frames:v",
                str(count),
                "-q:v",
                "2",
                "-start_number",
                "0",
                frames / "%d.jpg",
            ],
            check=True,
        )
        if len(list(frames.glob("*.jpg"))) != count:
            raise ValueError("源素材不足，请核对镜头范围")
        (parent / "index.html").write_text(
            """<!doctype html><meta charset="utf-8">
<style>*{margin:0}img{display:block;width:100vw;height:100vh;object-fit:contain}</style>
<body><script>
const frames=Array.from({length:COUNT},(_,i)=>{const el=new Image();el.src='frames/'+i+'.jpg';return el})
window.film={ready:Promise.all(frames.map(f=>f.decode())),frame(t){
 const i=Math.min(frames.length-1,Math.max(0,Math.floor(t*frames.length/SECONDS)))
 document.body.replaceChildren(frames[i])
}}
</script></body>""".replace("COUNT", str(count)).replace("SECONDS", str(play))
        )
        (parent / "source.json").write_text(
            json.dumps(
                dict(
                    source=source.name,
                    start=start,
                    duration=duration,
                    play=play,
                    count=count,
                ),
                ensure_ascii=False,
            )
        )
        parent.rename(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("folder", type=Path)
    for key in ["start", "duration", "play"]:
        parser.add_argument(key, type=float)
    build(**vars(parser.parse_args()))

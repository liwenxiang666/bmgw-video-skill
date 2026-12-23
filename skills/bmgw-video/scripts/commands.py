"""Public command syntax. Successful command payloads stay backward compatible."""

import json
import math
import subprocess
import sys

VERSION = "0.1.0-rc.4"
# Syntax, required arguments, maximum arguments (None for timestamps).
COMMANDS = {
    "route": ("需求", 1, 1),
    "doctor": ("", 0, 0),
    "create": ("需求.json", 1, 1),
    "show": ("作品目录", 1, 1),
    "resume": ("作品目录", 1, 1),
    "gap": ("作品目录 缺口说明", 2, 2),
    "revise": ("作品目录 修改要求", 2, 2),
    "voice": ("作品目录 稿.json [文件.wav]", 2, 3),
    "portable": ("作品目录", 1, 1),
    "sample": ("作品目录 [关键秒数 ...]", 1, None),
    "confirm": ("作品目录 短样SHA256", 2, 2),
    "produce": ("作品目录 [关键秒数 ...]", 1, None),
    "verify": ("作品目录", 1, 1),
    "deliver": ("作品目录 复核.json", 2, 2),
    "accel-info": ("", 0, 0),
    "accel-reset": ("", 0, 0),
    "accel-calibrate": ("", 0, 0),
    "accel-confirm": ("TOKEN", 1, 1),
    "accel-batch": ("讲稿数组.json", 1, 1),
}


class Usage(ValueError):
    pass


def syntax(op):
    return f"video.py {op} {COMMANDS[op][0]}".strip()


def parse(argv):
    if not argv:
        raise Usage("请用 video.py --help 查看命令")
    op, *args = argv
    if op not in COMMANDS:
        raise Usage("未知命令，请用 video.py --help 查看命令")
    _, low, high = COMMANDS[op]
    if (
        len(args) < low
        or (high is not None and len(args) > high)
        or any(not a.strip() for a in args)
    ):
        raise Usage("用法 " + syntax(op))
    if high is None:
        try:
            if any(not math.isfinite(float(t)) or float(t) < 0 for t in args[1:]):
                raise ValueError
        except ValueError:
            raise Usage("关键秒数应为有限非负数") from None
    return op, args


def cli(main, argv):
    if len(argv) == 2 and argv[0] in COMMANDS and argv[1] in ("-h", "--help"):
        print(syntax(argv[0]))
        return 0

    if argv in (["-h"], ["--help"], ["help"]):
        print(
            "bmgw-video "
            + VERSION
            + "  (--version)\n"
            + "\n".join(map(syntax, COMMANDS))
        )
        return 0
    if argv == ["--version"]:
        print(VERSION)
        return 0
    return execute(main, argv)


def execute(main, argv):
    from work_files import IncompleteDelivery

    try:
        result = main(argv)
        if result is not None:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        if isinstance(exc, Usage):
            code, status = "USAGE", 2
        elif isinstance(exc, IncompleteDelivery):
            code, status = "DELIVERY_INCOMPLETE", 3
        elif isinstance(exc, FileNotFoundError):
            code, status = "NOT_FOUND", 3
        elif isinstance(exc, TimeoutError):
            code, status = "BUSY", 4
        elif isinstance(
            exc, (ValueError, KeyError, TypeError, IndexError, AttributeError)
        ):
            code, status = "INVALID_INPUT", 2
        elif isinstance(exc, OSError):
            code, status = "IO_ERROR", 4
        elif isinstance(exc, subprocess.SubprocessError):
            code, status = "TOOL_FAILED", 5
        else:
            code, status = "INTERNAL", 1
        message = (
            str(exc) if code != "TOOL_FAILED" else "外部工具未完成，请检查上方日志"
        )
        print(
            json.dumps(
                {"ok": False, "error": {"code": code, "message": message}},
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return status

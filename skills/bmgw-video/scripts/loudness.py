"""Read loudnorm JSON even if FFmpeg prints progress or muxer logs after it."""

import json
import re


def measurement(log):
    for m in reversed(list(re.finditer(r'\{\s*"input_i"\s*:', log))):
        try:
            result, _ = json.JSONDecoder().raw_decode(log, m.start())
            if "input_tp" in result:
                return result
        except json.JSONDecodeError:
            continue
    raise ValueError("FFmpeg 没有输出有效的响度记录")

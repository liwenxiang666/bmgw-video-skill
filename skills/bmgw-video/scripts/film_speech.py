from runtime import ROOT

"""Local Mandarin text normalization, sentence-level disambiguation and VITS tokenization."""

import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import cn2an
import jieba
import numpy as np
from g2pM import G2pM
from pypinyin import phrases_dict
from pypinyin.contrib.tone_convert import to_tone3
from pypinyin.style.bopomofo import BopomofoConverter

DIGITS = str.maketrans("0123456789", "零一二三四五六七八九")
LETTERS = dict(
    zip(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        "诶 比 西 迪 伊 艾弗 吉 艾尺 艾 杰 开 艾勒 艾姆 恩 欧 批 丘 阿尔 艾斯 提 优 维 达不溜 艾克斯 歪 贼德".split(),
    )
)
# Short domain-specific readings take precedence over the general phrase dictionary.
# Use pinyin rather than changing Chinese characters or feeding homophones to the model.
EXCEPTIONS = {
    "还款": "huan2 kuan3",
    "还贷": "huan2 dai4",
    "还钱": "huan2 qian2",
    "长按": "chang2 an4",
    "长图": "chang2 tu2",
    "弹窗": "tan2 chuang1",
    "弹出": "tan2 chu1",
    "弹框": "tan2 kuang1",
    "弹层": "tan2 ceng2",
    "切换": "qie1 huan4",
    "重试": "chong2 shi4",
    "重置": "chong2 zhi4",
    "重启": "chong2 qi3",
    "调高": "tiao2 gao1",
    "调低": "tiao2 di1",
    "店长": "dian4 zhang3",
    "行号": "hang2 hao4",
    "乐曲": "yue4 qu3",
    "选填": "xuan3 tian2",
    "扫码": "sao3 ma3",
    "编号": "bian1 hao4",
}
UNITS = {
    "kg": "千克",
    "km": "千米",
    "cm": "厘米",
    "mm": "毫米",
    "ml": "毫升",
    "mg": "毫克",
    "GB": "吉字节",
    "MB": "兆字节",
    "Hz": "赫兹",
    "kWh": "千瓦时",
    "°C": "摄氏度",
}


def number(n):
    if len(n.split(".")[0]) > 15:
        return n.translate(DIGITS).replace(".", "点")
    return cn2an.an2cn(n)


def clock(m):
    hour, minute, second = m.groups()

    def part(n, unit):
        return ("零" if n[0] == "0" else "") + number(str(int(n))) + unit

    result = number(str(int(hour))) + "点"
    if minute != "00":
        result += part(minute, "分")
    if second and second != "00":
        result += part(second, "秒")
    return result


def spoken_text(text):
    t = unicodedata.normalize("NFKC", text)
    t = re.sub(r'[“”‘’「」『』【】《》〈〉\[\]"\'()]', "", t)
    t = re.sub(
        r"(?<!\d)(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)",
        lambda m: (
            m[1].translate(DIGITS)
            + "年"
            + number(str(int(m[2])))
            + "月"
            + number(str(int(m[3])))
            + "日"
        ),
        t,
    )
    t = re.sub(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?(?!\d)", clock, t)
    t = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", t)
    t = re.sub(
        r"(编号|验证码|序列号|手机号|账号|工号|订单号|卡号|密码|单号|电话)([为是: ]*)([a-zA-Z0-9-]+)",
        lambda m: m[1] + m[2] + m[3].translate(DIGITS),
        t,
    )
    t = re.sub(
        r"(?<!\d)\d{4}(?=年)|(?<!\d)1[3-9]\d{9}(?!\d)|(?<=[A-Za-z])\d+|\d+(?=[A-Za-z]\d)",
        lambda m: m[0].translate(DIGITS),
        t,
    )
    t = re.sub(
        r"¥\s*(\d+(?:\.\d+)?)",
        lambda m: number(m[1]) + ("" if t[m.end() :].startswith("元") else "元"),
        t,
    )
    t = re.sub(
        r"(-?\d+(?:\.\d+)?)\s*%",
        lambda m: (
            ("负" if m[1].startswith("-") else "") + "百分之" + number(m[1].lstrip("-"))
        ),
        t,
    )
    t = re.sub(
        r"(?<=\d)\s*(" + "|".join(UNITS) + r")(?![a-zA-Z])", lambda m: UNITS[m[1]], t
    )
    t = t.replace("°C", "摄氏度")
    t = re.sub(r"(?<=\d)[~至-](?=\d)", "到", t)
    t = re.sub(r"(?<!\d)-(\d+)", r"负\1", t)
    t = re.sub(
        r"\d+(?:\.\d+)?",
        lambda m: (
            m[0].translate(DIGITS)
            if m[0].startswith("0") and "." not in m[0]
            else number(m[0])
        ),
        t,
    )
    t = re.sub("[a-zA-Z]", lambda m: LETTERS[m[0].upper()], t)
    t = t.translate(
        str.maketrans(
            {
                "+": "加",
                "=": "等于",
                "×": "乘",
                "÷": "除以",
                "&": "和",
                "/": "斜杠",
                "?": "？",
                "!": "！",
                ".": "。",
            }
        )
    )
    t = re.sub(r"[,、:;\n\r\t—…-]+", "，", t)
    t = re.sub(r"\s+", "", t).strip("，")
    if re.search(r"[^一-鿿，。！？]", t):
        bad = re.search(r"[^一-鿿，。！？]", t)[0]
        raise ValueError(f"无法朗读「{bad}」，请在纠正读音中填写读法")
    if not re.search("[一-鿿]", t):
        raise ValueError("请填写有效的配音文字")
    return t


@lru_cache(maxsize=1)
def context_model():
    return G2pM()


def syllables(text):
    # Prevent accidental matches spanning two words (e.g. 里的 | 确定).
    ends = {end for _, _, end in jieba.tokenize(text)}
    predictions = context_model()(text)
    result = []
    pos = 0
    while pos < len(text):
        for n in range(min(8, len(text) - pos), 1, -1):
            word = text[pos : pos + n]
            if word in EXCEPTIONS:
                result.extend(EXCEPTIONS[word].split())
                break
            if pos + n not in ends:
                continue
            phrase = phrases_dict.phrases_dict.get(word)
            if phrase and len(phrase) == n:
                result.extend(
                    to_tone3(q[0], neutral_tone_with_five=True) for q in phrase
                )
                break
        else:
            n = 1
            result.append(predictions[pos])
        pos += n
    for i, char in enumerate(text):
        if char == "诶":
            result[i] = "ei1"
        if char == "行" and re.search(
            r"(?:每|第[一二三四五六七八九十百零]+)$", text[:i]
        ):
            result[i] = "hang2"
    return result


@lru_cache(maxsize=1)
def recognizer():
    import sherpa_onnx as so

    folder = ROOT / "studio-film/sherpa-onnx-paraformer-zh-small-2024-03-09"
    if (
        not (folder / "model.int8.onnx").exists()
        or not (folder / "tokens.txt").exists()
    ):
        return None
    return so.OfflineRecognizer.from_paraformer(
        paraformer=str(folder / "model.int8.onnx"),
        tokens=str(folder / "tokens.txt"),
        num_threads=3,
    )


def transcribe(path):
    path = Path(path).resolve()
    return _transcribe(path, path.stat().st_mtime_ns)


@lru_cache(maxsize=128)
def _transcribe(path, modified):
    """Transcribe the isolated narration, before music and original sound are mixed."""
    import wave

    model = recognizer()
    if model is None:
        return None
    with wave.open(str(path)) as f:
        stream = model.create_stream()
        stream.accept_waveform(
            f.getframerate(),
            np.frombuffer(f.readframes(f.getnframes()), "<i2").astype("float32")
            / 32768,
        )
        model.decode_stream(stream)
        return stream.result.text


def needs_review(text, heard):
    """Flag possible omissions. ASR cannot certify the tone of a homophone."""

    def sounds(s):
        return [p.rstrip("12345") for p in syllables(s) if p not in "，。！？"]

    if not heard.strip():
        return True
    try:
        expected = sounds(spoken_text(text))
        actual = sounds(spoken_text(heard))
    except ValueError:
        return True
    return expected != actual

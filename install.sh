#!/usr/bin/env bash
set -eu
launch="$PWD"
cd "$(dirname "$0")"
case "$(uname -sm)" in
  'Linux x86_64') . /etc/os-release
    case "$ID:$VERSION_ID" in ubuntu:22.04|ubuntu:24.04|deepin:25) ;; *) echo "Requires Ubuntu 22.04/24.04 or Deepin 25 x64";exit 1;; esac
    arch=linux-64; hash=73ffc9f5294c552c6abf3c647a014e3076a19e6dccd01286302e923a1cba9d1d;;
  'Darwin arm64') test "$(sw_vers -productVersion|cut -d. -f1)" -ge 14 || { echo "Requires macOS 14+"; exit 1; }
    arch=osx-arm64; hash=488515013ecdeb3756bb81439a58d612866abecd0b3f3bbbc69de5e31a04efff;;
  *) echo "Unsupported platform";exit 1;;
esac
export BMGW_HOME="${BMGW_HOME:-$HOME/.bmgw-video}" PYTHONUTF8=1
d="$BMGW_HOME"
if [ -n "${BMGW_LOCAL_WORK:-}" ]; then
  case "$BMGW_LOCAL_WORK" in /*) ;; *) export BMGW_LOCAL_WORK="$launch/$BMGW_LOCAL_WORK";; esac
  export BMGW_HOME="$BMGW_LOCAL_WORK/.bmgw-video"
  d="$BMGW_HOME"
elif ! mkdir -p "$d" "$HOME/宝妈港湾视频剪辑" "$HOME/.agents/skills" || ! probe=$(mktemp "$HOME/.agents/skills/.bmgw-write-XXXXXXXX"); then
  export BMGW_LOCAL_WORK="${BMGW_WORKSPACE:-$launch/宝妈港湾视频剪辑}"
  export BMGW_HOME="$BMGW_LOCAL_WORK/.bmgw-video"
  d="$BMGW_HOME"
  echo "全局目录不可写，改用独立剪辑目录 $BMGW_LOCAL_WORK"
else
  rm "$probe"
fi
# Respect existing proxy settings for libcurl and conda package downloads.
if [ -n "${HTTPS_PROXY:-}" ] && [ -z "${https_proxy:-}" ]; then export https_proxy="$HTTPS_PROXY"; fi
export MAMBA_REMOTE_MAX_RETRIES="${MAMBA_REMOTE_MAX_RETRIES:-5}"
mkdir -p "$d"
df -h "$d"
if [ ! -x "$d/micromamba" ]; then
 curl -fsSL --retry 3 "https://github.com/mamba-org/micromamba-releases/releases/download/2.10.0-1/micromamba-$arch" -o "$d/mm.tmp"
 echo "$hash  $d/mm.tmp" | shasum -a 256 -c -
 chmod +x "$d/mm.tmp"; mv "$d/mm.tmp" "$d/micromamba"
fi
op=create; if [ -x "$d/base/bin/python" ]; then op=install; fi
"$d/micromamba" "$op" -y -r "$d/mamba" -p "$d/base" --override-channels -c conda-forge python=3.12 nodejs=22 ffmpeg poppler filelock pip
"$d/base/bin/python" skills/bmgw-video/scripts/setup_runtime.py

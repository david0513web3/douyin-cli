#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""douyin — 抖音命令行工具（Hermes / Codex 共用）

子命令:
  douyin doctor                     环境自检
  douyin id <url|id>                从分享链接提取 aweme_id / 用户 ID
  douyin info <url|id> [--json]     视频信息（标题/作者/点赞/评论/时长/地址）
  douyin text <url|id>              只取文案（标题 + 描述）
  douyin download <url|id> [-o DIR] 下载视频（默认无水印，mp4）
  douyin audio <url|id> [-o DIR]    只下音频（mp3）
  douyin creator [--show]           采集自家创作者后台数据（复用 Tutti 浏览器方案）
  douyin pipeline daily|weekly      运行本机配置的数据管线

依赖:
  yt-dlp（必需，抖音 info/download/audio）
  ffmpeg（下载合并、音频转码）
  tutti + Tutti.app（creator 子命令）
  cookies（可选，放在 ~/.douyin/cookies.txt，Netscape 格式）

说明:
  - 抖音的普通视频页需要 fresh cookies，没有 cookies 时 info/download 会明确报错。
  - creator / pipeline 走本机已登录的浏览器或 Tutti，不依赖 cookies.txt。
  - 不抓取、不上传任何账号密码；cookies 文件属于敏感数据，权限 600。
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

HOME = Path.home()
CFG_DIR = HOME / ".douyin"
COOKIES = CFG_DIR / "cookies.txt"
COLLECT = Path(os.environ.get("DOUYIN_CREATOR_SCRIPT", HOME / ".hermes/douyin/collect.py")).expanduser()
PIPELINE = Path(os.environ.get("DOUYIN_PIPELINE_SCRIPT", CFG_DIR / "pipeline/run.py")).expanduser()

UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
      "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")


def die(msg, code=1):
    print(f"✗ {msg}", file=sys.stderr)
    return code


def which(name):
    return shutil.which(name)


def follow(url, limit=4):
    """跟随短链重定向，返回最终 URL。"""
    for _ in range(limit):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                final = r.geturl()
                if final == url:
                    return final
                url = final
        except Exception:
            return url
    return url


def parse_target(s):
    """返回 (kind, value)：kind = video | user | unknown"""
    s = s.strip().strip('"\'')
    if re.fullmatch(r"\d{15,25}", s):
        return "video", s
    if "v.douyin.com" in s or "iesdouyin.com/share" in s:
        s = follow(s)
    m = re.search(r"/(?:video|note|slides)/(\d{15,25})", s)
    if m:
        return "video", m.group(1)
    m = re.search(r"[?&]modal_id=(\d{15,25})", s)
    if m:
        return "video", m.group(1)
    m = re.search(r"/user/([A-Za-z0-9_\-]{10,})", s)
    if m:
        return "user", m.group(1)
    return "unknown", s


def ytdlp_base():
    cmd = ["yt-dlp", "--no-warnings", "--no-playlist"]
    if COOKIES.exists():
        cmd += ["--cookies", str(COOKIES)]
    return cmd


def run(cmd, timeout=180):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, "", f"超时（{timeout}s）"
    except FileNotFoundError:
        return 127, "", f"找不到命令：{cmd[0]}"


def video_url(kind, value):
    return f"https://www.douyin.com/video/{value}" if kind == "video" else f"https://www.douyin.com/user/{value}"


def cmd_id(args):
    kind, value = parse_target(args.target)
    print(json.dumps({"type": kind, "id": value,
                      "url": video_url(kind, value) if kind != "unknown" else args.target},
                     ensure_ascii=False, indent=1))
    return 0


def cmd_info(args):
    kind, value = parse_target(args.target)
    if kind == "unknown":
        return die("无法从输入中识别抖音视频/用户 ID，请给完整分享链接")
    if not which("yt-dlp"):
        return die("未安装 yt-dlp：brew install yt-dlp")
    rc, out, err = run(ytdlp_base() + ["-J", video_url(kind, value)], timeout=180)
    if rc != 0:
        msg = (err or out).strip()
        if "cookies" in msg.lower():
            return die("抖音要求 fresh cookies。请把浏览器里的抖音 cookies 导出到 "
                       f"{COOKIES}（Netscape 格式，chmod 600），再重试。\n原始错误：" + msg[:300])
        return die(f"yt-dlp 失败：{msg[:400]}")
    try:
        d = json.loads(out)
    except Exception:
        return die("yt-dlp 返回的不是合法 JSON")
    if args.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
        return 0
    print(f"标题   : {d.get('title') or d.get('description') or '-'}")
    print(f"作者   : {d.get('uploader') or d.get('creator') or '-'}")
    if d.get("like_count") is not None:
        print(f"点赞   : {d.get('like_count')}")
    if d.get("comment_count") is not None:
        print(f"评论   : {d.get('comment_count')}")
    if d.get("repost_count") is not None:
        print(f"分享   : {d.get('repost_count')}")
    if d.get("duration") is not None:
        print(f"时长   : {d.get('duration')} 秒")
    if d.get("upload_date"):
        print(f"发布   : {d.get('upload_date')}")
    print(f"链接   : {d.get('webpage_url') or video_url(kind, value)}")
    return 0


def cmd_text(args):
    kind, value = parse_target(args.target)
    if kind == "unknown":
        return die("无法识别链接")
    rc, out, err = run(ytdlp_base() + ["-J", "--skip-download", video_url(kind, value)], timeout=180)
    if rc != 0:
        msg = (err or out).strip()
        if "cookies" in msg.lower():
            return die("需要 fresh cookies，见 douyin doctor 提示。\n" + msg[:300])
        return die(msg[:400])
    d = json.loads(out)
    text = "\n".join(x for x in [d.get("title"), d.get("description")] if x)
    print(text.strip() or "(无文案)")
    return 0


def do_download(args, audio=False):
    kind, value = parse_target(args.target)
    if kind != "video":
        return die("下载目前只支持视频链接")
    outdir = Path(args.out).expanduser() if args.out else (HOME / "Downloads" / "douyin")
    outdir.mkdir(parents=True, exist_ok=True)
    cmd = ytdlp_base()
    if audio:
        cmd += ["-x", "--audio-format", "mp3", "--audio-quality", "0"]
    else:
        cmd += ["-f", "bv*+ba/b", "--merge-output-format", "mp4"]
    cmd += ["-o", str(outdir / "%(uploader,creator,id)s-%(id)s.%(ext)s"), video_url(kind, value)]
    print(f"→ 下载到 {outdir}")
    rc, out, err = run(cmd, timeout=600)
    if rc != 0:
        msg = (err or out).strip()
        if "cookies" in msg.lower():
            return die("需要 fresh cookies，见 douyin doctor 提示。\n" + msg[:300])
        return die(msg[:500])
    for line in (out or "").splitlines():
        if "[download]" in line or "Destination" in line or "Merging" in line:
            print("  " + line)
    print("✓ 完成")
    return 0


def cmd_creator(args):
    if not COLLECT.exists():
        return die(f"找不到采集脚本：{COLLECT}")
    env = dict(os.environ)
    env["PATH"] = str(HOME / ".local" / "bin") + ":" + env.get("PATH", "/usr/bin:/bin")
    cmd = [sys.executable, str(COLLECT)] + (["--show"] if args.show else [])
    p = subprocess.run(cmd, env=env)
    return p.returncode


def cmd_pipeline(args):
    if not PIPELINE.exists():
        return die(f"找不到本机数据管线，请配置 DOUYIN_PIPELINE_SCRIPT：{PIPELINE}")
    env = dict(os.environ)
    env["PATH"] = str(HOME / ".local" / "bin") + ":" + env.get("PATH", "/usr/bin:/bin")
    p = subprocess.run([sys.executable, str(PIPELINE), args.mode], env=env)
    return p.returncode


F2_BIN = HOME / ".venvs" / "f2" / "bin" / "f2"


def cmd_f2(args):
    """透传到 f2（可选后端，支持主页作品/点赞/收藏等更细的模式）。"""
    if not F2_BIN.exists():
        return die("f2 未安装。可选：python3.12 -m venv ~/.venvs/f2 && "
                   "~/.venvs/f2/bin/pip install f2")
    cmd = [str(F2_BIN)] + list(args.args)
    p = subprocess.run(cmd)
    return p.returncode


def cmd_doctor(args):
    rows = []
    for name, ok, hint in [
        ("yt-dlp", bool(which("yt-dlp")), "brew install yt-dlp"),
        ("ffmpeg", bool(which("ffmpeg")), "brew install ffmpeg"),
        ("tutti", bool(which("tutti")), "安装 Tutti 桌面版（creator 子命令需要）"),
        ("f2", F2_BIN.exists(), "可选：~/.venvs/f2/bin/pip install f2"),
    ]:
        rows.append((name, ok, hint))
    print("依赖检查")
    for name, ok, hint in rows:
        print(f"  {'✓' if ok else '✗'} {name}" + ("" if ok else f"  → {hint}"))
    print("\n本机路径")
    for label, p in [("创作者采集（可选）", COLLECT), ("数据管线（可选）", PIPELINE), ("cookies", COOKIES)]:
        print(f"  {'✓' if p.exists() else '✗'} {label}: {p}")
    if COOKIES.exists():
        mode = oct(COOKIES.stat().st_mode)[-3:]
        print(f"    cookies 权限: {mode}" + ("" if mode == "600" else "（建议 chmod 600）"))
    else:
        print("\n提示：普通视频的 info/download 需要 cookies。")
        print("  用浏览器扩展（如 Get cookies.txt LOCALLY）导出 douyin.com 的 cookies，")
        print(f"  存到 {COOKIES}，然后 chmod 600 该文件。")
    return 0


def main():
    # f2 透传：直接交给 f2，避免 argparse 吞掉 --xxx 参数
    if len(sys.argv) > 1 and sys.argv[1] == "f2":
        return cmd_f2(type("_F2Args", (), {"args": sys.argv[2:]})())

    ap = argparse.ArgumentParser(prog="douyin", description="抖音命令行工具")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="环境自检").set_defaults(func=cmd_doctor)

    p = sub.add_parser("f2", help="透传到 f2（可选后端：主页作品/点赞/收藏等）")
    p.add_argument("args", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_f2)

    p = sub.add_parser("id", help="解析链接里的 ID")
    p.add_argument("target")
    p.set_defaults(func=cmd_id)

    for name, func, h in [("info", cmd_info, "视频信息"), ("text", cmd_text, "只取文案")]:
        p = sub.add_parser(name, help=h)
        p.add_argument("target")
        p.add_argument("--json", action="store_true")
        p.set_defaults(func=func)

    for name, h in [("download", "下载视频"), ("audio", "下载音频")]:
        p = sub.add_parser(name, help=h)
        p.add_argument("target")
        p.add_argument("-o", "--out", help="输出目录")
        p.set_defaults(func=(lambda a, audio=(name == "audio"): do_download(a, audio)))

    p = sub.add_parser("creator", help="采集自家创作者后台数据")
    p.add_argument("--show", action="store_true", help="只看不存档")
    p.set_defaults(func=cmd_creator)

    p = sub.add_parser("pipeline", help="跑 v6 数据管线")
    p.add_argument("mode", choices=["daily", "weekly"])
    p.set_defaults(func=cmd_pipeline)

    args = ap.parse_args()
    try:
        return args.func(args)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())

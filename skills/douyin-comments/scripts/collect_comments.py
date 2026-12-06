#!/usr/bin/env python3
"""Read comments from one public Douyin video in the user's Tutti browser."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import subprocess
import time
from urllib.parse import urlsplit


VIDEO_ID = re.compile(r"[0-9]{15,25}")
VIDEO_PATH = re.compile(r"/video/([0-9]{15,25})(?:/|$)")
PAGE_ID = re.compile(r"\bbrowser:[^\s]+:tab:[^\s]+")
PROBE = """() => ({
  host: location.hostname, protocol: location.protocol,
  path: location.pathname, title: document.title,
  gate: [...document.querySelectorAll('[role="dialog"]')].some(dialog =>
    dialog.getClientRects().length && /安全验证|扫码登录后查看|登录后查看评论/.test(dialog.innerText))
})"""
FETCH_COMMENTS = """async (input) => {
  if (location.hostname !== "www.douyin.com" ||
      location.pathname.replace(/\\/$/, "") !== "/video/" + input.id) {
    return {error: "browser_page_changed"};
  }
  const query = new URLSearchParams({
    aweme_id: input.id, cursor: input.cursor, count: "20",
    item_type: "0", version_code: "170400", language: "zh-Hans"
  });
  try {
    const response = await fetch("/aweme/v1/web/comment/list/?" + query, {
      credentials: "same-origin", signal: AbortSignal.timeout(12000)
    });
    if (!response.ok) return {http: response.status};
    const data = await response.json();
    if (data.status_code !== 0 || !Array.isArray(data.comments)) {
      return {http: response.status, status: data.status_code};
    }
    return {
      http: response.status, status: 0,
      next: data.cursor == null ? null : String(data.cursor),
      has_more: data.has_more === true || String(data.has_more) === "1",
      comments: data.comments.map(row => ({
        comment_id: row.cid == null ? "" : String(row.cid),
        text: typeof row.text === "string" ? row.text : "",
        likes: row.digg_count ?? null
      }))
    };
  } catch {
    return {error: "comment_request_unavailable"};
  }
}"""


def video_target(target):
    target = target.strip()
    if VIDEO_ID.fullmatch(target):
        return f"https://www.douyin.com/video/{target}", target
    for link in re.findall(r"https://[^\s\u3000，。；、]+", target):
        address = urlsplit(link)
        if address.netloc == "v.douyin.com" and address.path not in ("", "/"):
            return link, None
        if address.netloc in {"www.douyin.com", "douyin.com"}:
            video = VIDEO_PATH.fullmatch(address.path)
            if video:
                return f"https://www.douyin.com/video/{video[1]}", video[1]
    raise ValueError("请提供抖音视频 ID、视频链接或 v.douyin.com 分享链接。")


def browser(*arguments):
    call = subprocess.run(
        ["tutti", "browser", arguments[0], "--json", *arguments[1:]],
        capture_output=True, check=True, timeout=35, text=True,
    )
    result = json.loads(call.stdout)
    if not isinstance(result, dict) or "text" not in result:
        raise ValueError("Tutti 未返回浏览器结果。")
    return result["text"]


def evaluate(script):
    result = browser("eval", "--script", script)
    value = json.loads(result) if isinstance(result, str) else result
    if not isinstance(value, dict):
        raise ValueError("浏览器返回了无法识别的结果。")
    return value


def wait_for_video(expected):
    expires = time.monotonic() + 16
    while time.monotonic() < expires:
        try:
            page = evaluate(PROBE)
        except subprocess.CalledProcessError as error:
            if "target closed while handling command" not in (error.stdout or ""):
                raise
            time.sleep(1)
            continue
        if page.get("gate") or "安全验证" in (page.get("title") or ""):
            raise ValueError("页面要求登录或安全验证，请在浏览器内完成后再试。")
        if page.get("host") == "www.douyin.com":
            video = VIDEO_PATH.fullmatch(page.get("path", ""))
            if video and page.get("title") and page["title"] not in {"抖音", "抖音-记录美好生活"}:
                if expected and video[1] != expected:
                    raise ValueError("浏览器当前视频与请求不一致。")
                return video[1], page["title"]
        if page.get("protocol") not in {"about:", "https:"} or (
            page.get("host") and page["host"] not in {"www.douyin.com", "douyin.com", "v.douyin.com"}
        ):
            raise ValueError("页面跳转到其他站点或当前浏览器页已变更。")
        time.sleep(1)
    raise ValueError("视频页面未就绪，请先在 Tutti 中确认视频可访问。")


def collect(video_id, title, max_pages):
    cursor = "0"
    seen_cursors = {cursor}
    comments = {}
    for page in range(1, max_pages + 1):
        request = json.dumps({"id": video_id, "cursor": cursor})
        result = evaluate("async () => (" + FETCH_COMMENTS + ")(" + request + ")")
        if result.get("http") != 200 or result.get("status") != 0:
            if result.get("http") in {401, 403, 429}:
                raise ValueError(f"平台返回 HTTP {result['http']}，本次读取停止。")
            raise ValueError("评论列表未返回有效回执，请在浏览器核对该作品的可见状态。")
        for row in result["comments"]:
            if row["comment_id"] and row["text"].strip():
                comments.setdefault(row["comment_id"], row)
        more = result["has_more"]
        if not more or page == max_pages:
            break
        cursor = result.get("next")
        if not cursor or cursor in seen_cursors:
            raise ValueError("评论分页游标未前进，本次读取停止。")
        seen_cursors.add(cursor)
        time.sleep(1)
    return {
        "video_id": video_id,
        "video_url": f"https://www.douyin.com/video/{video_id}",
        "video_title": title,
        "collected_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "pages_read": page,
        "has_more": more,
        "comment_count": len(comments),
        "comments": list(comments.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", help="抖音视频链接、分享文本或数字视频 ID")
    parser.add_argument("--pages", type=int, default=1, metavar="1–30")
    parser.add_argument("--output", type=Path, required=True, help="新的本地 JSON 文件路径")
    args = parser.parse_args()
    page_id = None
    try:
        if not 1 <= args.pages <= 30:
            raise ValueError("--pages 允许 1 至 30 页。")
        if args.output.exists() or args.output.is_symlink():
            raise ValueError("输出文件已存在，请换一个本地文件名。")
        if not shutil.which("tutti"):
            raise ValueError("需要本机 Tutti 浏览器及其 CLI。也可以将可见评论导出为文本再提取问题。")
        url, expected = video_target(args.video)
        opened = browser("open", "--url", url)
        match = PAGE_ID.search(opened)
        if not match:
            raise ValueError("未取得新建浏览器标签页的标识。")
        page_id = match[0]
        video_id, title = wait_for_video(expected)
        data = collect(video_id, title, args.pages)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        print(f"读取 {data['comment_count']} 条非空评论 · {data['pages_read']} 页 · {args.output}")
        if data["has_more"]:
            print("平台仍有后续评论，结果以已读取范围为准。")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        if isinstance(error, subprocess.SubprocessError):
            error = "Tutti 请求失败或超时，请检查已打开的 Tutti 浏览器会话。"
        parser.exit(1, f"采集失败。{error}\n")
    finally:
        if page_id:
            try:
                browser("close-page", "--page-id", page_id)
            except (OSError, ValueError, subprocess.SubprocessError):
                print("请在 Tutti 中关闭本次打开的采集标签页。")


if __name__ == "__main__":
    main()

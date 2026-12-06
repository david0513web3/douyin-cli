#!/usr/bin/env python3
"""Group questions and concrete requests from locally collected Douyin comments."""

import argparse
import csv
import json
from pathlib import Path
import re
import unicodedata


QUESTION = re.compile(r"[?？]|怎么|怎样|如何|为啥|为什么|是啥|是指什么|有没有|能不能|可不可以|哪里能|在哪[儿里]?|[吗嘛呢]\s*[。！!]?$")
REQUESTS = (
    ("教程与步骤", re.compile(r"求.{0,8}(?:教程|步骤|流程|教学)|(?:请|麻烦).{0,8}(?:讲讲|出教程)|(?:想|要)看.{0,6}(?:教程|实操)")),
    ("系统与资料分享", re.compile(r"求.{0,8}(?:资料|链接|脚本|代码|模板|包|分享|开源)|请.{0,8}分享|分享一下|分享下")),
)
EMOJI = re.compile(r"\[[^\[\]]{1,18}\]")


def read_comments(path):
    raw = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        source = json.loads(raw)
        if not isinstance(source, dict) or not isinstance(source.get("comments"), list):
            raise ValueError("JSON 需要包含 comments 列表。")
        comments = source["comments"]
        origin = {key: source[key] for key in ("video_id", "video_url", "video_title", "pages_read", "has_more") if key in source}
    else:
        comments = [{"text": line} for line in raw.splitlines()
                    if line.strip() and not line.startswith("短视频评论 |")]
        origin = {}
    return comments, origin


def extract(comments):
    entries, seen = {}, set()
    count = 0
    for index, row in enumerate(comments, 1):
        if not isinstance(row, dict) or not isinstance(row.get("text"), str):
            raise ValueError("评论记录缺少文本。")
        raw = row["text"].strip()
        comment_id = str(row.get("comment_id") or f"本地第{index}条")
        if not raw or comment_id in seen:
            continue
        seen.add(comment_id)
        count += 1
        clean = unicodedata.normalize("NFKC", EMOJI.sub("", raw)).strip()
        if not any(char.isalpha() for char in clean):
            continue
        if QUESTION.search(clean):
            kind = "明确提问"
            cluster = "".join(char for char in clean.casefold() if char.isalnum())
        else:
            kind = "明确需求"
            cluster = next((name for name, pattern in REQUESTS if pattern.search(clean)), "")
            if not cluster:
                continue
        entry = entries.setdefault((kind, cluster), {
            "分类": kind,
            "主题": raw if kind == "明确提问" else cluster,
            "代表原话": raw,
            "出现次数": 0,
            "评论编号": [],
        })
        entry["出现次数"] += 1
        entry["评论编号"].append(comment_id)
    ranked = sorted(entries.values(), key=lambda row: (-row["出现次数"], row["分类"] != "明确提问"))
    return count, ranked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="采集 JSON 或每行一条的评论文本")
    parser.add_argument("--output", type=Path, required=True, help="新的本地 JSON 或 CSV 文件")
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() not in {".json", ".csv"}:
            raise ValueError("输出文件应使用 .json 或 .csv 后缀。")
        comments, origin = read_comments(args.source)
        count, items = extract(comments)
        with args.output.open("x", encoding="utf-8", newline="") as stream:
            if args.output.suffix.lower() == ".csv":
                fields = ["分类", "主题", "代表原话", "出现次数", "评论编号", "视频链接"]
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                for row in items:
                    data = {**row, "评论编号": "、".join(row["评论编号"]),
                            "视频链接": origin.get("video_url", "")}
                    writer.writerow({key: "'" + value if isinstance(value, str)
                                     and value.lstrip().startswith(("=", "+", "-", "@")) else value
                                     for key, value in data.items()})
            else:
                json.dump({"来源": origin, "读取评论数": count, "候选": items},
                          stream, ensure_ascii=False, indent=2)
                stream.write("\n")
        print(f"核对 {count} 条评论，提取 {len(items)} 组问题或需求 · {args.output}")
    except (OSError, ValueError) as error:
        parser.exit(1, f"提取失败。{error}\n")


if __name__ == "__main__":
    main()

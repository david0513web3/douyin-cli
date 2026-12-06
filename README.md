# 抖音 CLI

适用于 macOS 的命令行工具。可以解析抖音视频链接、读取视频信息和文案，以及保存视频或音频。

## 安装

用 GitHub 的 **Code → Download ZIP** 下载并解压，进入包含 `douyin.py` 的目录。需要 Python 3、yt-dlp 和 ffmpeg。使用 Homebrew 时，缺失的外部依赖可用 `brew install yt-dlp ffmpeg` 安装。

```sh
mkdir -p "$HOME/.local/bin"
install -m 0755 douyin.py "$HOME/.local/bin/douyin"
"$HOME/.local/bin/douyin" doctor
```

已有同名命令时，先确认是否需要备份。将 `$HOME/.local/bin` 加入 PATH 后可简写为 `douyin`。

## 使用与验收

把下列命令中的链接替换为一条你可以访问的抖音视频链接。

```sh
"$HOME/.local/bin/douyin" id "抖音视频链接"
"$HOME/.local/bin/douyin" info "抖音视频链接" --json
"$HOME/.local/bin/douyin" text "抖音视频链接"
```

普通视频查询可能需要有效的抖音 Cookie。用自己的账号在本机完成授权，把 Netscape 格式的文件存为 `~/.douyin/cookies.txt`，权限设为 `600`。凭据保存在本机。

`info` 显示视频信息和评论数量。需要读取评论正文时，可使用下方的评论区 Skill。

`creator`、`pipeline`、`f2` 是可选功能。已有自己的采集或数据管线时，可以用 `DOUYIN_CREATOR_SCRIPT`、`DOUYIN_PIPELINE_SCRIPT` 配置脚本路径。

## 抖音评论区问题提取 Skill

[查看 Skill 使用说明](skills/douyin-comments/SKILL.md) · [下载 Skill ZIP](downloads/douyin-comments-skill.zip)

解压后，可将 `douyin-comments` 文件夹放入所用 Agent 的技能目录，也可以在该文件夹中直接运行。在线采集使用 Python 3.9 或更新版本，以及本机 Tutti 浏览器和 `tutti` 命令。

```sh
python3 scripts/collect_comments.py "抖音视频链接" --output comments.json
python3 scripts/extract_questions.py comments.json --output questions.json
```

已有评论文本时，每行放一条评论，直接运行提取脚本。输出可选 JSON 或 CSV。结果保留可复核的代表原话、评论编号和样本内出现次数。

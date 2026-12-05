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

`info` 返回的是视频信息和评论数量。评论原文需要通过可访问该作品的授权浏览器读取。在 Tutti 或本机浏览器里用一条作品实测，回报实际读到的评论数和典型问题即可。

`creator`、`pipeline`、`f2` 是可选功能。已有自己的采集或数据管线时，可以用 `DOUYIN_CREATOR_SCRIPT`、`DOUYIN_PIPELINE_SCRIPT` 配置脚本路径。

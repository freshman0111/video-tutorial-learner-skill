# Video Tutorial Learner Skill

一个面向 **Antigravity / AI Agent** 的视频教程学习 Skill，采用**粗到精（Coarse-to-Fine）**流水线：先通过语音转文字定位讲解脉络，再按时间戳精准抽取关键画面核对 UI 操作、配置和代码，在保持低 Token 消耗的同时完整还原视频里的实操步骤。

## 核心功能

1. **视频获取与离线转写（`fetch`）**：支持 B 站、YouTube 等在线链接及本地/收件箱视频，通过 `yt-dlp` 与 `faster-whisper` 生成带精确时间戳的 Markdown 字幕稿。
2. **按需精准抽帧（`frames`）**：Agent 读取字幕稿后锁定关键操作时间点，使用 `ffmpeg` 仅抽取目标帧（支持 `--window` 前后补帧与 `--scene-detect` 画面突变检测）。
3. **临时文件清理（`clean`）**：学习完成后一键删除大体积临时视频与音频，保留轻量字幕与关键帧截图（本地 `inbox/` 原件默认保留，传 `--delete-inbox` 时一并清理）。

## 目录结构

```text
.
├── .agents/skills/video-tutorial-learner/
│   ├── SKILL.md                   # Agent Skill 触发与操作规范
│   ├── README.md                  # Skill 说明文档
│   ├── requirements.txt           # Python 依赖 (yt-dlp, faster-whisper)
│   └── scripts/
│       └── video_pipeline.py      # fetch / inbox-wait / frames / clean / status CLI
└── .gitignore
```

## 快速安装

前置条件：Python 3.10+、`ffmpeg` 已加入环境变量 `PATH`。

```bash
python -m pip install -r .agents/skills/video-tutorial-learner/requirements.txt
```

## 使用方式

### 对话触发（推荐）
直接把视频链接或本地视频路径发给 Agent：
> 用 `video-tutorial-learner` 学习这个教程里的具体操作步骤：`<视频链接或路径>`

### 命令行调用

```bash
# 1. 获取视频并生成带时间戳的字幕稿
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py fetch "<视频链接或本地路径>"

# 或处理 inbox/ 目录中最新放入的视频
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py fetch --inbox

# 2. 按关键时间点精准抽帧（无声录屏可用 --scene-detect）
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py frames <job_id> --timestamps 00:45 01:30 02:15

# 3. 清理临时视频和音频（加 --delete-inbox 可同时删除 inbox 原件）
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py clean <job_id>

# 查看缓存状态
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py status
```

## 可选配置

- **自定义缓存目录**：通过环境变量 `VIDEO_SKILL_DATA_DIR` 指定缓存与模型存放路径（默认位于 `.video_learner_cache/`）。
- **登录态 Cookie**：显式传入 `--cookies <cookies.txt>` 或 `--browser edge` 启用。

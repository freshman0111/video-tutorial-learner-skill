# Video Tutorial Learner Skill

一个面向 **Antigravity / AI Agent** 的视频教程学习 Skill，采用**粗到精（Coarse-to-Fine）**流水线，让你把 B 站、YouTube、抖音等教学视频链接或本地视频丢给 Agent 时，**既能看懂屏幕里的具体操作，又不狂烧 Token，更不占满 C 盘**。

## 核心工作流

1. **下载到工作区缓存（保护 C 盘）**：自动将视频、音频、Whisper 模型权重重定向到工作区下的 `.video_learner_cache/`（例如 D 盘），不往 C 盘写大文件。
2. **先读带时间戳的语音稿**：用 `faster-whisper` 生成 `transcript.md`（纯文本，极省 Token）。
3. **按时间戳精准抽帧**：Agent 读完对话稿后，只挑选讲到具体 UI 点击、配置代码、终端命令的那几个时间点，用 `ffmpeg` 精准抽取 3~12 张 `.jpg` 关键帧并查看。
4. **自动清理大文件**：学完立即删除临时 `.mp4` / `.wav`，只保留轻量笔记和关键截图。

## 目录结构

```text
.
├── .agents/skills/video-tutorial-learner/
│   ├── SKILL.md                   # Antigravity Skill 触发与操作规范
│   ├── README.md                  # Skill 说明文档
│   ├── requirements.txt           # Python 依赖 (yt-dlp, faster-whisper)
│   └── scripts/
│       └── video_pipeline.py      # fetch / frames / clean / status CLI
└── .gitignore                     # 自动忽略缓存、模型权重、视频文件与 cookies.txt
```

## 快速安装

前置条件：Python 3.10+、`ffmpeg` 已加入环境变量 `PATH`。

```powershell
python -m pip install -r .agents/skills/video-tutorial-learner/requirements.txt
```

## 使用方式

### 方式一：直接对话触发（推荐）
在 Antigravity 中直接把视频链接或本地视频路径发给 Agent，例如：
> 帮我用 video-tutorial-learner 学习这个教程里的具体操作步骤：`https://www.bilibili.com/video/BV...`

### 方式二：手动命令行调用

```powershell
# 1. 下载视频并生成带时间戳的字幕稿
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py fetch "<视频链接或本地路径>"

# 2. 按关键时间点精准抽帧（可加 --window 2 同时抓前后 2 秒）
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py frames <job_id> --timestamps 00:45 01:30 02:15

# 3. 清理临时视频和音频文件，释放磁盘空间
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py clean <job_id>

# 查看缓存占用与 cookies 状态
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py status
```

## 抖音等需要登录态的平台

将 Edge 导出的 Netscape 格式 Cookie 保存为：
`.video_learner_cache/cookies.txt`

脚本会自动识别并加载（`.gitignore` 已屏蔽该文件，不会误传到 GitHub）。

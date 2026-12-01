# Video Tutorial Learner Skill

An Antigravity / Agent Skill for learning software, coding, and workflow tutorials from video links (Bilibili, YouTube, Douyin, etc.) or local videos using a **coarse-to-fine** pipeline:

1. **Fetch & Transcribe**: Downloads video to a workspace-local cache (keeping your `C:` drive clean) and produces a timestamped Markdown transcript via `faster-whisper`.
2. **Targeted Keyframes**: The agent reads the cheap pure-text transcript, picks the exact timestamps where concrete UI clicks, configs, or commands appear, and extracts **only** those frames via `ffmpeg`.
3. **Auto Cleanup**: Deletes temporary `.mp4` / `.wav` files after learning, leaving only lightweight notes and selected `.jpg` keyframes.

## Requirements

- Python 3.10+
- `ffmpeg` in `PATH`
- Dependencies:
  ```bash
  pip install -r requirements.txt
  ```

## Usage

```bash
# 1. Fetch and transcribe
python scripts/video_pipeline.py fetch "https://www.bilibili.com/video/BV..."

# 2. Extract targeted keyframes at key moments
python scripts/video_pipeline.py frames <job_id> --timestamps 00:45 01:30 02:15

# 3. Clean up bulky temporary video files
python scripts/video_pipeline.py clean <job_id>

# Check cache disk usage
python scripts/video_pipeline.py status
```

## Storage & C-Drive Safety

By default, all temporary videos, HuggingFace/Whisper model weights, and outputs are stored in `<workspace>/.video_learner_cache` (or override via `VIDEO_SKILL_DATA_DIR`). Nothing is written to `C:`.

## Cookies (Douyin / Login-Gated Sites)

- Place an exported Netscape-format `cookies.txt` at `<workspace>/.video_learner_cache/cookies.txt` (auto-detected), or pass `--browser edge`.
- Never commit `cookies.txt` to Git.

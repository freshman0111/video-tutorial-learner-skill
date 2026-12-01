# Video Tutorial Learner Skill

An Agent Skill for learning software, coding, and workflow tutorials from video links or local videos using a **coarse-to-fine** pipeline:

1. **Fetch & Transcribe (`fetch`)**: Extracts audio and produces a timestamped Markdown transcript via `faster-whisper`.
2. **Targeted Keyframes (`frames`)**: Reads the transcript to locate key UI clicks, configs, or commands and extracts only those frames via `ffmpeg` (also supports `--window` and `--scene-detect`).
3. **Cleanup (`clean`)**: Removes bulky temporary video/audio files while keeping lightweight transcripts and selected keyframes.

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
python scripts/video_pipeline.py fetch "<VIDEO_URL_OR_LOCAL_PATH>"

# 2. Extract targeted keyframes at key moments
python scripts/video_pipeline.py frames <job_id> --timestamps 00:45 01:30 02:15

# 3. Clean up temporary video/audio files
python scripts/video_pipeline.py clean <job_id>

# Check cache status
python scripts/video_pipeline.py status
```

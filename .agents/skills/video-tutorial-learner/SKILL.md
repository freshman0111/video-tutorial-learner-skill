---
name: video-tutorial-learner
description: >-
  Learn software, coding, and workflow tutorials from video links (Bilibili,
  YouTube, Douyin, etc.) or local video files using a token-efficient
  coarse-to-fine pipeline: download to a D-drive temp cache -> transcribe
  timestamped speech -> pick key UI/code timestamps -> extract targeted
  keyframes with ffmpeg -> inspect only those frames -> auto-delete temp video.
  Use whenever the user shares a tutorial video link or local video and wants
  the agent to learn the concrete on-screen steps without wasting tokens on
  full-video frame ingestion or filling up the C drive.
---

# Video Tutorial Learner (Transcript-First + Targeted Keyframes)

This skill teaches the agent how to learn **concrete on-screen operations** from
video tutorials while keeping token usage low and **never filling up the C: drive**.

## Core Principle (Coarse-to-Fine)

1. **Never** load a full long video directly into the model or scroll a web player taking blind screenshots.
2. **Always** start by generating a **timestamped transcript** (pure text, very low token cost).
3. Read the transcript to locate the exact timestamps where the speaker demonstrates concrete actions (UI clicks, config files, terminal commands, code edits, menus).
4. Extract **only** those targeted keyframes with `ffmpeg`, inspect them with `read_file`, and then **delete the temporary video/audio files**.

## Storage & C-Drive Protection

- All temporary videos, extracted audio, ASR model weights (`HF_HOME`, `TORCH_HOME`), and job outputs are stored under `VIDEO_SKILL_DATA_DIR` (defaults to `<workspace>/.video_learner_cache` on the current workspace drive, e.g. `D:\muti-agent-work\.video_learner_cache`).
- After inspecting the keyframes, **always** run `clean` to remove the raw `.mp4`/`.wav` files so disk usage stays tiny (only the Markdown transcript + a handful of `.jpg` keyframes remain).

## Workflow

Script path (relative to this skill directory): `scripts/video_pipeline.py`

### Step 1: Fetch Video & Generate Timestamped Transcript

Run:

```powershell
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py fetch "<VIDEO_URL_OR_LOCAL_PATH>"
# Or process the newest Douyin/local video dropped into .video_learner_cache/inbox/ (auto-deleted on clean):
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py fetch --inbox
```

Useful optional flags:
- `--browser edge` — attempt to read cookies directly from Microsoft Edge (helpful for Douyin or 1080p Bilibili; note that on Windows Edge may lock its cookie database while open).
- `--cookies "<path/to/cookies.txt>"` — use an exported Netscape-format `cookies.txt` (auto-detected if placed at `<data_dir>/cookies.txt`).
- `--model small` — Whisper model size (`tiny`, `base`, `small`, `medium`, `large-v3`; default: `small`).
- `--lang zh` — force language (default: auto-detect).

**Anti-bot / CAPTCHA Rule**: If a site (such as Douyin) returns a login wall, slider verification, or CAPTCHA block, **do not** attempt to bypass it. Inform the user to open the site once in Edge / refresh `cookies.txt`, or pass a locally saved video file.

The command prints a JSON summary containing `job_id`, `job_dir`, `transcript_md`, and `metadata_json`.

### Step 2: Read Transcript & Pick Key Operation Timestamps

1. Use `read_file` to read `transcript_md`.
2. Identify the 3–12 timestamps where concrete visual steps occur (e.g. "click this button", "paste this JSON", "run this command", "change this setting").

### Step 3: Extract Targeted Keyframes & Inspect

Run:

```powershell
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py frames <job_id> --timestamps 00:42 01:18 02:05 03:30
```

- Add `--window 2` if a button click or code screen flashes slightly before/after the spoken timestamp (captures `t-2s`, `t`, `t+2s`).
- Use `read_file` on the extracted `.jpg` files listed in the command output to inspect the exact UI, paths, commands, or code on screen.

### Step 4: Clean Up Temporary Video & Audio

Once you have extracted and verified all needed keyframes, immediately delete the bulky video/audio files:

```powershell
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py clean <job_id>
```

To check total cache size or prune old jobs:

```powershell
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py status
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py clean --all-temp
```

### Step 5: Deliver Actionable Output

Synthesize both the spoken explanation and the visual details read from the keyframes into clear, step-by-step instructions (or directly execute the workflow if the user asked to reproduce it).

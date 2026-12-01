---
name: video-tutorial-learner
description: >-
  Learn software, coding, and workflow tutorials from video links (Bilibili,
  YouTube, etc.) or local video files using a token-efficient coarse-to-fine
  pipeline: transcribe timestamped speech -> pick key UI/code timestamps ->
  extract targeted keyframes with ffmpeg -> inspect only those frames ->
  clean up temporary video files. Use whenever the user shares a tutorial video
  link or local video and wants the agent to learn concrete on-screen steps
  without wasting tokens on full-video frame ingestion.
---

# Video Tutorial Learner (Transcript-First + Targeted Keyframes)

This skill teaches the agent how to learn **concrete on-screen operations** from
video tutorials while keeping visual token usage low.

## Core Principle (Coarse-to-Fine)

1. **Never** load a full long video directly into the model or scroll a web player taking blind screenshots.
2. **Always** start by generating a **timestamped transcript** (pure text, very low token cost).
3. Read the transcript to locate the exact timestamps where the speaker demonstrates concrete actions (UI clicks, config files, terminal commands, code edits, menus).
4. Extract **only** those targeted keyframes with `ffmpeg`, inspect them with `read_file`, and clean up temporary video/audio files afterward.

## Workflow

Script path (relative to this skill directory): `scripts/video_pipeline.py`

### Step 1: Fetch Video & Generate Timestamped Transcript

Run:

```powershell
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py fetch "<VIDEO_URL_OR_LOCAL_PATH>"
# Or process the newest local video dropped into .video_learner_cache/inbox/:
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py fetch --inbox
```

Useful optional flags:
- `--browser edge` — **opt-in only**: read cookies directly from Microsoft Edge.
- `--cookies "<path/to/cookies.txt>"` — use an exported Netscape-format `cookies.txt`.
- `--model small` — Whisper model size (`tiny`, `base`, `small`, `medium`, `large-v3`; default: `small`).
- `--lang zh` — force language (default: auto-detect).

**Anti-bot / CAPTCHA Rule**: If a site returns a login wall, slider verification, or CAPTCHA block, **do not** attempt to bypass it. Ask the user to pass a locally saved video file or drop it into `inbox/`.

The command prints a JSON summary containing `job_id`, `job_dir`, `transcript_md`, and `metadata_json`.

### Step 2: Read Transcript & Pick Key Operation Timestamps

1. Use `read_file` to read `transcript_md`.
2. Identify the 3–12 timestamps where concrete visual steps occur (e.g. "click this button", "paste this JSON", "run this command", "change this setting").

### Step 3: Extract Targeted Keyframes & Inspect

Run:

```powershell
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py frames <job_id> --timestamps 00:42 01:18 02:05 03:30
# For silent screen-recordings or tutorials where speech lags behind UI actions:
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py frames <job_id> --scene-detect --max-frames 10
```

- Add `--window 2` if a button click or code screen flashes slightly before/after the spoken timestamp (captures `t-2s`, `t`, `t+2s`).
- Use `read_file` on the extracted `.jpg` files listed in the command output to inspect the exact UI, paths, commands, or code on screen.

### Step 4: Clean Up Temporary Video & Audio

Once you have extracted and verified all needed keyframes, delete the temporary downloaded video/audio files:

```powershell
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py clean <job_id>
# Add --delete-inbox only when you explicitly want to delete the original video in inbox/:
python .agents/skills/video-tutorial-learner/scripts/video_pipeline.py clean <job_id> --delete-inbox
```

### Step 5: Deliver Actionable Output

Synthesize both the spoken explanation and the visual details read from the keyframes into clear, step-by-step instructions (or directly execute the workflow if the user asked to reproduce it).

#!/usr/bin/env python3
"""
Token-efficient, D-drive-friendly video tutorial learning pipeline:
  1. fetch  : Download video (or link local file) into a workspace cache dir,
              extract audio via ffmpeg, and transcribe with timestamps via faster-whisper.
  2. frames : Extract ONLY targeted keyframes at specific timestamps via ffmpeg.
  3. clean  : Delete bulky temp video/audio files while preserving transcripts & keyframes.
  4. status : Report cache disk usage so C: drive never fills up.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Iterable


def resolve_data_dir() -> Path:
    """Keep all caches, models, and temp files off C: whenever a D: drive is available."""
    env_dir = os.environ.get("VIDEO_SKILL_DATA_DIR")
    if env_dir:
        base = Path(os.path.abspath(os.path.expanduser(env_dir)))
    else:
        cwd_abs = os.path.abspath(os.getcwd())
        if os.name == "nt" and cwd_abs[:2].upper() == "C:" and os.path.exists("D:\\"):
            base = Path(os.path.abspath("D:\\.video_learner_cache"))
        else:
            base = Path(os.path.abspath(os.path.join(cwd_abs, ".video_learner_cache")))
    base.mkdir(parents=True, exist_ok=True)
    return base


def configure_cache_env(data_dir: Path) -> None:
    """Redirect HuggingFace / Torch / Temp caches into data_dir (off C: drive)."""
    models_dir = data_dir / "models"
    hf_dir = models_dir / "huggingface"
    torch_dir = models_dir / "torch"
    tmp_dir = data_dir / "tmp"
    for d in (hf_dir, torch_dir, tmp_dir):
        d.mkdir(parents=True, exist_ok=True)

    os.environ["HF_HOME"] = str(hf_dir)
    os.environ["HUGGINGFACE_HUB_CACHE"] = str(hf_dir / "hub")
    os.environ["TORCH_HOME"] = str(torch_dir)
    os.environ["TMP"] = str(tmp_dir)
    os.environ["TEMP"] = str(tmp_dir)
    os.environ["TMPDIR"] = str(tmp_dir)


def format_ts(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def parse_ts(ts: str) -> float:
    ts = ts.strip()
    if re.fullmatch(r"\d+(\.\d+)?", ts):
        return float(ts)
    parts = ts.split(":")
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    raise ValueError(f"Unsupported timestamp format: {ts!r}. Use MM:SS, HH:MM:SS, or seconds.")


def make_job_id(source: str) -> str:
    digest = hashlib.sha1(source.encode("utf-8")).hexdigest()[:8]
    stamp = time.strftime("%Y%m%d_%H%M%S")
    return f"{stamp}_{digest}"


def find_ffmpeg() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found in PATH. Please install ffmpeg first.")
    return ffmpeg


def run_cmd(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def find_default_cookies(data_dir: Path, url: str = "") -> Path | None:
    """Auto-detect cookies.txt or domain-specific *_cookies.txt in data_dir."""
    exact = data_dir / "cookies.txt"
    if exact.exists():
        return exact
    url_lower = url.lower()
    candidates = sorted(data_dir.glob("*cookies*.txt"))
    for c in candidates:
        name = c.name.lower()
        if "douyin" in url_lower and "douyin" in name:
            return c
        if ("bilibili" in url_lower or "b23.tv" in url_lower) and "bilibili" in name:
            return c
        if ("youtube" in url_lower or "youtu.be" in url_lower) and "youtube" in name:
            return c
    if not url_lower:
        return candidates[0] if candidates else None
    return None


def find_ytdlp_bin(data_dir: Path) -> str | None:
    """Prefer a standalone yt-dlp binary in data_dir/bin or PATH over older Python yt_dlp."""
    local_bin = data_dir / "bin" / ("yt-dlp.exe" if os.name == "nt" else "yt-dlp")
    if local_bin.exists():
        return str(local_bin)
    return shutil.which("yt-dlp")


def download_video(
    url: str,
    job_dir: Path,
    data_dir: Path,
    cookies_file: str | None = None,
    browser: str | None = None,
    max_height: int = 720,
) -> tuple[Path, dict]:
    out_tmpl = str(job_dir / "source.%(ext)s")
    fmt = f"bv*[vcodec^=avc][height<={max_height}]+ba/bv*[height<={max_height}]+ba/b[height<={max_height}]/b"
    default_cookies = find_default_cookies(data_dir, url)
    resolved_cookies: str | None = None
    if cookies_file:
        resolved_cookies = os.path.abspath(os.path.expanduser(cookies_file))
    elif default_cookies and default_cookies.exists():
        resolved_cookies = str(default_cookies)

    hint = (
        "If this is Douyin or a login-gated site, ensure you are logged in with Edge "
        "and try passing --cookies <cookies.txt> (or close Edge and retry --browser edge). "
        "If a CAPTCHA/verification gate is shown, complete it manually in your browser."
    )

    ytdlp_bin = find_ytdlp_bin(data_dir)
    info: dict = {}

    if ytdlp_bin:
        cmd = [
            ytdlp_bin,
            "--no-playlist",
            "--force-ipv4",
            "--write-info-json",
            "--merge-output-format", "mp4",
            "-f", fmt,
            "-o", out_tmpl,
        ]
        # Avoid local proxy SSL EOF issues on domestic Chinese CDNs (Bilibili)
        if any(dom in url.lower() for dom in ("bilibili.com", "b23.tv")):
            cmd.extend(["--proxy", "", "--legacy-server-connect"])
        if resolved_cookies:
            cmd.extend(["--cookies", resolved_cookies])
        elif browser:
            cmd.extend(["--cookies-from-browser", browser])
        cmd.append(url)

        res = run_cmd(cmd)
        if res.returncode != 0:
            err_text = (res.stderr or res.stdout or "").strip()
            raise RuntimeError(f"Download failed (yt-dlp binary):\n{err_text}\nHint: {hint}")

        info_files = list(job_dir.glob("source.*.info.json")) + list(job_dir.glob("source.info.json"))
        if info_files:
            try:
                info = json.loads(info_files[0].read_text(encoding="utf-8-sig"))
            except Exception:
                info = {}
    else:
        try:
            import yt_dlp  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "yt-dlp is not installed. Run: pip install -r requirements.txt"
            ) from exc

        ydl_opts: dict = {
            "outtmpl": out_tmpl,
            "format": fmt,
            "merge_output_format": "mp4",
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
        }
        if resolved_cookies:
            ydl_opts["cookiefile"] = resolved_cookies
        elif browser:
            ydl_opts["cookiesfrombrowser"] = (browser,)

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True) or {}
        except Exception as exc:
            raise RuntimeError(f"Download failed: {exc}\nHint: {hint}") from exc

    # Locate the downloaded video file
    candidates = sorted(
        [p for p in job_dir.glob("source.*") if p.suffix.lower() in {".mp4", ".mkv", ".webm", ".mov", ".flv"}],
        key=lambda p: p.stat().st_size,
        reverse=True,
    )
    if not candidates:
        raise RuntimeError(f"Download completed but no video file found in {job_dir}")

    meta = {
        "title": info.get("title") or "Untitled",
        "uploader": info.get("uploader") or info.get("channel") or "",
        "duration": info.get("duration") or 0,
        "webpage_url": info.get("webpage_url") or url,
        "extractor": info.get("extractor") or "",
    }
    return candidates[0], meta


def extract_audio(video_path: Path, audio_path: Path) -> None:
    ffmpeg = find_ffmpeg()
    res = run_cmd([
        ffmpeg,
        "-y",
        "-i", str(video_path),
        "-vn",
        "-ac", "1",
        "-ar", "16000",
        "-c:a", "pcm_s16le",
        str(audio_path),
    ])
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg audio extraction failed:\n{res.stderr}")


def transcribe_audio(
    audio_path: Path,
    data_dir: Path,
    model_size: str = "small",
    language: str | None = None,
) -> tuple[list[dict], dict]:
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper is not installed. Run: pip install -r requirements.txt"
        ) from exc

    device = "cpu"
    compute_type = "int8"
    try:
        import torch  # type: ignore

        if torch.cuda.is_available():
            device = "cuda"
            compute_type = "float16"
    except Exception:
        pass

    local_model_dir = data_dir / "models" / f"whisper-{model_size}"
    model_source = str(local_model_dir) if (local_model_dir / "model.bin").exists() else model_size
    model = WhisperModel(model_source, device=device, compute_type=compute_type)
    segments_iter, info = model.transcribe(
        str(audio_path),
        language=language,
        vad_filter=True,
        beam_size=5,
    )

    segments: list[dict] = []
    for seg in segments_iter:
        text = seg.text.strip()
        if not text:
            continue
        segments.append({
            "start": round(float(seg.start), 2),
            "end": round(float(seg.end), 2),
            "start_ts": format_ts(seg.start),
            "end_ts": format_ts(seg.end),
            "text": text,
        })

    asr_info = {
        "language": getattr(info, "language", language or "unknown"),
        "language_probability": round(float(getattr(info, "language_probability", 0.0)), 3),
        "duration": round(float(getattr(info, "duration", 0.0)), 2),
        "device": device,
        "model": model_size,
    }
    return segments, asr_info


def resolve_inbox_latest(data_dir: Path) -> Path:
    inbox = data_dir / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    exts = {".mp4", ".mkv", ".webm", ".mov", ".flv", ".m4v"}
    files = [p for p in inbox.iterdir() if p.is_file() and p.suffix.lower() in exts]
    if not files:
        raise RuntimeError(f"No video files found in inbox: {inbox}")
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0]


def wait_for_inbox_video(data_dir: Path, open_url: str | None = None, timeout: int = 180) -> Path:
    inbox = data_dir / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    exts = {".mp4", ".mkv", ".webm", ".mov", ".flv", ".m4v"}
    before = {p.name: p.stat().st_mtime for p in inbox.iterdir() if p.is_file() and p.suffix.lower() in exts}

    if open_url:
        if os.name == "nt":
            edge_candidates = [
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            ]
            edge_exe = next((p for p in edge_candidates if os.path.exists(p)), None)
            if edge_exe:
                subprocess.Popen([edge_exe, open_url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                os.startfile(open_url)  # type: ignore[attr-defined]
        else:
            import webbrowser
            webbrowser.open(open_url)

    deadline = time.time() + max(10, timeout)
    candidate: Path | None = None
    last_size = -1
    stable_ticks = 0

    while time.time() < deadline:
        # Ignore active Chromium partial downloads
        partials = [p for p in inbox.iterdir() if p.is_file() and p.suffix.lower() in {".crdownload", ".part", ".tmp"}]
        if not partials:
            current = [
                p for p in inbox.iterdir()
                if p.is_file() and p.suffix.lower() in exts
                and (p.name not in before or p.stat().st_mtime > before[p.name] + 0.5)
            ]
            if current:
                current.sort(key=lambda p: p.stat().st_mtime, reverse=True)
                newest = current[0]
                size = newest.stat().st_size
                if candidate == newest and size > 0 and size == last_size:
                    stable_ticks += 1
                    if stable_ticks >= 2:
                        return newest
                else:
                    candidate = newest
                    last_size = size
                    stable_ticks = 0
        time.sleep(1.0)

    raise RuntimeError(f"Timed out after {timeout}s waiting for a downloaded video in {inbox}.")


def cmd_inbox_wait(args: argparse.Namespace, data_dir: Path) -> None:
    video_path = wait_for_inbox_video(data_dir, open_url=args.open, timeout=args.timeout)
    args.source = str(video_path)
    args.inbox = False
    cmd_fetch(args, data_dir)


def cmd_fetch(args: argparse.Namespace, data_dir: Path) -> None:
    if args.inbox:
        source_path = resolve_inbox_latest(data_dir)
        source = str(source_path)
    elif args.source:
        source = args.source.strip()
    else:
        raise RuntimeError("Provide a video URL/path or pass --inbox to process the newest video in inbox/.")

    job_id = args.job_id or make_job_id(source)
    job_dir = data_dir / "jobs" / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    is_url = bool(re.match(r"^https?://", source, re.IGNORECASE))
    is_local = False
    is_inbox = bool(args.inbox)
    if not is_url:
        local_candidate = Path(source)
        is_local = local_candidate.exists() and local_candidate.is_file()
        inbox_dir = Path(os.path.abspath(str(data_dir / "inbox")))
        if is_local and Path(os.path.abspath(source)).parent == inbox_dir:
            is_inbox = True

    if is_local:
        video_path = Path(os.path.abspath(source))
        meta = {
            "title": video_path.stem,
            "uploader": "inbox" if is_inbox else "local",
            "duration": 0,
            "webpage_url": str(video_path),
            "extractor": "inbox" if is_inbox else "local",
            "is_local_source": not is_inbox,
            "is_inbox_source": is_inbox,
        }
    else:
        # Browser cookie access is strictly opt-in via --browser (never implicit)
        video_path, meta = download_video(
            url=source,
            job_dir=job_dir,
            data_dir=data_dir,
            cookies_file=args.cookies,
            browser=args.browser,
            max_height=args.max_height,
        )
        meta["is_local_source"] = False
        meta["is_inbox_source"] = False

    audio_path = job_dir / "audio.wav"
    extract_audio(video_path, audio_path)
    segments, asr_info = transcribe_audio(
        audio_path,
        data_dir=data_dir,
        model_size=args.model,
        language=args.lang,
    )

    # Immediately remove the intermediate wav file to save space
    if audio_path.exists():
        audio_path.unlink()

    meta.update({
        "job_id": job_id,
        "video_path": str(video_path),
        "asr": asr_info,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    })

    metadata_json = job_dir / "metadata.json"
    transcript_json = job_dir / "transcript.json"
    transcript_md = job_dir / "transcript.md"

    metadata_json.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    transcript_json.write_text(json.dumps(segments, ensure_ascii=False, indent=2), encoding="utf-8")

    md_lines = [
        f"# {meta['title']}",
        "",
        f"- **Job ID**: `{job_id}`",
        f"- **Source**: {meta['webpage_url']}",
        f"- **Language**: `{asr_info['language']}` ({asr_info['language_probability']})",
        f"- **Duration**: `{format_ts(asr_info['duration'])}`",
        "",
        "## Timestamped Transcript",
        "",
    ]
    for seg in segments:
        md_lines.append(f"- `[{seg['start_ts']} - {seg['end_ts']}]` {seg['text']}")
    transcript_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    result = {
        "status": "ok",
        "job_id": job_id,
        "job_dir": str(job_dir),
        "transcript_md": str(transcript_md),
        "metadata_json": str(metadata_json),
        "segment_count": len(segments),
        "duration": format_ts(asr_info["duration"]),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


def expand_timestamps(raw_ts: Iterable[str], window: float) -> list[float]:
    points: list[float] = []
    for item in raw_ts:
        base = parse_ts(item)
        if window > 0:
            points.extend([max(0.0, base - window), base, base + window])
        else:
            points.append(base)
    # Deduplicate points within 0.5s
    points.sort()
    deduped: list[float] = []
    for p in points:
        if not deduped or abs(p - deduped[-1]) >= 0.5:
            deduped.append(round(p, 2))
    return deduped


def cmd_frames(args: argparse.Namespace, data_dir: Path) -> None:
    job_dir = data_dir / "jobs" / args.job_id
    meta_path = job_dir / "metadata.json"
    if not meta_path.exists():
        raise RuntimeError(f"Job not found: {args.job_id}")

    meta = json.loads(meta_path.read_text(encoding="utf-8-sig"))
    video_path = Path(meta["video_path"])
    if not video_path.exists():
        raise RuntimeError(
            f"Video file no longer exists at {video_path}. "
            "It may have already been cleaned up; re-run fetch if needed."
        )

    frames_dir = job_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = find_ffmpeg()

    extracted: list[dict] = []
    if args.scene_detect:
        pattern = str(frames_dir / "scene_%02d.jpg")
        res = run_cmd([
            ffmpeg,
            "-y",
            "-i", str(video_path),
            "-vf", f"select='gt(scene,{args.scene_threshold})'",
            "-vsync", "vfr",
            "-frames:v", str(args.max_frames),
            "-q:v", "2",
            pattern,
        ])
        if res.returncode != 0:
            raise RuntimeError(f"ffmpeg scene detection failed:\n{res.stderr}")
        for img in sorted(frames_dir.glob("scene_*.jpg")):
            extracted.append({"timestamp": "scene", "seconds": None, "path": str(img)})
    else:
        if not args.timestamps:
            raise RuntimeError("Provide --timestamps or pass --scene-detect.")
        targets = expand_timestamps(args.timestamps, args.window)
        for idx, sec in enumerate(targets, start=1):
            ts_label = format_ts(sec).replace(":", "-")
            out_img = frames_dir / f"frame_{idx:02d}_{ts_label}.jpg"
            res = run_cmd([
                ffmpeg,
                "-y",
                "-ss", f"{sec:.2f}",
                "-i", str(video_path),
                "-vframes", "1",
                "-q:v", "2",
                str(out_img),
            ])
            if res.returncode == 0 and out_img.exists():
                extracted.append({
                    "timestamp": format_ts(sec),
                    "seconds": sec,
                    "path": str(out_img),
                })

    print(json.dumps({
        "status": "ok",
        "job_id": args.job_id,
        "frames_dir": str(frames_dir),
        "frames": extracted,
    }, ensure_ascii=False, indent=2))


def dir_size_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def clean_job_temp(job_dir: Path, delete_inbox: bool = False) -> int:
    freed = 0
    meta_path = job_dir / "metadata.json"
    is_local = False
    is_inbox = False
    source_video: Path | None = None
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8-sig"))
            is_local = bool(meta.get("is_local_source", False))
            is_inbox = bool(meta.get("is_inbox_source", False))
            if meta.get("video_path"):
                source_video = Path(meta["video_path"])
        except Exception:
            pass

    # Only delete original inbox videos when --delete-inbox is explicitly passed
    if delete_inbox and is_inbox and source_video and source_video.exists() and source_video.is_file():
        freed += source_video.stat().st_size
        source_video.unlink()

    for p in job_dir.iterdir():
        if p.is_file() and p.suffix.lower() in {".mp4", ".mkv", ".webm", ".mov", ".flv", ".wav", ".m4a", ".part"}:
            if is_local or (is_inbox and not delete_inbox):
                continue
            freed += p.stat().st_size
            p.unlink()
    return freed


def cmd_clean(args: argparse.Namespace, data_dir: Path) -> None:
    jobs_root = data_dir / "jobs"
    freed = 0
    cleaned_jobs: list[str] = []

    if args.all_temp and jobs_root.exists():
        for jdir in jobs_root.iterdir():
            if jdir.is_dir():
                freed += clean_job_temp(jdir, delete_inbox=args.delete_inbox)
                cleaned_jobs.append(jdir.name)
    elif args.job_id:
        jdir = jobs_root / args.job_id
        if jdir.exists():
            freed += clean_job_temp(jdir, delete_inbox=args.delete_inbox)
            cleaned_jobs.append(args.job_id)
    else:
        raise RuntimeError("Specify a <job_id> or pass --all-temp.")

    # Also clear tmp/
    tmp_dir = data_dir / "tmp"
    if tmp_dir.exists():
        for p in tmp_dir.iterdir():
            if p.is_file():
                freed += p.stat().st_size
                p.unlink()
            elif p.is_dir():
                freed += dir_size_bytes(p)
                shutil.rmtree(p, ignore_errors=True)

    print(json.dumps({
        "status": "ok",
        "cleaned_jobs": cleaned_jobs,
        "freed_mb": round(freed / (1024 * 1024), 2),
    }, ensure_ascii=False, indent=2))


def cmd_status(data_dir: Path) -> None:
    jobs_dir = data_dir / "jobs"
    models_dir = data_dir / "models"
    tmp_dir = data_dir / "tmp"
    job_count = len([p for p in jobs_dir.iterdir() if p.is_dir()]) if jobs_dir.exists() else 0

    print(json.dumps({
        "data_dir": str(data_dir),
        "jobs_count": job_count,
        "jobs_mb": round(dir_size_bytes(jobs_dir) / (1024 * 1024), 2),
        "models_mb": round(dir_size_bytes(models_dir) / (1024 * 1024), 2),
        "tmp_mb": round(dir_size_bytes(tmp_dir) / (1024 * 1024), 2),
        "total_mb": round(dir_size_bytes(data_dir) / (1024 * 1024), 2),
        "cookies_txt_present": find_default_cookies(data_dir) is not None,
    }, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Coarse-to-fine video tutorial learning pipeline.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_fetch = sub.add_parser("fetch", help="Download video (or read local/inbox file) and transcribe with timestamps.")
    p_fetch.add_argument("source", nargs="?", help="Video URL (Bilibili/YouTube/etc.) or local video path.")
    p_fetch.add_argument("--inbox", action="store_true", help="Process the newest video dropped into .video_learner_cache/inbox/ (auto-deleted on clean).")
    p_fetch.add_argument("--job-id", help="Optional custom job ID.")
    p_fetch.add_argument("--browser", help="Browser name for yt-dlp --cookies-from-browser (e.g. edge, chrome).")
    p_fetch.add_argument("--cookies", help="Path to Netscape-format cookies.txt.")
    p_fetch.add_argument("--model", default="small", help="faster-whisper model size (default: small).")
    p_fetch.add_argument("--lang", default=None, help="Optional language code (e.g. zh, en). Auto-detect if omitted.")
    p_fetch.add_argument("--max-height", type=int, default=720, help="Max video height to download (default: 720).")

    p_wait = sub.add_parser("inbox-wait", help="Open URL in Edge, watch inbox/ for a new video, and auto-transcribe.")
    p_wait.add_argument("--open", default=None, help="Optional video URL to open automatically in Microsoft Edge.")
    p_wait.add_argument("--timeout", type=int, default=180, help="Seconds to wait for the downloaded video (default: 180).")
    p_wait.add_argument("--job-id", help="Optional custom job ID.")
    p_wait.add_argument("--model", default="small", help="faster-whisper model size (default: small).")
    p_wait.add_argument("--lang", default=None, help="Optional language code (e.g. zh, en).")
    p_wait.add_argument("--browser", default=None, help=argparse.SUPPRESS)
    p_wait.add_argument("--cookies", default=None, help=argparse.SUPPRESS)
    p_wait.add_argument("--max-height", type=int, default=720, help=argparse.SUPPRESS)

    p_frames = sub.add_parser("frames", help="Extract targeted keyframes at specific timestamps or scene changes.")
    p_frames.add_argument("job_id", help="Job ID returned by fetch.")
    p_frames.add_argument("--timestamps", nargs="+", default=None, help="Timestamps (MM:SS, HH:MM:SS, or seconds).")
    p_frames.add_argument("--window", type=float, default=0.0, help="Optional +/- seconds around each timestamp.")
    p_frames.add_argument("--scene-detect", action="store_true", help="Auto-detect UI/scene changes for silent tutorials.")
    p_frames.add_argument("--scene-threshold", type=float, default=0.35, help="Scene change threshold 0..1 (default: 0.35).")
    p_frames.add_argument("--max-frames", type=int, default=12, help="Max frames for --scene-detect (default: 12).")

    p_clean = sub.add_parser("clean", help="Delete bulky temporary video/audio files.")
    p_clean.add_argument("job_id", nargs="?", help="Specific job ID to clean.")
    p_clean.add_argument("--all-temp", action="store_true", help="Clean temporary video/audio across all jobs.")
    p_clean.add_argument("--delete-inbox", action="store_true", help="Also delete original video files dropped in inbox/.")

    sub.add_parser("status", help="Show cache directory location and disk usage.")
    return parser


def main() -> int:
    data_dir = resolve_data_dir()
    configure_cache_env(data_dir)
    parser = build_parser()
    args = parser.parse_args()

    try:
        if args.command == "fetch":
            cmd_fetch(args, data_dir)
        elif args.command == "inbox-wait":
            cmd_inbox_wait(args, data_dir)
        elif args.command == "frames":
            cmd_frames(args, data_dir)
        elif args.command == "clean":
            cmd_clean(args, data_dir)
        elif args.command == "status":
            cmd_status(data_dir)
    except Exception as exc:
        print(json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Chunk an audio file and transcribe it serially with gemini.py.

Defaults are tuned for speech context and a free-tier budget: 90-second
chunks, 3-second overlap, a 21-second minimum gap between requests, and at
most 20 new requests per invocation. gemini.py supplies the persistent
cross-process 3-requests/60-seconds limiter and bounded 429 backoff.

Examples:
  python3 transcribe_chunked.py /path/to/audio.m4a --plan-only
  python3 transcribe_chunked.py /path/to/audio.m4a
  python3 transcribe_chunked.py /path/to/audio.m4a --model gemini-3.5-transcribe
  python3 transcribe_chunked.py /path/to/audio.m4a --no-brain

Successful chunks are saved immediately. Re-running with the same settings
skips completed chunks, so a temporary error or quota limit does not discard
previous work. A daily quota 429 is not retried by gemini.py; wait for the
quota reset before resuming. Each later chunk receives a capped excerpt of
earlier post-correction chunk transcripts as explicitly unverified prompt
context; these transcripts are never added to the permanent Brain datasets.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path
from typing import Any

DEFAULT_MODEL = "gemini-3.5-transcribe"
DEFAULT_CHUNK_SECONDS = 90.0
DEFAULT_OVERLAP_SECONDS = 3.0
DEFAULT_MIN_REQUEST_GAP = 21.0
DEFAULT_REQUEST_BUDGET = 20
DEFAULT_ROLLING_CONTEXT_CHARS = 4000
TIMESTAMP_RE = re.compile(r"^\[(\d+):(\d{2})(?::(\d{2}))?\]")


def atomic_json(path: Path, payload: dict[str, Any]) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, path)


def media_duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        check=True, capture_output=True, text=True,
    )
    try:
        duration = float(result.stdout.strip())
    except ValueError as exc:
        raise RuntimeError(f"Could not read media duration for {path}") from exc
    if duration <= 0:
        raise RuntimeError("Audio duration must be positive")
    return duration


def make_plan(duration: float, chunk_seconds: float, overlap_seconds: float) -> list[dict[str, Any]]:
    step = chunk_seconds - overlap_seconds
    chunks: list[dict[str, Any]] = []
    start = 0.0
    while start < duration - 0.01:
        end = min(duration, start + chunk_seconds)
        chunks.append({"index": len(chunks) + 1, "start": start, "end": end})
        if end >= duration:
            break
        start += step
    return chunks


def chunk_name(chunk: dict[str, Any]) -> str:
    start = int(round(chunk["start"]))
    end = int(round(chunk["end"]))
    return f"chunk_{chunk['index']:03d}_{start:06d}-{end:06d}.m4a"


def extract_chunk(source: Path, target: Path, start: float, end: float) -> None:
    duration = end - start
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-ss", f"{start:.3f}", "-i", str(source), "-t", f"{duration:.3f}",
         "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "24000",
         "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(target)],
        check=True,
    )
    if not target.exists() or target.stat().st_size == 0:
        raise RuntimeError(f"FFmpeg did not create a usable chunk: {target}")


def parse_timestamp(line: str) -> tuple[re.Match[str] | None, int | None]:
    match = TIMESTAMP_RE.match(line)
    if not match:
        return None, None
    first, second, third = match.groups()
    if third is None:
        seconds = int(first) * 60 + int(second)
    else:
        seconds = int(first) * 3600 + int(second) * 60 + int(third)
    return match, seconds


def format_timestamp(seconds: int) -> str:
    minutes, secs = divmod(max(0, seconds), 60)
    return f"[{minutes:02d}:{secs:02d}]"


def normalize_segment(text: str) -> str:
    normalized = unicodedata.normalize("NFC", text).strip()
    return " ".join(normalized.split())


def merge_chunks(chunks: list[dict[str, Any]], out_dir: Path,
                 overlap_seconds: float, suffix: str) -> str:
    merged: list[str] = []
    seen: list[tuple[int, int, str]] = []
    last_chunk_with_untimed_text: int | None = None

    for chunk in chunks:
        index = chunk["index"]
        text_path = out_dir / f"chunk_{index:03d}_{suffix}.txt"
        if not text_path.exists():
            continue
        local_text = text_path.read_text(encoding="utf-8").strip()
        if not local_text:
            continue
        if merged:
            merged.append("")

        for line in local_text.splitlines():
            match, local_seconds = parse_timestamp(line)
            if match is None or local_seconds is None:
                if line.strip():
                    merged.append(line)
                    last_chunk_with_untimed_text = index
                continue

            absolute_seconds = int(round(chunk["start"])) + local_seconds
            segment_text = line[match.end():].strip()
            key = normalize_segment(segment_text)
            duplicate = False
            if key:
                boundary_window = overlap_seconds + 5
                for previous_index, previous_time, previous_key in reversed(seen):
                    if previous_index >= index:
                        continue
                    if absolute_seconds - previous_time > boundary_window:
                        break
                    if abs(absolute_seconds - previous_time) <= boundary_window and key == previous_key:
                        duplicate = True
                        break
            if duplicate:
                continue

            merged.append(format_timestamp(absolute_seconds) + line[match.end():])
            if key:
                seen.append((index, absolute_seconds, key))

    return "\n".join(merged).strip() + ("\n" if merged else "")


def build_rolling_context(prior_chunks: list[dict[str, Any]], out_dir: Path,
                          overlap_seconds: float, max_chars: int) -> str:
    """Make a prompt-only context from earlier corrected outputs.

    This is deliberately not written into lexicon.json, corrections.json, or
    ground_truth: ASR output is not human-verified training data.
    """
    complete = [chunk for chunk in prior_chunks if chunk.get("status") == "completed"]
    if not complete:
        return ""
    transcript = merge_chunks(complete, out_dir, overlap_seconds, "corrected").strip()
    if not transcript:
        return ""

    lines = transcript.splitlines()
    while lines and len("\n".join(lines)) > max_chars:
        lines.pop(0)
    if not lines:
        lines = [transcript[-max_chars:]]
    excerpt = "\n".join(lines).strip()
    return (
        "ROLLING CONTEXT FROM EARLIER AUDIO CHUNKS — MACHINE-GENERATED, "
        "POST-CORRECTION, AND UNVERIFIED; NOT GROUND TRUTH.\n"
        "Use this only as a clue for recurring names or terms if they are "
        "clearly audible in the current audio. Do not copy or assume any "
        "words that cannot be heard in the current chunk.\n"
        "Earlier transcript:\n" + excerpt
    )


def load_or_create_manifest(path: Path, signature: dict[str, Any], chunks: list[dict[str, Any]]) -> dict[str, Any]:
    if path.exists():
        manifest = json.loads(path.read_text(encoding="utf-8"))
        old_signature = manifest.get("settings", {})
        for key, value in signature.items():
            if old_signature.get(key) != value:
                raise RuntimeError(
                    f"Existing run settings differ at {key!r}. Use another --output-dir "
                    "or keep the original source, model, chunk size, and overlap to resume."
                )
        return manifest

    manifest = {
        "settings": signature,
        "status": "planned",
        "chunks": [
            {**chunk, "file": chunk_name(chunk), "status": "pending"}
            for chunk in chunks
        ],
    }
    atomic_json(path, manifest)
    return manifest


def run(args: argparse.Namespace) -> int:
    source = Path(args.audio).expanduser().resolve()
    gemini_script = Path(args.gemini_script).expanduser().resolve()
    if not source.is_file():
        raise RuntimeError(f"Audio file not found: {source}")
    if not gemini_script.is_file():
        raise RuntimeError(f"gemini.py not found: {gemini_script}")
    for executable in ("ffmpeg", "ffprobe"):
        if shutil.which(executable) is None:
            raise RuntimeError(f"Required executable not found: {executable}")
    if args.chunk_seconds <= 0:
        raise RuntimeError("--chunk-seconds must be positive")
    if args.overlap_seconds < 0 or args.overlap_seconds >= args.chunk_seconds:
        raise RuntimeError("--overlap-seconds must be >= 0 and less than chunk size")
    if args.min_request_gap < 0:
        raise RuntimeError("--min-request-gap cannot be negative")
    if args.request_budget < 1:
        raise RuntimeError("--request-budget must be at least 1")
    if args.rolling_context_chars < 1:
        raise RuntimeError("--rolling-context-chars must be at least 1")

    duration = media_duration(source)
    plan = make_plan(duration, args.chunk_seconds, args.overlap_seconds)
    out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else source.parent / f"{source.stem}_transcription"
    out_dir.mkdir(parents=True, exist_ok=True)
    signature = {
        "audio": str(source),
        "audio_size": source.stat().st_size,
        "audio_mtime_ns": source.stat().st_mtime_ns,
        "model": args.model,
        "chunk_seconds": args.chunk_seconds,
        "overlap_seconds": args.overlap_seconds,
        "rolling_context_chars": args.rolling_context_chars,
        "brain": not args.no_brain,
    }
    manifest_path = out_dir / "manifest.json"

    if args.plan_only:
        print(json.dumps({
            "audio": str(source), "duration_seconds": round(duration, 3),
            "model": args.model, "planned_api_requests": len(plan),
            "chunk_seconds": args.chunk_seconds, "overlap_seconds": args.overlap_seconds,
            "minimum_gap_seconds": args.min_request_gap,
            "request_budget_per_run": args.request_budget,
            "estimated_minimum_runtime_seconds": round(max(0, len(plan) - 1) * args.min_request_gap, 1),
            "chunks": [{**c, "file": chunk_name(c)} for c in plan],
            "output_dir": str(out_dir),
        }, ensure_ascii=False, indent=2))
        return 0

    manifest = load_or_create_manifest(manifest_path, signature, plan)
    calls_this_run = 0
    last_request_time: float | None = None
    repo_dir = gemini_script.parent
    brain_dir = repo_dir / "data"
    env = os.environ.copy()
    env["GEMINI_RPM_LIMIT"] = "3"
    env["GEMINI_RATE_WINDOW_SECONDS"] = "60"
    env.pop("BURMESE_BRAIN_EXTRA_CONTEXT", None)
    if not args.no_brain and brain_dir.is_dir():
        env["BURMESE_BRAIN_DIR"] = str(brain_dir)
    elif args.no_brain:
        env["BURMESE_BRAIN"] = "0"

    for chunk in manifest["chunks"]:
        index = chunk["index"]
        chunk_file = out_dir / chunk["file"]
        corrected_path = out_dir / f"chunk_{index:03d}_corrected.txt"
        raw_path = out_dir / f"chunk_{index:03d}_raw.txt"
        log_path = out_dir / f"chunk_{index:03d}.log"

        if (chunk.get("status") == "completed" and corrected_path.is_file()
                and raw_path.is_file() and corrected_path.stat().st_size > 0):
            print(f"[resume] chunk {index}/{len(manifest['chunks'])} already complete")
            continue
        if calls_this_run >= args.request_budget:
            print(f"[budget] stopped before chunk {index}; per-run request budget reached", file=sys.stderr)
            break

        if last_request_time is not None:
            remaining = args.min_request_gap - (time.monotonic() - last_request_time)
            if remaining > 0:
                print(f"[pace] waiting {remaining:.1f}s before next chunk", file=sys.stderr)
                time.sleep(remaining)

        if not chunk_file.is_file() or chunk_file.stat().st_size == 0:
            print(f"[chunk] extracting {index}/{len(manifest['chunks'])}: "
                  f"{chunk['start']:.1f}-{chunk['end']:.1f}s")
            extract_chunk(source, chunk_file, chunk["start"], chunk["end"])

        child_env = env.copy()
        child_env["BURMESE_BRAIN_RAW_OUT"] = str(raw_path)
        if not args.no_brain:
            prior_context = build_rolling_context(
                [item for item in manifest["chunks"] if item["index"] < index],
                out_dir,
                args.overlap_seconds,
                args.rolling_context_chars,
            )
            if prior_context:
                context_path = out_dir / "rolling_brain_context.txt"
                context_path.write_text(prior_context + "\n", encoding="utf-8")
                child_env["BURMESE_BRAIN_EXTRA_CONTEXT"] = str(context_path)
                print(f"[brain] prior post-correction context: {len(prior_context)} chars")
            else:
                child_env.pop("BURMESE_BRAIN_EXTRA_CONTEXT", None)
        else:
            child_env.pop("BURMESE_BRAIN_EXTRA_CONTEXT", None)
        command = [sys.executable, str(gemini_script), "transcribe", str(chunk_file), args.model]
        if args.no_brain:
            command.append("--no-brain")

        chunk["status"] = "running"
        chunk["attempts"] = int(chunk.get("attempts", 0)) + 1
        chunk["started_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        manifest["status"] = "running"
        atomic_json(manifest_path, manifest)
        print(f"[transcribe] chunk {index}/{len(manifest['chunks'])} "
              f"({chunk['start']:.1f}-{chunk['end']:.1f}s), model={args.model}")
        last_request_time = time.monotonic()
        calls_this_run += 1

        try:
            result = subprocess.run(command, env=child_env, capture_output=True, text=True)
        except OSError as exc:
            chunk["status"] = "failed"
            chunk["error"] = str(exc)
            manifest["status"] = "failed"
            atomic_json(manifest_path, manifest)
            raise RuntimeError(f"Could not run gemini.py: {exc}") from exc

        log_path.write_text(result.stderr, encoding="utf-8")
        if result.returncode != 0 or not result.stdout.strip():
            chunk["status"] = "failed"
            chunk["exit_code"] = result.returncode
            chunk["error"] = "empty transcript" if result.returncode == 0 else "gemini.py returned nonzero"
            manifest["status"] = "paused"
            manifest["last_error_chunk"] = index
            atomic_json(manifest_path, manifest)
            print(f"[stop] chunk {index} failed; earlier results are saved. "
                  f"See {log_path}", file=sys.stderr)
            if "429" in result.stderr and ("per day" in result.stderr.lower() or "perday" in result.stderr.lower()):
                print("[quota] daily quota exhausted; do not retry until the quota resets", file=sys.stderr)
            elif "429" in result.stderr:
                print("[quota] 429 returned; gemini.py handled its allowed retries", file=sys.stderr)
            return 1

        corrected_path.write_text(result.stdout.rstrip() + "\n", encoding="utf-8")
        if not raw_path.exists():
            # With --no-brain the script may not write a separate raw file.
            raw_path.write_text(result.stdout.rstrip() + "\n", encoding="utf-8")
        chunk["status"] = "completed"
        chunk["completed_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        chunk["transcript_chars"] = len(result.stdout.strip())
        manifest["status"] = "running"
        atomic_json(manifest_path, manifest)
        print(f"[saved] chunk {index}: {len(result.stdout.strip())} chars")

    completed_plan = [
        item for item in manifest["chunks"]
        if item.get("status") == "completed"
        and (out_dir / f"chunk_{item['index']:03d}_corrected.txt").is_file()
    ]
    for suffix, filename in (("corrected", "transcript.txt"), ("raw", "transcript_raw.txt")):
        merged = merge_chunks(manifest["chunks"], out_dir, args.overlap_seconds, suffix)
        if merged:
            (out_dir / filename).write_text(merged, encoding="utf-8")

    all_done = len(completed_plan) == len(manifest["chunks"])
    manifest["status"] = "completed" if all_done else ("paused" if manifest.get("status") == "paused" else "partial")
    manifest["completed_chunks"] = len(completed_plan)
    manifest["total_chunks"] = len(manifest["chunks"])
    atomic_json(manifest_path, manifest)
    print(f"[result] {len(completed_plan)}/{len(manifest['chunks'])} chunks complete")
    if (out_dir / "transcript.txt").exists():
        print(f"[result] corrected transcript: {out_dir / 'transcript.txt'}")
    if not all_done:
        print("[result] run the same command again later to resume remaining chunks")
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("audio", help="Source audio file, e.g. .m4a or .wav")
    parser.add_argument("--gemini-script", default=str(Path(__file__).with_name("gemini.py")),
                        help="Path to the rate-limited gemini.py helper")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Gemini model (default: {DEFAULT_MODEL})")
    parser.add_argument("--chunk-seconds", type=float, default=DEFAULT_CHUNK_SECONDS,
                        help="Chunk duration in seconds (default: 90)")
    parser.add_argument("--overlap-seconds", type=float, default=DEFAULT_OVERLAP_SECONDS,
                        help="Overlap between chunks in seconds (default: 3)")
    parser.add_argument("--min-request-gap", type=float, default=DEFAULT_MIN_REQUEST_GAP,
                        help="Minimum seconds between chunk requests (default: 21)")
    parser.add_argument("--request-budget", type=int, default=DEFAULT_REQUEST_BUDGET,
                        help="Maximum new chunk requests per run (default: 20)")
    parser.add_argument("--rolling-context-chars", type=int,
                        default=DEFAULT_ROLLING_CONTEXT_CHARS,
                        help="Maximum prior transcript context per prompt (default: 4000)")
    parser.add_argument("--output-dir", help="Output directory (default: <audio>_transcription)")
    parser.add_argument("--no-brain", action="store_true", help="Disable Burmese Brain context/corrections")
    parser.add_argument("--plan-only", action="store_true", help="Show chunk/request plan without calling Gemini")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        return run(args)
    except (RuntimeError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

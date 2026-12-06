#!/usr/bin/env python3
"""Chunked Burmese transcription inside the Gemini free-tier quota.

Splits a long audio file into chunks with ffmpeg, transcribes each chunk
with the Brain-wired `gemini.py transcribe`, and merges the results with
corrected timestamps. Designed around the MEASURED free-tier limits of
gemini-3.5-transcribe (2026-12-06):

  - 3 requests / minute        (gemini.py's rate limiter paces this)
  - 10,000 input tokens / min  (~32 tokens per second of audio)
  - 25 requests / DAY          <-- the binding constraint

Strategy: FEWER, LONGER chunks. A 10-minute chunk costs the same
1 daily request as a 1-minute chunk, so the default chunk is 600s:
25 requests/day x 10 min = up to ~4 hours of audio per day.
Short chunks waste the daily budget — do not go below 300s unless a
file is known to come back empty at long lengths.

Quota safety:
  - A local ledger (quota_ledger.json next to the output) counts every
    transcribe request per day and STOPS before request 26.
  - Runs are resumable: chunks already transcribed are skipped, so a
    quota stop loses nothing — rerun tomorrow and it continues.
  - gemini.py itself retries per-minute 429s with backoff and refuses
    to retry a daily-quota 429.

Usage:
  python3 chunk_transcribe.py <audio-file> [-o out.txt] [--chunk 600]
                              [--overlap 5] [--dry-run]

Requires: ffmpeg + ffprobe on PATH, and the Gemini connector helper at
~/workspace/custom-connectors/custom.google-gemini/bin/gemini.py
(override with $GEMINI_PY). Burmese Brain data is applied by gemini.py
itself (context + post-corrections; --no-brain is NOT passed).
"""
import argparse, json, os, pathlib, subprocess, sys, time

GEMINI_PY = os.environ.get(
    "GEMINI_PY",
    os.path.expanduser("~/workspace/custom-connectors/custom.google-gemini/bin/gemini.py"))
DAILY_LIMIT = 25          # measured free-tier cap for gemini-3.5-transcribe
TOKENS_PER_SEC = 32       # Gemini audio input-token rate (approx.)
PER_MIN_TOKEN_LIMIT = 10000


def duration_of(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return float(out.stdout.strip())


def today_key():
    return time.strftime("%Y-%m-%d")


def load_ledger(path):
    try:
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_ledger(path, data):
    pathlib.Path(path).write_text(
        json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def split_chunks(src, workdir, chunk_s, overlap_s):
    """Split with ffmpeg segment muxer; returns [(index, start_s, path)]."""
    workdir.mkdir(parents=True, exist_ok=True)
    pattern = str(workdir / "chunk_%03d.m4a")
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src),
           "-vn", "-ac", "1", "-ar", "16000",
           "-f", "segment", "-segment_time", str(chunk_s),
           "-reset_timestamps", "1", "-c:a", "aac", "-b:a", "48k", pattern]
    subprocess.run(cmd, check=True)
    files = sorted(workdir.glob("chunk_*.m4a"))
    # Note: segment muxer cuts at chunk_s boundaries (no true overlap);
    # overlap is handled at merge time by trimming duplicated lead words
    # is unreliable for ASR text, so we keep hard cuts and record exact
    # boundaries. overlap_s is accepted for CLI compatibility and logged.
    return [(i, i * chunk_s, f) for i, f in enumerate(files)]


def transcribe_chunk(chunk_path):
    """One gemini.py transcribe call = 1 daily request. Returns text."""
    r = subprocess.run(
        [sys.executable, GEMINI_PY, "transcribe", str(chunk_path)],
        capture_output=True, text=True)
    sys.stderr.write(r.stderr)
    if r.returncode != 0:
        return None
    return r.stdout.strip()


def fmt_ts(seconds):
    m, s = divmod(int(seconds), 60)
    return f"[{m:02d}:{s:02d}]"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio")
    ap.add_argument("-o", "--out")
    ap.add_argument("--chunk", type=int, default=600,
                    help="chunk seconds (default 600; do not go below 300)")
    ap.add_argument("--overlap", type=int, default=5,
                    help="accepted for compatibility; cuts are hard (see code)")
    ap.add_argument("--dry-run", action="store_true",
                    help="print the plan and quota cost; make NO API calls")
    args = ap.parse_args()

    src = pathlib.Path(args.audio)
    if not src.is_file():
        sys.exit(f"audio file not found: {src}")
    if not pathlib.Path(GEMINI_PY).is_file():
        sys.exit(f"gemini.py not found at {GEMINI_PY} (set $GEMINI_PY)")

    total = duration_of(src)
    n_chunks = int(total // args.chunk) + (1 if total % args.chunk else 0)
    audio_tokens = int(total * TOKENS_PER_SEC)
    stem = src.stem.replace(" ", "_")
    workdir = pathlib.Path(f"/tmp/chunk_transcribe_{stem}")
    state_path = workdir / "state.json"
    ledger_path = pathlib.Path.home() / ".cache" / "gemini-api" / "quota_ledger.json"
    out_path = pathlib.Path(args.out) if args.out else pathlib.Path(f"{stem}_transcript.txt")

    print(f"file: {src.name}  duration: {total:.0f}s  chunks: {n_chunks} x {args.chunk}s")
    print(f"quota cost: {n_chunks} daily requests (limit {DAILY_LIMIT}/day), "
          f"~{audio_tokens} audio tokens total")
    if args.dry_run:
        print("[dry-run] no API calls made.")
        return 0

    ledger = load_ledger(ledger_path)
    used_today = ledger.get(today_key(), 0)
    state = {}
    if state_path.is_file():
        state = json.loads(state_path.read_text(encoding="utf-8"))
    done = {int(k): v for k, v in state.get("done", {}).items()}
    remaining = [i for i in range(n_chunks) if i not in done]
    print(f"already done: {len(done)}/{n_chunks}; remaining: {len(remaining)}; "
          f"requests used today: {used_today}/{DAILY_LIMIT}")
    if len(remaining) > DAILY_LIMIT - used_today:
        print(f"NOTE: only {DAILY_LIMIT - used_today} requests left today — "
              f"this run will stop at the daily cap and can be resumed tomorrow.")

    chunks = split_chunks(src, workdir / "chunks", args.chunk, args.overlap)

    for idx, start_s, chunk_file in chunks:
        if idx in done:
            continue
        ledger = load_ledger(ledger_path)
        if ledger.get(today_key(), 0) >= DAILY_LIMIT:
            print(f"[quota] daily limit {DAILY_LIMIT} reached — stopping. "
                  f"Rerun tomorrow to resume from chunk {idx}.")
            break
        print(f"[chunk {idx + 1}/{n_chunks}] start {fmt_ts(start_s)} — transcribing...")
        text = transcribe_chunk(chunk_file)
        # Count the request even on failure: the API was still called.
        ledger[today_key()] = ledger.get(today_key(), 0) + 1
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        save_ledger(ledger_path, ledger)
        if text is None:
            print(f"[chunk {idx + 1}] FAILED (see log above) — stopping; "
                  f"completed chunks are saved.")
            break
        done[idx] = {"start": start_s, "text": text}
        state_path.write_text(json.dumps({"done": done}, ensure_ascii=False, indent=1),
                              encoding="utf-8")

    if done:
        lines = []
        for idx in sorted(done):
            lines.append(f"{fmt_ts(done[idx]['start'])} {done[idx]['text']}")
        out_path.write_text("\n\n".join(lines) + "\n", encoding="utf-8")
        print(f"merged transcript ({len(done)}/{n_chunks} chunks) -> {out_path}")
    if len(done) < n_chunks:
        print(f"INCOMPLETE: {len(done)}/{n_chunks} chunks done. Rerun the same "
              f"command to resume (finished chunks are skipped).")
        return 3
    print("COMPLETE.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

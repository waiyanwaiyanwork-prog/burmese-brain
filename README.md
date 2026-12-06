# burmese-brain

Burmese speech knowledge base for Wai Yan Paing's video-editing automation.

**Purpose:** Grow a verified Burmese text + pronunciation dataset on GitHub, then
wire it back into the transcription / podcast-edit process so the system
understands Burmese speech better over time.

> A repo alone does not train a model. This repo is the *memory*.
> The process scripts in `scripts/` are what read that memory before and
> after transcription.

## How it works

1. **Before transcription** — `scripts/build_gemini_context.py` builds a
   context block from `data/lexicon.json` + `data/names.json` and injects it
   into the Gemini transcribe prompt (correct spellings, names, loanwords).
2. **After transcription** — `scripts/apply_corrections.py` applies the
   verified error pairs in `data/corrections.json` to the raw ASR output.
3. **Grow** — every human-corrected line becomes a new entry in
   `data/ground_truth/` + a new correction/lexicon entry. See `GROWTH.md`.

## Baseline (measured, 2026-12-03)

- Model: `gemini-3.5-transcribe`
- Test: Short #1 VO Take 1 (82.3s) vs locked script (ground truth)
- Character similarity: **0.783**
- Goal: raise this number measurably as the dataset grows. No claim
  without a re-run against the same ground truth file.
- **2026-12-06 re-run (wired): context injection alone = no change
  (model ignores it); post-corrections = 0.773 → 0.804** on the same
  method. Full detail: `benchmarks/short1_benchmark.md`. In-sample
  caveat applies — the true test is a new audio file.

## Structure

```
data/
  lexicon.json        English/tech loanwords as spoken in Burmese speech
  corrections.json    Verified ASR error -> correct pairs
  names.json          Person / team / brand names with correct spelling
  ground_truth/       Human-verified lines (never ASR output)
scripts/
  build_gemini_context.py   Build the prompt context block
  apply_corrections.py      Post-correction pass on a transcript file
  validate.py               Validate all data files
  transcribe_chunked.py     Chunked transcription by Manus (adopted
                            2026-12-06, supersedes Muse's chunk script):
                            manifest resume, overlap merge, per-run
                            budget 20, 21s pacing. Default chunk 90s —
                            for podcasts use --chunk-seconds 300
                            (21-min episode = 5 requests, not 15)
GROWTH.md             How to add new entries
```

## Rules

- Ground truth = only what a human (Wai) typed or approved. Never ASR.
- No unreleased client material. Local/released projects only.
- Burmese text in Unicode (never Zawgyi).
- No sentence-ending " ။ " in subtitle/overlay lines (Wai's house rule).

## Status

- v0.1 skeleton — 2026-12-06 — seeded from Short #1 verification run and
  Phoenix Tweet Luna Lynn & KUU ground truth (7 lines typed by Wai).

# Benchmark — Short #1 VO Take 1

Audio: `SHORT1_VO_Take1_2026-12-02.m4a` (82.3s) · Model: `gemini-3.5-transcribe`
Ground truth: `data/ground_truth/short1_vo_take1.json` (locked script)
Method: character-level similarity (difflib), whitespace + punctuation stripped.
All rows measured with the SAME method in the same run, 2026-12-06.

| Run | Similarity |
|---|---|
| 2026-12-03 transcript, no Brain (reported at the time: 0.783) | 0.773 |
| 2026-12-06 raw, Brain context injected into prompt | 0.773 |
| 2026-12-06 after Brain post-corrections (6 replacements) | **0.804** |

## Findings (honest)

1. **Context injection alone changed nothing** — the new raw output was
   identical (similarity 1.000) to the 2026-12-03 transcript. The
   transcribe model ignores the added context, consistent with the
   earlier finding that it ignores timestamp/[unclear] instructions.
2. **Post-corrections work**: +0.031 from 5 verified pairs (6 replacements).
3. This benchmark is **in-sample** — the correction pairs were learned
   from this same file's errors. The real test is a NEW file
   (e.g. Lay & Lunn) where pairs must generalise.
4. Remaining errors are paraphrase-type, not replaceable pairs:
   "Peak ရောက်ရင်" heard as "ပြီးခါရင်", "episode" as "video အဆက်",
   light rewording in slides 6–7. Not added to corrections — adding
   them would overfit this benchmark.

## Wiring

`gemini.py transcribe` now loads this repo automatically
(`~/workspace/burmese-brain/data/`): context injection (kept, harmless)
+ post-corrections (the part that measurably helps).
Disable: `--no-brain` or `BURMESE_BRAIN=0`.

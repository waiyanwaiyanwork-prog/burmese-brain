# How this dataset grows

Every finished episode / VO session adds knowledge. The loop:

1. **Transcribe** with the current context block
   (`scripts/build_gemini_context.py`).
2. **Human check** — Wai (or Muse against Wai's typed lines) corrects
   the transcript. Human-corrected text only; never feed raw ASR back in.
3. **Extract** from each correction session:
   - new ASR error pair → `data/corrections.json`
   - new loanword / spoken term → `data/lexicon.json` (add `heard_as`
     when ASR produced a wrong form)
   - new person / programme name → `data/names.json`
   - full verified lines → new file in `data/ground_truth/`
4. **Validate** — `python3 scripts/validate.py` must PASS.
5. **Measure** — re-run the Short #1 benchmark and record the new
   similarity next to the 0.783 baseline in the README. Growth is only
   real when the number moves.

## Seed sources (v0.1)

- Short #1 VO Take 1 verification run, 2026-12-03 (8 locked lines, 5 known errors)
- Phoenix Tweet Luna Lynn & KUU — 7 lines typed by Wai, 2026-11-25

## Next seeds queued

- Lay & Lunn labelling sheet (180 bins) — corrections from that pass
- Phoenix Tweet episodes 1–4 (Dec 2026) transcripts after human check

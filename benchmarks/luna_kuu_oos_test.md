# Out-of-sample test — Phoenix Tweet Luna Lynn & KUU windows

Date: 2026-12-06 · Model: `gemini-3.5-transcribe`
Audio: 7 windows (16–40s) cut 2026-11-25 from the episode audio.
Ground truth: 7 lines typed by Wai himself (2026-11-25) —
`data/ground_truth/phoenix_tweet_luna_kuu.json`.
These files were NOT used to build corrections.json (pairs came from
Short #1), so this is a genuine out-of-sample test for corrections.
Lexicon/names did include Camp/Roster/By One from these lines.

## Result: Brain ON vs Brain OFF

Completed pairs (4 of 7): **ON output identical to OFF in every pair.**
Corrections applied: **0** in all runs. Context injection: no effect
(same finding as the Short #1 benchmark — the transcribe model
ignores prompt context).

3 ON runs (w3, w6, w7) were blocked by Gemini free-tier quota
(HTTP 429, 3 requests/min for this model) and were NOT retried.

## Line recovery vs ground truth

| Window | GT line (short) | Recovered? | Notes |
|---|---|---|---|
| w1 0:50 | Camp မှာ အညစ်ပတ်ဆုံးကဘယ်သူလဲ | Substance ✓ | "Camp" heard as **ကံမ** (phonetic) in BOTH modes |
| w2 1:58 | Roster question | ✗ | Empty output in both modes |
| w3 2:30 | Cheer လုပ်မယ် | ? | OFF empty; ON blocked by 429 |
| w4 4:08 | Coach … By One ချမယ် | Substance ✓ | by one / coach lowercased; "တီးပေးရတယ်" heard as "ကြုံပေးရတယ်" |
| w5 5:15 | စုံ စွမ် စိ chant | ✗ | Only "Okay." in both modes |
| w6 3:08 | …ဆိုလို့ရှိရင် JAYY ပေါ့ | Partial ✓ (OFF only) | "JAYY" heard as **ဂျေး**; ON blocked by 429 |
| w7 1:32 | ဟုတ်လို့လား … ဟုတ်ရဲ့လား | ? | OFF empty; ON blocked by 429 |

## Candidate corrections (NOT added — need Wai's judgement)

- `ကံမ` → `Camp` — risky: ကံမ could be a real word elsewhere.
  Safer scoped form: `ကံမမှာ` / context-bound only.
- `ဂျေး` → `JAYY` — name-specific; plausible in Phoenix Tweet context only.

## Conclusions

1. Post-corrections only help when the error is a known, repeatable
   pair. New speakers/episodes produce NEW phonetic errors first —
   the dataset must grow from each episode's human check, as planned.
2. Context injection into this model is not a working lever. Future
   effort goes to: (a) post-correction growth, (b) trying a general
   model (flash) with context for a comparison, (c) chunking —
   several windows returned empty at 16–40s while a longer window
   recovered the same lines in the 2026-11-27 audit.
3. Free-tier quota (3 req/min, 10k input tokens/min) is a real
   production limit for podcast-length work — batch runs must pace
   at ≤3 requests/min.

# Out-of-sample test — Phoenix Tweet Luna Lynn & KUU windows

Date: 2026-12-06 · Model: `gemini-3.5-transcribe`
Audio: 7 windows (16–40s) cut 2026-11-25 from the episode audio.
Ground truth: 7 lines typed by Wai himself (2026-11-25) —
`data/ground_truth/phoenix_tweet_luna_kuu.json`.
These files were NOT used to build corrections.json (pairs came from
Short #1), so this is a genuine out-of-sample test for corrections.
Lexicon/names did include Camp/Roster/By One from these lines.

## Result: Brain ON vs Brain OFF

Completed pairs (7 of 7, after retry 2026-12-06 ~15:00 MMT):
**ON output identical to OFF in every pair.**
Corrections applied: **0** in all runs. Context injection: no effect
(same finding as the Short #1 benchmark — the transcribe model
ignores prompt context).

The 3 ON runs blocked earlier by Gemini free-tier quota
(w3, w6, w7) were completed on the scheduled retry after the
quota reset — no 429 on the retry.

### Retry detail (2026-12-06, Brain ON, gemini-3.5-transcribe)

- **w3 (2:30)** — ON: empty output (`finishReason=STOP`, no text).
  Same as OFF (empty). No difference, no corrections fired.
- **w6 (3:08)** — ON: non-empty. Corrections applied: **0**.
  Full ON text: "အေး အရောင်ဆုံးတင်မိတ်ကပ် ဘယ်လိုလဲ အရောင်တဲ့သူ ရှေ့ကို မရှိတာလား မသိတာလား မသိဘူးနော် ဟိုလည်းအိပ်ဝါး မသိတော့ဘူး ရတာကိုမသိဘူး ဒါပေမဲ့ အဲ့လို ဒီလို အတည့်အိပ်လို့ရှိရင် ဒီလို တစ်စောင်းဖြစ်သွားတာဆိုရင်တော့ ဂျေးပေါ့ အိပ်လို့ရှိရင် အဲ့ဒါပဲရှိတယ် အရောင်တဲ့သူတော့ မရှိဘူး အရောင်တဲ့သူတော့ မရှိဘူးနော်"
  The ground-truth segment is recovered in substance, with
  **ဂျေး** again where ground truth has **JAYY** — the same
  phonetic error as OFF. No correction fired (pair is not in
  corrections.json).
- **w7 (1:32)** — ON: empty output (`finishReason=STOP`, no text).
  Same as OFF (empty). No difference, no corrections fired.

## Line recovery vs ground truth

| Window | GT line (short) | Recovered? | Notes |
|---|---|---|---|
| w1 0:50 | Camp မှာ အညစ်ပတ်ဆုံးကဘယ်သူလဲ | Substance ✓ | "Camp" heard as **ကံမ** (phonetic) in BOTH modes |
| w2 1:58 | Roster question | ✗ | Empty output in both modes |
| w3 2:30 | Cheer လုပ်မယ် | ✗ | Empty in BOTH modes (ON retry 2026-12-06) |
| w4 4:08 | Coach … By One ချမယ် | Substance ✓ | by one / coach lowercased; "တီးပေးရတယ်" heard as "ကြုံပေးရတယ်" |
| w5 5:15 | စုံ စွမ် စိ chant | ✗ | Only "Okay." in both modes |
| w6 3:08 | …ဆိုလို့ရှိရင် JAYY ပေါ့ | Partial ✓ | "JAYY" heard as **ဂျေး** in BOTH modes (ON retry reproduced it) |
| w7 1:32 | ဟုတ်လို့လား … ဟုတ်ရဲ့လား | ✗ | Empty in BOTH modes (ON retry 2026-12-06) |

## Candidate corrections (need Wai's judgement)

- `ကံမ` → `Camp` — **clarified by Wai 2026-12-06**: "Camp" is
  the team's esports training camp (not a player name) — an
  English loanword that stays in Latin script. The scoped pair
  `ကံမမှာ` → `Camp မှာ` was **added to corrections.json**
  (pair #7, source luna_kuu_oos_w1, verified 2026-12-06) and
  test-fired: ကံမမှာ အညစ်ပတ်ဆုံးကဘယ်သူလဲ → Camp မှာ
  အညစ်ပတ်ဆုံးကဘယ်သူလဲ, matching ground truth exactly. The bare
  form `ကံမ` was deliberately NOT added — it can be a real
  Burmese word in other contexts.
- `ဂျေး` → `JAYY` — **CONFIRMED by Wai 2026-12-06**: JAYY is a
  player's name (pronounced "JAYY") that must stay in Latin
  script — it cannot be written in Burmese. **Added to
  corrections.json** (pair #6, source luna_kuu_oos_w6, verified
  2026-12-06) and test-fired via scripts/apply_corrections.py:
  the w6 sentence's ဂျေးပေါ့ correctly becomes JAYYပေါ့.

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

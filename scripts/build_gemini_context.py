#!/usr/bin/env python3
"""Build the context block to inject into the Gemini transcribe prompt.

Usage:
  python3 scripts/build_gemini_context.py
Prints a Burmese/English context block built from lexicon + names.
Paste it into the transcribe prompt BEFORE the audio is sent.
"""
import json, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

def load(name):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))

def main():
    lex = load("lexicon.json")["terms"]
    names = load("names.json")["names"]
    lines = [
        "CONTEXT — Burmese speech with English loanwords (Wai Yan Paing's work):",
        "",
        "Keep these terms in Latin spelling exactly as written when spoken:",
        ", ".join(sorted({t["term"] for t in lex})),
        "",
        "Names — use these exact spellings:",
        ", ".join(n["name"] for n in names),
        "",
        "Known ASR traps (do NOT write these):",
    ]
    for t in lex:
        for h in t.get("heard_as", []):
            lines.append(f"- '{h}' usually means '{t['term']}'")
    lines += ["", "Never invent words or brand names that were not spoken.",
              "If a word is unclear, write [unclear] instead of guessing."]
    print("\n".join(lines))

if __name__ == "__main__":
    main()

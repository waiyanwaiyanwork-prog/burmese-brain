#!/usr/bin/env python3
"""Apply verified corrections from data/corrections.json to a transcript.

Usage:
  python3 scripts/apply_corrections.py <transcript.txt> [-o out.txt]
Prints the corrected text to stdout when -o is not given, and reports
how many replacements were made (to stderr).
"""
import json, sys, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

def main():
    if len(sys.argv) < 2:
        sys.exit("usage: apply_corrections.py <transcript.txt> [-o out.txt]")
    src = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
    data = json.loads((ROOT / "data" / "corrections.json").read_text(encoding="utf-8"))
    out, total = src, 0
    for c in data["corrections"]:
        n = out.count(c["wrong"])
        if n:
            out = out.replace(c["wrong"], c["correct"])
            total += n
            print(f"  {c['wrong']!r} -> {c['correct']!r}  x{n}", file=sys.stderr)
    print(f"total replacements: {total}", file=sys.stderr)
    if "-o" in sys.argv:
        pathlib.Path(sys.argv[sys.argv.index("-o") + 1]).write_text(out, encoding="utf-8")
    else:
        print(out)

if __name__ == "__main__":
    main()

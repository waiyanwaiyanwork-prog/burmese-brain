#!/usr/bin/env python3
"""Validate all data files: JSON parses, required fields present, no duplicates."""
import json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
errors = []

def check(path, key, fields):
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        errors.append(f"{path.name}: JSON error {e}")
        return
    seen = set()
    for i, item in enumerate(d.get(key, [])):
        for f in fields:
            if f not in item:
                errors.append(f"{path.name}[{i}]: missing '{f}'")
        k = item.get(fields[0])
        if k in seen:
            errors.append(f"{path.name}: duplicate '{k}'")
        seen.add(k)

check(ROOT / "data/lexicon.json", "terms", ["term"])
check(ROOT / "data/corrections.json", "corrections", ["wrong", "correct"])
check(ROOT / "data/names.json", "names", ["name"])
for p in sorted((ROOT / "data/ground_truth").glob("*.json")):
    try:
        json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        errors.append(f"{p.name}: JSON error {e}")

if errors:
    print("FAIL"); [print(" -", e) for e in errors]; sys.exit(1)
print("PASS — all data files valid")

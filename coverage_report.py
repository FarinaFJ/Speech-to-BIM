"""Measure how much affix stripping reduces fingerspelling.

Usage:
    python coverage_report.py test_sentences.csv affix_sentences.csv

Each CSV needs a "sentence" column. The script uses bim_map and
build_video_playlist straight from main.py, so the numbers
match what the app really does. For every sentence it runs the matcher with
affix stripping off and on and reports:

    words          words in the sentence
    fs_words       words fingerspelled (no sign found)
    letters        letter clips played
    clips          total clips in the video sequence (signs + letters)
    sign_coverage  share of words shown with a real sign

Results are printed and saved to results/coverage_per_sentence.csv and
results/coverage_summary.csv.
"""

import argparse
import ast
import csv
import os
import re

import malay_affix


def load_matcher(app_path):
    """Pull bim_map and build_video_playlist out of the app without running Streamlit."""
    with open(app_path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    nodes = [
        n for n in tree.body
        if (isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "bim_map" for t in n.targets))
        or (isinstance(n, ast.FunctionDef) and n.name == "build_video_playlist")
    ]
    if len(nodes) != 2:
        raise SystemExit(f"Could not find bim_map and build_video_playlist in {app_path}")
    ns = {"re": re, "os": os, "malay_affix": malay_affix}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), app_path, "exec"), ns)
    return ns["bim_map"], ns["build_video_playlist"]


def clean(text):
    text = re.sub(r"[^\w\s-]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def fingerspelled_words(text, bim_map, use_affix):
    """Words left over after the same longest-match-first lookup the app uses."""
    t = clean(text)
    if use_affix:
        t, _ = malay_affix.replace_with_roots(t, bim_map)
    for key in sorted(bim_map, key=len, reverse=True):
        for m in re.finditer(r"(?<!\w)" + re.escape(key) + r"(?!\w)", t):
            s, e = m.span()
            t = t[:s] + " " * (e - s) + t[e:]
    return [w for w in t.split() if re.search(r"[a-z]", w)]


def measure(sentence, bim_map, build, use_affix):
    playlist = build(sentence, use_affix_stripping=use_affix)
    letters = sum(1 for label, _ in playlist if label.startswith("Letter "))
    words = len(clean(sentence).split())
    fs = fingerspelled_words(sentence, bim_map, use_affix)
    return {
        "words": words,
        "fs_words": len(fs),
        "letters": letters,
        "clips": len(playlist),
        "signs": " ".join(l.replace(" ", "_") if not l.startswith("Letter ") else l[-1] for l, _ in playlist),
        "fingerspelled": " ".join(fs),
    }


def main():
    p = argparse.ArgumentParser(description="Fingerspelling before/after affix stripping")
    p.add_argument("csv", nargs="+", help="CSV files with a 'sentence' column")
    p.add_argument("--app", default="main.py")
    p.add_argument("--out-dir", default="results")
    args = p.parse_args()

    bim_map, build = load_matcher(args.app)
    os.makedirs(args.out_dir, exist_ok=True)

    per_sentence, summary = [], []
    for path in args.csv:
        with open(path, newline="", encoding="utf-8-sig") as f:
            sentences = [r["sentence"].strip() for r in csv.DictReader(f) if r.get("sentence", "").strip()]
        totals = {}
        for mode, use_affix in (("before", False), ("after", True)):
            t = {"words": 0, "fs_words": 0, "letters": 0, "clips": 0}
            for s in sentences:
                m = measure(s, bim_map, build, use_affix)
                for k in t:
                    t[k] += m[k]
                per_sentence.append({"set": os.path.basename(path), "mode": mode, "sentence": s, **m})
            totals[mode] = t
            summary.append({
                "set": os.path.basename(path),
                "mode": mode,
                "sentences": len(sentences),
                **t,
                "fingerspelled_word_rate_%": round(100 * t["fs_words"] / t["words"], 1),
                "sign_coverage_%": round(100 * (t["words"] - t["fs_words"]) / t["words"], 1),
            })

        b, a = totals["before"], totals["after"]
        print(f"\n{os.path.basename(path)}  ({len(sentences)} sentences, {b['words']} words)")
        print(f"  fingerspelled words : {b['fs_words']:4d} -> {a['fs_words']:4d}"
              f"   ({100*b['fs_words']/b['words']:.1f}% -> {100*a['fs_words']/a['words']:.1f}% of words)")
        print(f"  letter clips        : {b['letters']:4d} -> {a['letters']:4d}")
        print(f"  total clips played  : {b['clips']:4d} -> {a['clips']:4d}")

    for name, rows in (("coverage_per_sentence.csv", per_sentence), ("coverage_summary.csv", summary)):
        with open(os.path.join(args.out_dir, name), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    print(f"\nWrote {args.out_dir}/coverage_per_sentence.csv and coverage_summary.csv")


if __name__ == "__main__":
    main()

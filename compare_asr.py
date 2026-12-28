"""Compare Google STT and Whisper on the same WAV recordings.

Usage:
    python compare_asr.py --refs recordings/references.csv

references.csv needs the columns  file, reference  and may also have
speaker, condition  (for example quiet / noisy). The file column is a path
relative to the CSV's folder.

For every recording and engine it records the hypothesis, WER, substitutions,
deletions, insertions, latency (seconds) and real-time factor (latency divided
by audio length). It writes:
    results/per_sentence.csv   one row per recording per engine
    results/summary.csv        totals per engine, and per engine and condition
and prints the summary, including the relative error reduction (RER) of
Whisper against Google.

WER here is corpus WER: (S + D + I) / number of reference words, summed over
all sentences in the group, not the mean of per-sentence WERs.
"""

import argparse
import csv
import os
import re
import statistics
import time
from collections import defaultdict

import speech_recognition as sr
from jiwer import process_words

import asr_engines


def wer_text(text):
    """Normalise both reference and hypothesis the same way before scoring.

    Lower-case, drop punctuation, and treat hyphens as spaces so that
    "sama-sama" and "sama sama" score the same.
    """
    text = re.sub(r"[^\w\s]", " ", text.lower().replace("-", " "))
    return re.sub(r"\s+", " ", text).strip()


def score(reference, hypothesis):
    ref = wer_text(reference)
    hyp = wer_text(hypothesis)
    n = len(ref.split())
    if not hyp:  # failed or empty transcript: every reference word is deleted
        return {"S": 0, "D": n, "I": 0, "H": 0, "N": n}
    m = process_words(ref, hyp)
    return {
        "S": m.substitutions,
        "D": m.deletions,
        "I": m.insertions,
        "H": m.hits,
        "N": n,
    }


def read_refs(path):
    base = os.path.dirname(os.path.abspath(path))
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if not row.get("file") or not row.get("reference", "").strip():
                continue
            rows.append(
                {
                    "file": row["file"],
                    "path": os.path.join(base, row["file"]),
                    "reference": row["reference"].strip(),
                    "speaker": (row.get("speaker") or "").strip() or "-",
                    "condition": (row.get("condition") or "").strip() or "-",
                }
            )
    return rows


def run_google(recognizer, audio):
    start = time.perf_counter()
    try:
        text = asr_engines.transcribe_google(recognizer, audio)
        error = ""
    except sr.UnknownValueError:
        text, error = "", "unclear"
    except Exception as e:  # RequestError, timeout
        text, error = "", f"failed: {e}"
    return text, time.perf_counter() - start, error


def run_whisper(model, audio):
    start = time.perf_counter()
    try:
        text = asr_engines.transcribe_whisper(model, audio)
        error = "" if text else "unclear"
    except Exception as e:
        text, error = "", f"failed: {e}"
    return text, time.perf_counter() - start, error


def summarise(results, keys):
    groups = defaultdict(list)
    for r in results:
        groups[tuple(r[k] for k in keys)].append(r)
    out = []
    for key, rows in sorted(groups.items()):
        S = sum(r["S"] for r in rows)
        D = sum(r["D"] for r in rows)
        I = sum(r["I"] for r in rows)
        N = sum(r["N"] for r in rows)
        lat = [r["latency_s"] for r in rows if not r["error"].startswith("failed")]
        rtf = [r["rtf"] for r in rows if not r["error"].startswith("failed")]
        entry = dict(zip(keys, key))
        entry.update(
            {
                "sentences": len(rows),
                "ref_words": N,
                "S": S,
                "D": D,
                "I": I,
                "WER_%": round(100 * (S + D + I) / N, 2) if N else "",
                "mean_latency_s": round(statistics.mean(lat), 3) if lat else "",
                "median_latency_s": round(statistics.median(lat), 3) if lat else "",
                "mean_RTF": round(statistics.mean(rtf), 3) if rtf else "",
                "failed": sum(1 for r in rows if r["error"].startswith("failed")),
                "unclear": sum(1 for r in rows if r["error"] == "unclear"),
            }
        )
        out.append(entry)
    return out


def write_csv(path, rows):
    if not rows:
        return
    fields = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def print_table(rows):
    cols = ["engine", "condition", "sentences", "WER_%", "S", "D", "I",
            "mean_latency_s", "mean_RTF", "failed"]
    cols = [c for c in cols if any(c in r for r in rows)]
    widths = {c: max(len(c), *(len(str(r.get(c, ""))) for r in rows)) for c in cols}
    print("  ".join(c.ljust(widths[c]) for c in cols))
    for r in rows:
        print("  ".join(str(r.get(c, "")).ljust(widths[c]) for c in cols))


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--refs", required=True, help="CSV with file,reference[,speaker,condition]")
    p.add_argument("--out-dir", default="results")
    p.add_argument("--engines", default="google,whisper",
                   help="comma-separated: google, whisper (default both)")
    p.add_argument("--whisper-model", default=asr_engines.WHISPER_MODEL_SIZE,
                   help="tiny, base, small, medium ... (default small, as in the app)")
    args = p.parse_args()

    engines = [e.strip() for e in args.engines.split(",") if e.strip()]
    rows = read_refs(args.refs)
    if not rows:
        raise SystemExit(f"No usable rows in {args.refs}")
    os.makedirs(args.out_dir, exist_ok=True)

    recognizer = sr.Recognizer()
    recognizer.operation_timeout = asr_engines.GOOGLE_TIMEOUT_S

    model = None
    if "whisper" in engines:
        print(f"Loading Whisper '{args.whisper_model}' (first run downloads it)...")
        t = time.perf_counter()
        model = asr_engines.load_whisper_model(size=args.whisper_model)
        print(f"  loaded in {time.perf_counter() - t:.1f} s (not counted in latency)")
        # Warm-up so the first sentence isn't penalised by one-off start-up cost
        with sr.AudioFile(rows[0]["path"]) as src:
            asr_engines.transcribe_whisper(model, recognizer.record(src))

    results = []
    for i, row in enumerate(rows, 1):
        with sr.AudioFile(row["path"]) as src:
            audio = recognizer.record(src)
        duration = len(audio.frame_data) / (audio.sample_rate * audio.sample_width)
        for engine in engines:
            if engine == "google":
                hyp, latency, error = run_google(recognizer, audio)
            elif engine == "whisper":
                hyp, latency, error = run_whisper(model, audio)
            else:
                raise SystemExit(f"Unknown engine: {engine}")
            s = score(row["reference"], hyp)
            results.append(
                {
                    "file": row["file"],
                    "speaker": row["speaker"],
                    "condition": row["condition"],
                    "engine": engine,
                    "reference": row["reference"],
                    "hypothesis": hyp,
                    "WER_%": round(100 * (s["S"] + s["D"] + s["I"]) / s["N"], 2) if s["N"] else "",
                    **s,
                    "audio_s": round(duration, 3),
                    "latency_s": round(latency, 3),
                    "rtf": round(latency / duration, 3) if duration else "",
                    "error": error,
                }
            )
            print(f"[{i}/{len(rows)}] {engine:7s} {latency:5.2f}s  {hyp or '(' + error + ')'}")

    write_csv(os.path.join(args.out_dir, "per_sentence.csv"), results)
    by_engine = summarise(results, ["engine"])
    by_condition = summarise(results, ["engine", "condition"])
    for r in by_engine:
        r["condition"] = "ALL"
    summary = by_engine + by_condition
    write_csv(os.path.join(args.out_dir, "summary.csv"), summary)

    print("\nSummary")
    print_table(summary)

    wers = {r["engine"]: r["WER_%"] for r in by_engine}
    if isinstance(wers.get("google"), float) and isinstance(wers.get("whisper"), float) and wers["google"]:
        rer = 100 * (wers["google"] - wers["whisper"]) / wers["google"]
        print(f"\nRER of Whisper vs Google: {rer:+.1f}% "
              "(positive = Whisper makes fewer errors, negative = more)")
    print(f"\nWrote {args.out_dir}/per_sentence.csv and {args.out_dir}/summary.csv")


if __name__ == "__main__":
    main()

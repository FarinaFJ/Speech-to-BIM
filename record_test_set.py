"""Record the test sentences as WAV files for compare_asr.py.

Usage (run once per speaker per room):
    python record_test_set.py --speaker s1 --condition quiet
    python record_test_set.py --speaker s1 --condition noisy

Each sentence from test_sentences.csv is shown; press Enter, then say it.
After each take: Enter keeps it, r records it again, s skips it, q quits.
Files go to recordings/<speaker>_<condition>_<id>.wav and a row is added to
recordings/references.csv. Re-running skips sentences already recorded.

Recording uses the same microphone settings as the app (0.6 s noise
calibration, 5 s wait for speech).
"""

import argparse
import csv
import os

import speech_recognition as sr


def load_sentences(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [(r["id"].strip(), r["sentence"].strip()) for r in csv.DictReader(f)
                if r.get("sentence", "").strip()]


def main():
    p = argparse.ArgumentParser(description="Record test sentences as WAV files")
    p.add_argument("--speaker", required=True, help="e.g. s1")
    p.add_argument("--condition", required=True, help="e.g. quiet or noisy")
    p.add_argument("--sentences", default="test_sentences.csv")
    p.add_argument("--out-dir", default="recordings")
    args = p.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    refs_path = os.path.join(args.out_dir, "references.csv")
    new_file = not os.path.exists(refs_path)

    r = sr.Recognizer()
    sentences = load_sentences(args.sentences)
    print(f"{len(sentences)} sentences. Speaker={args.speaker}, condition={args.condition}\n")

    with sr.Microphone() as source, open(refs_path, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if new_file:
            writer.writerow(["file", "reference", "speaker", "condition"])

        for sid, sentence in sentences:
            name = f"{args.speaker}_{args.condition}_{sid}.wav"
            path = os.path.join(args.out_dir, name)
            if os.path.exists(path):
                continue
            while True:
                print(f"[{sid}]  {sentence}")
                input("  Press Enter, then speak... ")
                r.adjust_for_ambient_noise(source, duration=0.6)
                try:
                    audio = r.listen(source, timeout=5, phrase_time_limit=10)
                except sr.WaitTimeoutError:
                    print("  No speech heard, try again.")
                    continue
                choice = input("  Enter = keep, r = redo, s = skip, q = quit: ").strip().lower()
                if choice == "r":
                    continue
                if choice == "q":
                    return
                if choice != "s":
                    with open(path, "wb") as wav:
                        wav.write(audio.get_wav_data())
                    writer.writerow([name, sentence, args.speaker, args.condition])
                    f.flush()
                    print(f"  saved {path}")
                break

    print(f"\nDone. References are in {refs_path}")


if __name__ == "__main__":
    main()

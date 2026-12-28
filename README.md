# Speech-to-BIM Translation System

A real-time system that turns spoken or typed Malay into Bahasa Isyarat Malaysia (BIM, Malaysian Sign Language) videos. It was developed as a final year project at Universiti Tun Hussein Onn Malaysia (UTHM).

## How it works

1. **Speech recognition.** The microphone audio is transcribed by Google Speech Recognition (`ms-MY`). If Google can't be reached, returns an error or takes longer than 8 seconds, faster-whisper transcribes the same audio offline.
2. **Text processing.** The text is cleaned and matched to the sign vocabulary, longest phrase first, so "terima kasih" is shown as one sign.
3. **Affix stripping.** A word with no sign of its own is reduced to its root if the root has a sign, for example "makanan" to "makan".
4. **Fingerspelling.** Any word that still has no sign is spelled letter by letter.
5. **Video output.** The sign clips play one after another in the browser, in the order the words were spoken.

The vocabulary has 44 word and phrase signs and 26 alphabet signs.

## Sign videos

**The sign videos are not included in this repository. They are available on request** by opening an issue here.

Without them the app still starts and recognises speech, but it shows a "Missing video file" message instead of the signs. The file names it expects are listed in [`video_db/README.md`](video_db/README.md).

## Files

| File | Purpose |
|---|---|
| `main.py` | The Streamlit app: interface, sign vocabulary, matching and video player |
| `asr_engines.py` | Google and Whisper speech recognition, and the fallback rule |
| `malay_affix.py` | Malay affix stripping |
| `record_test_set.py` | Records the test sentences as WAV files |
| `compare_asr.py` | Compares Google and Whisper by word error rate and latency |
| `coverage_report.py` | Counts fingerspelled words with affix stripping off and on |
| `test_sentences.csv` | 30 test sentences |
| `affix_sentences.csv` | 20 test sentences with affixed words |
| `requirements.txt` | Python packages |

## Installation

You need Python 3.10 or newer and a microphone. The system was developed and tested on Windows.

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Download the offline Whisper model once while you are online (about 480 MB):

```
python -c "import asr_engines; asr_engines.load_whisper_model()"
```

## Run the app

```
streamlit run main.py
```

Press the microphone and speak in Malay, or type a phrase. To test the offline engine, turn off Wi-Fi first.

When Google is used, the recorded audio is sent to Google's online service. Whisper runs entirely on your computer.

## Run the tests

Sign coverage, which needs no microphone or videos:

```
python coverage_report.py test_sentences.csv affix_sentences.csv
```

Speech recognition comparison:

```
python record_test_set.py --speaker s1 --condition quiet
python compare_asr.py --refs recordings/references.csv
```

Results are saved in the `results` folder.

## Limitations

- Signs follow the spoken Malay word order, not BIM grammar.
- Words outside the vocabulary are fingerspelled.
- A few affixed words can match a root with a different meaning, such as "keadaan" to "ada".

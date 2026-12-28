"""Speech recognition engines for the BIM Speech-to-Sign Translator.

Google Speech Recognition (ms-MY) is the primary engine. faster-whisper runs
offline as a fallback when Google cannot be reached, returns an error or
times out. Both main.py and compare_asr.py use this module, so the live app
and the evaluation run exactly the same settings.
"""

import logging
import re
import time

import numpy as np
import speech_recognition as sr

log = logging.getLogger("asr")

# ---- Settings (shared by the app and the comparison script) ----
GOOGLE_LANGUAGE = "ms-MY"
GOOGLE_TIMEOUT_S = 8  # give up on Google after this many seconds

WHISPER_MODEL_SIZE = "small"
WHISPER_DEVICE = "cpu"
WHISPER_COMPUTE_TYPE = "int8"
WHISPER_LANGUAGE = "ms"
WHISPER_BEAM_SIZE = 5
WHISPER_SAMPLE_RATE = 16000


def normalise_text(text):
    """Lower-case, drop punctuation (keep hyphens) and collapse spaces.

    Whisper returns capitals and punctuation ("Saya tak faham."), Google ms-MY
    normally does not. This makes Whisper's output look like Google's.
    """
    text = re.sub(r"[^\w\s-]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def whisper_installed():
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        return False
    return True


def load_whisper_model(
    size=WHISPER_MODEL_SIZE, device=WHISPER_DEVICE, compute_type=WHISPER_COMPUTE_TYPE
):
    """Load faster-whisper. The model downloads (~480 MB for "small") on first use."""
    from faster_whisper import WhisperModel

    start = time.perf_counter()
    model = WhisperModel(size, device=device, compute_type=compute_type)
    log.info("Whisper '%s' loaded in %.1f s", size, time.perf_counter() - start)
    return model


def audio_to_whisper_input(audio):
    """Convert SpeechRecognition AudioData to 16 kHz mono float32, as Whisper expects."""
    raw = audio.get_raw_data(convert_rate=WHISPER_SAMPLE_RATE, convert_width=2)
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def transcribe_google(recognizer, audio):
    """Google Speech Recognition, ms-MY. Raises sr.UnknownValueError / sr.RequestError."""
    if not recognizer.operation_timeout:
        recognizer.operation_timeout = GOOGLE_TIMEOUT_S
    return recognizer.recognize_google(audio, language=GOOGLE_LANGUAGE)


def transcribe_whisper(model, audio):
    """Transcribe with faster-whisper. audio: AudioData, float32 array or file path."""
    if isinstance(audio, sr.AudioData):
        audio = audio_to_whisper_input(audio)
    segments, _info = model.transcribe(
        audio,
        language=WHISPER_LANGUAGE,
        beam_size=WHISPER_BEAM_SIZE,
        vad_filter=True,  # skip silence, which cuts hallucinated words
        condition_on_previous_text=False,  # short phrases; avoids repeated text
    )
    # segments is a generator: joining it is what actually runs the model
    return normalise_text(" ".join(s.text for s in segments))


def transcribe_with_fallback(
    recognizer, audio, whisper_loader=load_whisper_model, on_fallback=None
):
    """Try Google first and fall back to Whisper if Google fails.

    Returns (text, engine) where engine is "google" or "whisper".

    Fallback rule: Whisper is used when Google raises RequestError (no internet,
    service down, quota, bad key) or any other error such as a timeout. If Google
    answers but cannot understand the speech (UnknownValueError), that is passed
    on unchanged, because the audio itself is the problem.

    Raises sr.UnknownValueError / sr.RequestError just like recognize_google, so
    the caller's existing error handling keeps working.
    """
    try:
        start = time.perf_counter()
        text = transcribe_google(recognizer, audio)
        log.info("ASR engine=google latency=%.2fs", time.perf_counter() - start)
        return text, "google"
    except sr.UnknownValueError:
        raise
    except Exception as google_error:  # RequestError, timeout, anything else
        reason = google_error

    log.warning("Google STT failed (%s); falling back to Whisper", reason)
    if on_fallback is not None:
        on_fallback(reason)

    try:
        model = whisper_loader()
    except ImportError as e:
        raise sr.RequestError(
            f"Google failed ({reason}) and faster-whisper is not installed"
        ) from e
    except Exception as e:
        raise sr.RequestError(
            f"Google failed ({reason}) and Whisper could not load: {e}"
        ) from e

    try:
        start = time.perf_counter()
        text = transcribe_whisper(model, audio)
        log.info("ASR engine=whisper latency=%.2fs", time.perf_counter() - start)
    except Exception as e:
        raise sr.RequestError(f"Google failed ({reason}) and Whisper failed: {e}") from e

    if not text:
        raise sr.UnknownValueError()
    return text, "whisper"

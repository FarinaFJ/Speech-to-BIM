import base64
import json
import logging
import os
import re
import time

from jiwer import process_words
import pyttsx3
import speech_recognition as sr
import streamlit as st

import asr_engines  # Google STT (primary) + offline Whisper fallback
import malay_affix  # root lookup for affixed words (makanan -> makan)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")

# 1. Mapping Database (Malay Vocabulary -> video_db/words/)
bim_map = {
    "ada": "ada.mp4",
    "apa": "apa.mp4",
    "assalamualaikum": "assalamualaikum.mp4",
    "atau": "atau.mp4",
    "awak": "awak.mp4",
    "belajar": "belajar.mp4",
    "bila": "bila.mp4",
    "boleh": "boleh.mp4",
    "bukan": "bukan.mp4",
    "dan": "dan.mp4",
    "datang": "datang.mp4",
    "dengan": "dengan.mp4",
    "esok": "esok.mp4",
    "faham": "faham.mp4",
    "gembira": "gembira.mp4",
    "hari ini": "hari_ini.mp4",
    "ini": "ini.mp4",
    "itu": "itu.mp4",
    "jumpa": "jumpa.mp4",
    "kenapa": "kenapa.mp4",
    "maaf": "maaf.mp4",
    "makan": "makan.mp4",
    "mana": "mana.mp4",
    "nama": "nama.mp4",
    "pergi": "pergi.mp4",
    "rumah": "rumah.mp4",
    "sama-sama": "sama_sama.mp4",
    "sama sama": "sama_sama.mp4",
    "saya": "saya.mp4",
    "sekarang": "sekarang.mp4",
    "siapa": "siapa.mp4",
    "suka": "suka.mp4",
    "tahu": "tahu.mp4",
    "tak boleh": "tak_boleh.mp4",
    "tak faham": "tak_faham.mp4",
    "tak suka": "tak_suka.mp4",
    "tak tahu": "tak_tahu.mp4",
    "terima kasih": "terima_kasih.mp4",
    "tolong": "tolong.mp4",
    "umur": "umur.mp4",
    "waalaikumsalam": "waalaikumsalam.mp4",
    "apa khabar": "apa_khabar.mp4",
    "khabar baik": "khabar_baik.mp4",
    "bagaimana": "bagaimana.mp4",
    "hello": "hello.mp4",
}

st.set_page_config(
    page_title="BIM Translator",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Global Muted Powder Blue Theme + Plus Jakarta Sans + Transparent Header + Option 1 Sidebar
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap');

    .stApp {
        background: radial-gradient(circle at 50% 20%, #bfdbfe 0%, #dbeafe 60%, #eff6ff 100%);
        color: #0f172a;
        font-family: 'Plus Jakarta Sans', sans-serif;
    }

    header[data-testid="stHeader"] {
        background: transparent !important;
        color: #0f172a !important;
    }

    header[data-testid="stHeader"] button {
        color: #0f172a !important;
    }

    .bim-title {
        font-family: 'Plus Jakarta Sans', sans-serif;
        font-size: 3rem;
        font-weight: 800;
        letter-spacing: -0.02em;
        text-align: center;
        color: #0f172a;
        margin-top: 24px;
        margin-bottom: 6px;
    }

    .bim-subtitle {
        font-family: 'Plus Jakarta Sans', sans-serif;
        font-size: 1.05rem;
        font-weight: 500;
        text-align: center;
        color: #334155;
        margin-bottom: 16px;
    }

    div[data-testid="stElementContainer"]:has(button[kind="primary"]),
    div[data-testid="stButton"] {
        width: 100% !important;
        display: flex !important;
        justify-content: center !important;
        align-items: center !important;
        margin: 10px auto !important;
    }

    div[data-testid="stButton"] > button[kind="primary"] {
        width: 250px !important;
        height: 250px !important;
        min-width: 250px !important;
        min-height: 250px !important;
        max-width: 250px !important;
        max-height: 250px !important;
        border-radius: 50% !important;
        background: linear-gradient(145deg, #ff5c5c, #e11d48) !important;
        border: 4px solid rgba(255, 255, 255, 0.35) !important;
        color: #ffffff !important;
        padding: 0 !important;
        margin: 0 auto !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        box-shadow: 0 14px 40px rgba(225, 29, 72, 0.38), 0 0 0 10px rgba(225, 29, 72, 0.12);
        transition: transform 0.22s ease, box-shadow 0.22s ease, filter 0.22s ease;
    }

    div[data-testid="stButton"] > button[kind="primary"]:hover {
        transform: scale(1.05);
        filter: brightness(1.06);
        box-shadow: 0 18px 50px rgba(225, 29, 72, 0.52), 0 0 0 14px rgba(225, 29, 72, 0.18);
    }

    div[data-testid="stButton"] > button[kind="primary"]:active {
        transform: scale(0.98);
    }

    div[data-testid="stButton"] > button[kind="primary"] p {
        font-size: 76px !important;
        line-height: 1 !important;
        margin: 0 !important;
    }

    .tap-label {
        text-align: center;
        font-size: 1.08rem;
        font-weight: 600;
        color: #0f172a;
        letter-spacing: 0.02em;
        margin-top: 6px;
    }

    div[data-testid="InputInstructions"] > span:first-child {
        visibility: hidden;
        position: relative;
    }

    div[data-testid="InputInstructions"] > span:first-child::after {
        content: "Press enter to submit";
        visibility: visible;
        position: absolute;
        right: 0;
        color: #64748b;
        font-size: 0.8rem;
    }

    /* Option 1: Frosted Glass Blue Sidebar */
    section[data-testid="stSidebar"],
    section[data-testid="stSidebar"] > div,
    section[data-testid="stSidebar"] > div > div,
    div[data-testid="stSidebarContent"],
    div[data-testid="stSidebarUserContent"] {
        background: linear-gradient(180deg, rgba(219, 234, 254, 0.92) 0%, rgba(239, 246, 255, 0.96) 100%) !important;
        backdrop-filter: blur(12px);
        font-family: 'Plus Jakarta Sans', sans-serif !important;
    }

    section[data-testid="stSidebar"] {
        border-right: 1px solid rgba(30, 58, 138, 0.15) !important;
    }

    .sb-navy-banner {
        background: linear-gradient(135deg, #1e3a8a 0%, #2563eb 100%);
        color: #ffffff;
        border-radius: 14px;
        padding: 14px 16px;
        margin-bottom: 14px;
        box-shadow: 0 8px 18px rgba(30, 58, 138, 0.16);
    }

    .sb-navy-banner h3 {
        color: #ffffff !important;
        font-size: 1.15rem !important;
        font-weight: 800 !important;
        margin: 0 0 2px 0 !important;
    }

    .sb-navy-banner p {
        color: #dbeafe !important;
        font-size: 0.78rem !important;
        margin: 0 !important;
    }

    .sb-section-card {
        background: rgba(255, 255, 255, 0.78);
        border: 1px solid rgba(30, 58, 138, 0.12);
        border-radius: 14px;
        padding: 12px 14px;
        margin-bottom: 10px;
        box-shadow: 0 4px 12px rgba(15, 23, 42, 0.04);
    }

    .sb-card-label {
        font-size: 0.72rem;
        font-weight: 800;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #1e3a8a;
        margin-bottom: 6px;
    }

    .sb-history-item {
        background: rgba(255, 255, 255, 0.88);
        border: 1px solid rgba(30, 58, 138, 0.12);
        border-left: 3.5px solid #2563eb;
        border-radius: 10px;
        padding: 8px 10px;
        margin-bottom: 7px;
        font-size: 0.88rem;
        font-weight: 600;
        color: #0f172a;
        word-break: break-word;
    }

    .sb-empty-note {
        font-size: 0.85rem;
        color: #475569;
        padding: 4px 2px;
        margin: 0;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Initialize Session States
if "page" not in st.session_state:
    st.session_state["page"] = "home"
if "voice_armed" not in st.session_state:
    st.session_state["voice_armed"] = False
if "history" not in st.session_state:
    st.session_state["history"] = []
if "input_text" not in st.session_state:
    st.session_state["input_text"] = ""
if "playlist" not in st.session_state:
    st.session_state["playlist"] = []
if "start_index" not in st.session_state:
    st.session_state["start_index"] = 0
if "player_nonce" not in st.session_state:
    st.session_state["player_nonce"] = 0
if "asr_engine" not in st.session_state:
    st.session_state["asr_engine"] = ""  # "google" or "whisper" (not shown in the UI)

# --- SIDEBAR CONTROL DRAWER ---
with st.sidebar:
    st.markdown(
        """
        <div class="sb-navy-banner">
            <h3>📜 Control & History</h3>
            <p>Benchmarking & recent phrases</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Card 1: Evaluation Tools
    st.markdown(
        """
        <div class="sb-section-card">
            <div class="sb-card-label">🔬 Evaluation Tools</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    testing_mode = st.checkbox("Enable WER Testing Mode", value=False)
    ref_input = ""
    if testing_mode:
        st.caption("Enter expected Malay text to compare against STT output.")
        ref_input = (
            st.text_input(
                "Expected Text (Reference)", placeholder="e.g., saya tak faham"
            )
            .lower()
            .strip()
        )

    # Card 2: Recent History Log
    st.markdown(
        '<div class="sb-card-label" style="margin-top: 12px;">🕒 Last 5 Detected Inputs</div>',
        unsafe_allow_html=True,
    )
    if st.session_state["history"]:
        for item in list(reversed(st.session_state["history"]))[:5]:
            st.markdown(
                f'<div class="sb-history-item">{item}</div>', unsafe_allow_html=True
            )

        if st.button("Clear History", use_container_width=True):
            st.session_state["history"] = []
            st.rerun()
    else:
        st.markdown(
            '<p class="sb-empty-note">No history log yet. Speak or type a phrase to begin.</p>',
            unsafe_allow_html=True,
        )


# 2. Text-to-Speech Function
def speak_text(text):
    try:
        engine = pyttsx3.init()
        engine.setProperty("rate", 145)
        engine.say(text)
        engine.runAndWait()
    except Exception:
        pass


# 3. Speech Recognition Function
@st.cache_resource(show_spinner=False)
def load_whisper_model():
    """Loaded once, the first time Google fails, then kept in memory."""
    return asr_engines.load_whisper_model()


def recognize_voice_input(status_placeholder):
    r = sr.Recognizer()
    r.operation_timeout = asr_engines.GOOGLE_TIMEOUT_S
    with sr.Microphone() as source:
        status_placeholder.markdown(
            """
            <div style="text-align:center; padding: 48px 24px; background: rgba(255,255,255,0.72); border-radius: 18px; border: 1px solid rgba(30,58,138,0.16);">
                <div style="font-size: 64px; margin-bottom: 14px;">🎙️</div>
                <h2 style="color: #0f172a; margin: 0 0 8px 0;">Listening...</h2>
                <p style="color: #334155; margin: 0;">Speak clearly in Bahasa Melayu</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        r.adjust_for_ambient_noise(source, duration=0.6)
        try:
            audio = r.listen(source, timeout=5)
            status_placeholder.markdown(
                """
                <div style="text-align:center; padding: 48px 24px; background: rgba(255,255,255,0.72); border-radius: 18px; border: 1px solid rgba(30,58,138,0.16);">
                    <div style="font-size: 64px; margin-bottom: 14px;">⏳</div>
                    <h2 style="color: #0f172a; margin: 0 0 8px 0;">Translating to BIM...</h2>
                    <p style="color: #334155; margin: 0;">Matching signs & preparing video sequence</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            def show_offline_notice(_reason):
                # Same loading card, one extra line, so a slower offline run doesn't look frozen.
                status_placeholder.markdown(
                    """
                    <div style="text-align:center; padding: 48px 24px; background: rgba(255,255,255,0.72); border-radius: 18px; border: 1px solid rgba(30,58,138,0.16);">
                        <div style="font-size: 64px; margin-bottom: 14px;">⏳</div>
                        <h2 style="color: #0f172a; margin: 0 0 8px 0;">Translating to BIM...</h2>
                        <p style="color: #334155; margin: 0;">Online recognition unavailable, using offline engine</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

            text, engine_used = asr_engines.transcribe_with_fallback(
                r,
                audio,
                whisper_loader=load_whisper_model,
                on_fallback=show_offline_notice,
            )
            st.session_state["asr_engine"] = engine_used
            return text.lower()
        except sr.UnknownValueError:
            return "error: speech unclear."
        except sr.RequestError:
            return "error: service down."
        except Exception as e:
            return f"error: {str(e)}"


# 4. Helper Function for Single Consistent Video Playlist Component
def render_sequential_player(video_tuples, start_idx=0, nonce=0):
    base64_videos = []
    playlist_labels = []

    for name, path in video_tuples:
        if os.path.exists(path):
            with open(path, "rb") as f:
                data = f.read()
                b64 = base64.b64encode(data).decode()
                base64_videos.append(f"data:video/mp4;base64,{b64}")
                playlist_labels.append(name.upper())
        else:
            st.error(f"Missing video file: {path}")
            return

    safe_start = max(0, min(start_idx, len(base64_videos) - 1))
    playlist_js = json.dumps(base64_videos)
    labels_js = json.dumps(playlist_labels)

    html_code = f"""
    <!-- instance-{nonce} -->
    <div style="
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        background-color: #1e3a8a;
        padding: 18px 22px;
        border-radius: 18px;
        border: 1.5px solid rgba(15, 23, 42, 0.22);
        box-shadow: 0 12px 28px rgba(15, 23, 42, 0.14);
        box-sizing: border-box;
        width: 100%;
        max-width: 720px;
        height: 445px;
        margin: 0 auto;
    ">
        <h4 id="video-title" style="
            color: #fef08a;
            margin: 0 0 12px 0;
            font-family: 'Plus Jakarta Sans', sans-serif;
            font-weight: 700;
            text-align: center;
        ">
            Playing Sign: {playlist_labels[safe_start]} ({safe_start + 1}/{len(playlist_labels)})
        </h4>
        <div style="
            width: 100%;
            max-width: 640px;
            height: 375px;
            background-color: #0f172a;
            border-radius: 10px;
            display: flex;
            align-items: center;
            justify-content: center;
            overflow: hidden;
        ">
            <video id="bim-player" controls autoplay playsinline style="
                width: 100%;
                height: 100%;
                object-fit: contain;
                display: block;
            ">
                <source src="{base64_videos[safe_start]}" type="video/mp4">
                Your browser does not support the video tag.
            </video>
        </div>
    </div>

    <script>
        (function() {{
            var playlist = {playlist_js};
            var labels = {labels_js};
            var currentVideoIdx = {safe_start};

            var player = document.getElementById('bim-player');
            var titleText = document.getElementById('video-title');

            player.onended = function() {{
                currentVideoIdx++;
                if (currentVideoIdx < playlist.length) {{
                    titleText.innerHTML = "Playing Sign: " + labels[currentVideoIdx] + " (" + (currentVideoIdx + 1) + "/" + playlist.length + ")";
                    player.src = playlist[currentVideoIdx];
                    player.load();
                    player.play();
                }} else {{
                    titleText.innerHTML = "Translation Completed";
                }}
            }};
        }})();
    </script>
    """
    st.iframe(html_code, height=470)

# 5. Build Playlist (Matched Words First + Affix Root Fallback + Alphabet Fingerspelling Fallback)
def build_video_playlist(text, use_affix_stripping=True):
    cleaned_text = re.sub(r"[^\w\s-]", " ", text.lower())
    cleaned_text = re.sub(r"\s+", " ", cleaned_text).strip()

    # 5a. A word with no sign of its own is swapped for its root if the root
    # has a sign (makanan -> makan, memahami -> faham). Exact words and
    # phrases are never changed, so they still win.
    root_spans = []
    if use_affix_stripping:
        cleaned_text, root_spans = malay_affix.replace_with_roots(cleaned_text, bim_map)

    def sign_label(key, start, end):
        originals = [w for s, e, w in root_spans if s >= start and e <= end]
        return f"{key} ({' '.join(originals)})" if originals else key

    sorted_keys = sorted(bim_map.keys(), key=len, reverse=True)
    matched_spans = []
    temp_sentence = cleaned_text

    for key in sorted_keys:
        pattern = r"(?<!\w)" + re.escape(key) + r"(?!\w)"
        for match in re.finditer(pattern, temp_sentence):
            start, end = match.span()
            matched_spans.append(
                (start, end, key, os.path.join("video_db", "words", bim_map[key]))
            )
            temp_sentence = (
                temp_sentence[:start] + (" " * (end - start)) + temp_sentence[end:]
            )

    matched_spans.sort(key=lambda item: item[0])

    playlist = []
    cursor = 0

    for start, end, key, v_path in matched_spans:
        if cursor < start:
            leftover = temp_sentence[cursor:start]
            for ch in leftover:
                if "a" <= ch <= "z":
                    alpha_path = os.path.join("video_db", "alphabet", f"{ch}.mp4")
                    playlist.append((f"Letter {ch.upper()}", alpha_path))
        playlist.append((sign_label(key, start, end), v_path))
        cursor = end

    if cursor < len(temp_sentence):
        for ch in temp_sentence[cursor:]:
            if "a" <= ch <= "z":
                alpha_path = os.path.join("video_db", "alphabet", f"{ch}.mp4")
                playlist.append((f"Letter {ch.upper()}", alpha_path))

    return playlist


def start_fresh_voice():
    """Clears previous result state completely before switching to listening view."""
    st.session_state["input_text"] = ""
    st.session_state["playlist"] = []
    st.session_state["start_index"] = 0
    st.session_state["player_nonce"] += 1
    st.session_state["voice_armed"] = False
    st.session_state["page"] = "listening"


# =========================================================
# PAGE 1: HOME
# =========================================================
if st.session_state["page"] == "home":
    st.markdown(
        "<h1 class='bim-title'>BIM Speech-to-Sign Translator</h1>",
        unsafe_allow_html=True,
    )
    st.markdown(
        "<p class='bim-subtitle'>Tap the microphone circle below to start"
        " speaking</p>",
        unsafe_allow_html=True,
    )

    mic_clicked = st.button("🎤", type="primary", key="home_mic_circle")
    st.markdown("<p class='tap-label'>Tap to Speak</p>", unsafe_allow_html=True)

    if mic_clicked:
        start_fresh_voice()
        st.rerun()

    st.write("")
    _, text_col, _ = st.columns([2, 3, 2])
    with text_col:
        with st.expander("⌨️ Or type a phrase manually"):
            with st.form(key="manual_text_form"):
                manual_input = st.text_input(
                    "Type Malay phrase:",
                    placeholder="e.g., saya tak faham, terima kasih...",
                )
                submitted = st.form_submit_button(
                    "Translate Text", use_container_width=True
                )
                if submitted and manual_input.strip():
                    clean_manual = manual_input.strip().lower()
                    st.session_state["input_text"] = clean_manual
                    if clean_manual not in st.session_state["history"]:
                        st.session_state["history"].append(clean_manual)
                    st.session_state["playlist"] = build_video_playlist(clean_manual)
                    st.session_state["start_index"] = 0
                    st.session_state["player_nonce"] += 1
                    st.session_state["page"] = "result"
                    speak_text(clean_manual)
                    st.rerun()


# =========================================================
# PAGE 2: CLEAN LISTENING / LOADING VIEW
# =========================================================
elif st.session_state["page"] == "listening":
    screen_slot = st.empty()

    with screen_slot.container():
        _, load_col, _ = st.columns([1.5, 3, 1.5])
        with load_col:
            status_box = st.empty()

            if not st.session_state["voice_armed"]:
                status_box.markdown(
                    """
                    <div style="text-align:center; padding: 48px 24px; background: rgba(255,255,255,0.72); border-radius: 18px; border: 1px solid rgba(30,58,138,0.16);">
                        <div style="font-size: 64px; margin-bottom: 14px;">🎙️</div>
                        <h2 style="color: #0f172a; margin: 0 0 8px 0;">Preparing Microphone...</h2>
                        <p style="color: #334155; margin: 0;">Starting fresh voice session</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                st.session_state["voice_armed"] = True
                time.sleep(0.1)
                st.rerun()
            else:
                detected = recognize_voice_input(status_box)
                st.session_state["voice_armed"] = False
                st.session_state["input_text"] = detected

                if detected and "error" not in detected:
                    if detected not in st.session_state["history"]:
                        st.session_state["history"].append(detected)
                    st.session_state["playlist"] = build_video_playlist(detected)
                    speak_text(detected)
                else:
                    st.session_state["playlist"] = []

                screen_slot.empty()
                st.session_state["page"] = "result"
                st.rerun()


# =========================================================
# PAGE 3: RESULT PAGE
# =========================================================
elif st.session_state["page"] == "result":
    _, nav_col, _ = st.columns([1, 4.5, 1])
    with nav_col:
        btn_back, btn_renew = st.columns([1, 1])
        with btn_back:
            if st.button("← Back to Home", use_container_width=True):
                st.session_state["input_text"] = ""
                st.session_state["playlist"] = []
                st.session_state["start_index"] = 0
                st.session_state["page"] = "home"
                st.rerun()
        with btn_renew:
            if st.button("🔄 Renew Voice", use_container_width=True):
                start_fresh_voice()
                st.rerun()

    _, center_col, _ = st.columns([1, 4.5, 1])
    with center_col:
        current_input = st.session_state["input_text"]
        found_videos = st.session_state["playlist"]

        if testing_mode and ref_input and current_input:
            st.markdown("### 📊 Live Acoustic Accuracy Analysis")
            try:
                metrics = process_words(ref_input, current_input)
                m_col1, m_col2, m_col3, m_col4 = st.columns(4)
                m_col1.metric("Word Error Rate (WER)", f"{metrics.wer * 100:.1f}%")
                m_col2.metric("Substitutions (S)", metrics.substitutions)
                m_col3.metric("Deletions (D)", metrics.deletions)
                m_col4.metric("Insertions (I)", metrics.insertions)
                st.markdown(
                    f"**Reference:** `\"{ref_input}\"` | **Hypothesis:**"
                    f" `\"{current_input}\"`"
                )
                st.write("---")
            except Exception as e:
                st.caption(f"Alignment error: {e}")

        st.markdown(
            f"""
        <div style="text-align: center; margin: 12px 0 14px 0;">
            <span style="
                display: inline-block;
                background: rgba(255, 255, 255, 0.75);
                color: #0f172a;
                font-size: 1.5rem;
                font-weight: 800;
                padding: 8px 22px;
                border-radius: 999px;
                border: 1px solid rgba(30, 58, 138, 0.16);
                box-shadow: 0 4px 14px rgba(15, 23, 42, 0.06);
            ">
                {current_input}
            </span>
        </div>
        """,
            unsafe_allow_html=True,
        )

        if found_videos:
            render_sequential_player(
                found_videos,
                start_idx=st.session_state["start_index"],
                nonce=st.session_state["player_nonce"],
            )

            st.markdown("<div style='margin-top: -8px;'></div>", unsafe_allow_html=True)
            _, replay_col, _ = st.columns([2, 2, 2])
            with replay_col:
                if st.button("🔁 Replay Full Sequence", use_container_width=True):
                    st.session_state["start_index"] = 0
                    st.session_state["player_nonce"] += 1
                    st.rerun()

            st.write("---")
            st.markdown("### 📋 Word & Letter Breakdown")

            for idx, (label, path) in enumerate(found_videos):
                b_col1, b_col2 = st.columns([3, 1.5])
                with b_col1:
                    st.markdown(f"**{idx + 1}. {label.upper()}**")
                    if not os.path.exists(path):
                        st.caption(f"⚠️ Missing file: `{path}`")
                with b_col2:
                    if st.button(
                        "▶ Play Clip",
                        key=f"play_clip_{idx}_{label}",
                        use_container_width=True,
                    ):
                        st.session_state["start_index"] = idx
                        st.session_state["player_nonce"] += 1
                        st.rerun()
                st.markdown(
                    "<hr style='margin: 8px 0px; opacity: 0.15;'>",
                    unsafe_allow_html=True,
                )
        else:
            if "error" in current_input:
                st.error(f"Voice capture issue: {current_input}")
            else:
                st.warning("No matching sign language clips found in the database.")

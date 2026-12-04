
# @title 🎙️ Myanmar TTS Studio - Auto Reset + Auto Filename

import subprocess, sys

subprocess.run([
    sys.executable, "-m", "pip", "install", "-q", "-U",
    "edge-tts", "gradio", "google-genai", "pydub"
], check=False)

import re
import os
import time
import asyncio
import tempfile
import inspect
import math
import gradio as gr
import edge_tts

from pydub import AudioSegment

# ==========================================
# 1. VOICE SETTINGS
# ==========================================

EDGE_VOICES = {
    "သီဟ (ကျားအသံ) – Edge": "my-MM-ThihaNeural",
    "နီလာ (မအသံ) – Edge": "my-MM-NilarNeural",
}

GEMINI_VOICES = [
    "Kore", "Puck", "Zephyr", "Charon",
    "Fenrir", "Aoede", "Leda", "Orus",
    "Callirrhoe", "Autonoe", "Enceladus",
    "Iapetus", "Umbriel", "Algieba",
    "Despina", "Erinome", "Algenib",
    "Rasalgethi", "Laomedeia", "Achernar",
    "Alnilam", "Schedar", "Gacrux",
    "Pulcherrima", "Achird",
    "Zubenelgenubi", "Vindemiatrix",
    "Sadachbia", "Sadaltager", "Sulafat",
]


def default_key():
    try:
        from google.colab import userdata
        return userdata.get("GEMINI_API_KEY") or ""
    except Exception:
        return os.environ.get("GEMINI_API_KEY", "")


# ==========================================
# 2. TEXT CLEANING
# ==========================================

_ZW = dict.fromkeys(
    map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"),
    None
)

_JUNK = re.compile(r"[♪♫♬#*_~^|\\<>{}\[\]]")


def clean_text(t):
    t = re.sub(r"\{\\[^}]*\}", "", t)
    t = t.translate(_ZW)
    t = _JUNK.sub(" ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def speakable(t):
    return any(ch.isalnum() for ch in t)


# ==========================================
# 3. SRT PARSER
# ==========================================

TIME_RE = re.compile(
    r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*"
    r"(\d+):(\d+):(\d+)[,.](\d+)"
)


def _sec(h, m, s, ms):
    return (
        int(h) * 3600
        + int(m) * 60
        + int(s)
        + int(ms.ljust(3, "0")[:3]) / 1000
    )


def parse_srt(text):

    text = text.replace("\r", "").strip()
    cues = []

    for block in re.split(r"\n\s*\n", text):

        lines = [
            l for l in block.split("\n")
            if l.strip()
        ]

        for i, l in enumerate(lines):

            m = TIME_RE.search(l)

            if m:

                g = m.groups()

                s = _sec(*g[0:4])
                e = _sec(*g[4:8])

                t = " ".join(
                    x.strip()
                    for x in lines[i + 1:]
                )

                t = re.sub(
                    r"<[^>]+>", "", t
                ).strip()

                if e > s:
                    cues.append((s, e, t))

                break

    return cues


# ==========================================
# 4. EDGE TTS ENGINE
# ==========================================

def edge_once(text, voice, rate):

    path = tempfile.mktemp(suffix=".mp3")

    async def go():

        await edge_tts.Communicate(
            text,
            voice,
            rate=rate
        ).save(path)

    loop = asyncio.new_event_loop()

    try:

        loop.run_until_complete(go())

        seg = AudioSegment.from_file(path)

        return seg

    finally:

        loop.close()

        if os.path.exists(path):
            os.remove(path)


def edge_one(text, voice, rate):

    last = None

    for _ in range(3):

        try:

            return edge_once(
                text,
                voice,
                rate
            )

        except Exception as e:

            last = e
            time.sleep(1.5)

    parts = [
        p.strip()
        for p in re.split(
            r"(?<=[။!?.])\s*", text
        )
        if p.strip()
    ]

    if len(parts) > 1:

        out = AudioSegment.empty()
        ok = False

        for p in parts:

            if not speakable(p):
                continue

            try:

                out += edge_once(
                    p,
                    voice,
                    rate
                )

                ok = True

            except Exception:
                pass

        if ok:
            return out

    raise last


# ==========================================
# 5. GEMINI TTS ENGINE
# ==========================================

def gemini_one(
    client,
    model,
    text,
    voice,
    style,
    retries=4
):

    from google.genai import types

    prompt = (
        f"{style.strip()}: {text}"
        if style.strip()
        else text
    )

    cfg = types.GenerateContentConfig(
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=(
                    types.PrebuiltVoiceConfig(
                        voice_name=voice
                    )
                )
            )
        )
    )

    for a in range(retries):

        try:

            r = client.models.generate_content(
                model=model,
                contents=prompt,
                config=cfg
            )

            pcm = (
                r.candidates[0]
                .content.parts[0]
                .inline_data.data
            )

            return AudioSegment(
                data=pcm,
                sample_width=2,
                frame_rate=24000,
                channels=1
            )

        except Exception as e:

            if a == retries - 1:

                raise gr.Error(
                    f"Gemini TTS error: {e}"
                )

            time.sleep(6 * (a + 1))


# ==========================================
# 6. AUDIO TIMING
# ==========================================

def fit(seg, target_frames):
    source_frames = int(seg.frame_count())
    if source_frames <= target_frames:
        return seg

    factor = source_frames / target_frames
    filters = []
    while factor > 2:
        filters.append("atempo=2")
        factor /= 2
    filters.append(f"atempo={factor:.8f}")

    with tempfile.TemporaryDirectory() as folder:
        src = os.path.join(folder, "source.wav")
        dst = os.path.join(folder, "fitted.wav")
        seg.export(src, format="wav")
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-i", src,
            "-filter:a", ",".join(filters), dst
        ], check=True)
        fitted = AudioSegment.from_file(dst, format="wav")

    fitted_frames = int(fitted.frame_count())
    if 0 < fitted_frames <= target_frames:
        return fitted

    # Tempo filters can overshoot or yield no audio for very short slots.
    # Resample the full waveform when the tempo output cannot fit.
    if fitted_frames == 0:
        fitted = seg
        fitted_frames = source_frames
    frame_rate = seg.frame_rate
    faster_rate = math.ceil(fitted_frames * frame_rate / target_frames)
    return fitted._spawn(
        fitted.raw_data, overrides={"frame_rate": faster_rate}
    ).set_frame_rate(frame_rate)


def fmt_time(sec):

    sec = int(max(sec, 0))

    m, s = divmod(sec, 60)

    return (
        f"{m} မိနစ် {s} စက္ကန့်"
        if m
        else f"{s} စက္ကန့်"
    )


# ==========================================
# 7. AUTO RESET SYSTEM
# ==========================================

def reset_result():

    return (
        None,
        gr.update(
            value=None,
            interactive=False
        ),
        ""
    )


def reset_for_upload():

    # Clear previous pasted text and MP3 results
    return "", *reset_result()


def reset_for_paste():

    # Clear previous uploaded file and MP3 results
    return None, *reset_result()


# ==========================================
# 8. AUTO FILENAME SYSTEM
# ==========================================

def create_output_path(srt_file, srt_text):

    if srt_file and not (
        srt_text and srt_text.strip()
    ):

        original_name = os.path.basename(
            str(srt_file)
        )

        filename = os.path.splitext(
            original_name
        )[0]

    else:

        filename = time.strftime(
            "Myanmar_TTS_%Y%m%d_%H%M%S"
        )

    if not filename.strip():
        filename = "Myanmar_TTS"

    # Separate folders prevent overwriting
    # when multiple files have the same name.

    output_dir = tempfile.mkdtemp(
        prefix="myanmar_tts_"
    )

    output_path = os.path.join(
        output_dir,
        f"{filename}.mp3"
    )

    return output_path


# ==========================================
# 9. MAIN SRT TO MP3 FUNCTION
# ==========================================

def run(
    srt_file,
    srt_text,
    engine,
    edge_voice,
    gem_voice,
    speed,
    api_key,
    model,
    style,
    progress=gr.Progress()
):

    raw = ""

    if srt_text and srt_text.strip():

        raw = srt_text

    elif srt_file:

        with open(
            srt_file,
            "r",
            encoding="utf-8-sig"
        ) as f:

            raw = f.read()

    if not raw.strip():

        raise gr.Error(
            "SRT ဖိုင် upload လုပ်ပါ "
            "(သို့) စာသားကို paste လုပ်ပါ"
        )

    cues = sorted(
        parse_srt(raw),
        key=lambda c: c[0]
    )

    if not cues:

        raise gr.Error(
            "SRT ထဲမှာ subtitle မတွေ့ပါ "
            "— format စစ်ပါ"
        )

    client = None

    if engine == "Gemini":

        if not api_key.strip():

            raise gr.Error(
                "Gemini API Key ထည့်ပါ"
            )

        from google import genai

        client = genai.Client(
            api_key=api_key.strip()
        )

    rate = f"{int(speed):+d}%"

    total_ms = round(max(e for _, e, _ in cues) * 1000)

    sample_rate = 24000
    frames_per_ms = sample_rate // 1000
    sample_width = 2
    audio_data = bytearray(total_ms * frames_per_ms * sample_width)
    written_end = 0

    log = []
    ok_count = 0

    t0 = time.time()
    n = len(cues)

    for i, (s, e, t) in enumerate(cues):

        if i == 0:

            eta = "တွက်ချက်နေသည်…"

        else:

            per = (time.time() - t0) / i

            eta = (
                f"ကျန်ချိန် ≈ "
                f"{fmt_time(per * (n - i))}"
            )

        pct = int(i * 100 / n)

        progress(
            (i, n),
            desc=(
                f"🔊 {i+1}/{n} "
                f"({pct}%) • {eta}"
            )
        )

        t = clean_text(t)

        if not speakable(t):

            log.append(
                f"#{i+1} ကျော်လိုက်သည် "
                "(ဖတ်စရာစာ မရှိ)"
            )

            continue

        try:

            if engine == "Gemini":

                seg = gemini_one(
                    client,
                    model,
                    t,
                    gem_voice,
                    style
                )

                time.sleep(1)

            else:

                seg = edge_one(
                    t,
                    EDGE_VOICES[edge_voice],
                    rate
                )

        except gr.Error:

            raise

        except Exception as ex:

            log.append(
                f"#{i+1} မအောင်မြင်ပါ: "
                f"{t[:40]}… "
                f"({type(ex).__name__})"
            )

            continue

        start = round(s * 1000)
        slot = round(e * 1000) - start

        seg = seg.set_channels(1).set_frame_rate(sample_rate).set_sample_width(sample_width)
        seg = fit(seg, slot * frames_per_ms)

        start_byte = start * frames_per_ms * sample_width
        end_byte = start_byte + len(seg.raw_data)
        cue_data = seg.raw_data
        if start_byte < written_end:
            # Preserve simultaneous cues when timestamps overlap in the SRT.
            existing = seg._spawn(bytes(audio_data[start_byte:end_byte]))
            cue_data = existing.overlay(seg).raw_data
        audio_data[start_byte:end_byte] = cue_data
        written_end = max(written_end, end_byte)
        ok_count += 1

    if ok_count == 0:

        raise gr.Error(
            "အသံတစ်ခုမှ မထွက်ပါ။ "
            "SRT က Zawgyi ဖြစ်နေနိုင်ပါတယ် "
            "(Unicode ပြောင်းပါ) "
            "သို့မဟုတ် Edge service ကို "
            "ပြန်စမ်းပါ။"
        )

    progress(
        (n, n),
        desc="💾 MP3 ဖိုင် သိမ်းဆည်းနေပါသည်..."
    )

    # AUTO FILENAME
    # Example:
    # EP-01.srt -> EP-01.mp3

    out = create_output_path(
        srt_file,
        srt_text
    )

    final = AudioSegment(
        data=bytes(audio_data),
        sample_width=sample_width,
        frame_rate=sample_rate,
        channels=1
    )
    del audio_data

    final.export(
        out,
        format="mp3",
        bitrate="128k"
    )

    # Register temporary files for cache cleanup

    if hasattr(audio, "temp_files"):
        audio.temp_files.add(out)

    summary = (
        f"✅ အောင်မြင်: {ok_count}/{len(cues)} ကြောင်း"
        f"\n📁 Filename: {os.path.basename(out)}"
        f"\n⏱️ ကြာချိန်: "
        f"{fmt_time(time.time() - t0)}"
    )

    if log:

        summary += (
            "\n⚠️ ပြဿနာရှိသည့်အကြောင်းများ:\n"
            + "\n".join(log[:30])
        )

    return (
        out,
        gr.update(
            value=out,
            interactive=True
        ),
        summary
    )


# ==========================================
# 10. MOBILE FRIENDLY UI DESIGN
# ==========================================

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+Myanmar:wght@400;600;700&display=swap');

body, .gradio-container, button, input,
textarea, label, span, p, h1, h2, h3, li {
    font-family: 'Noto Sans Myanmar',
    'Padauk', system-ui, sans-serif !important;
}

.gradio-container {
    max-width: 560px !important;
    margin: 0 auto !important;
    padding: 10px !important;
}

footer {
    display: none !important;
}

#hero {
    background: linear-gradient(
        135deg, #7c3aed 0%, #ec4899 100%
    );
    color: #fff;
    border-radius: 22px;
    padding: 22px 18px;
    text-align: center;
    box-shadow: 0 10px 28px
    rgba(124, 58, 237, .35);
    margin-bottom: 6px;
}

#hero h1 {
    margin: 0;
    font-size: 1.55rem;
    font-weight: 700;
    color: #fff;
}

#hero p {
    margin: 6px 0 0;
    opacity: .92;
    font-size: .95rem;
    color: #fff;
}

.card {
    border-radius: 18px !important;
    padding: 14px !important;
    box-shadow: 0 2px 14px
    rgba(0, 0, 0, .12) !important;
}

#go {
    min-height: 56px;
    font-size: 1.1rem !important;
    font-weight: 700 !important;
    border-radius: 16px !important;
    border: none !important;
    color: #fff !important;
    background: linear-gradient(
        135deg, #7c3aed, #ec4899
    ) !important;
    box-shadow: 0 8px 20px
    rgba(236, 72, 153, .35) !important;
}

#go:active {
    transform: scale(.98);
}

#dl {
    min-height: 52px;
    font-size: 1.05rem !important;
    font-weight: 700 !important;
    border-radius: 16px !important;
    width: 100%;
    background: linear-gradient(
        135deg, #059669, #10b981
    ) !important;
    color: #fff !important;
    border: none !important;
}

#dl[disabled] {
    opacity: .45;
}

textarea, input {
    border-radius: 12px !important;
}

@media (max-width: 600px) {

    .gradio-container {
        padding: 6px !important;
    }

    #hero h1 {
        font-size: 1.35rem;
    }
}
"""


theme = gr.themes.Soft(
    primary_hue="violet",
    secondary_hue="pink",
    radius_size=gr.themes.sizes.radius_lg
)


def toggle(engine):

    g = engine == "Gemini"

    return (
        gr.update(visible=not g),
        gr.update(visible=g),
        gr.update(visible=g),
        gr.update(visible=g),
        gr.update(visible=g),
        gr.update(visible=not g)
    )


# ==========================================
# 11. GRADIO COMPATIBILITY
# ==========================================

_params = inspect.signature(
    gr.Blocks.__init__
).parameters

blocks_kwargs = {
    "title": "Myanmar TTS Studio"
}

PORT = 7860

launch_kwargs = {
    "server_name": "0.0.0.0",
    "server_port": PORT,
    "share": True,
    "prevent_thread_lock": True
}

if "css" in _params:

    blocks_kwargs.update(
        css=CSS,
        theme=theme
    )

else:

    launch_kwargs.update(
        css=CSS,
        theme=theme
    )


# ==========================================
# 12. AUTO CACHE CLEANUP
# ==========================================

# Check every 10 minutes.
# Delete cache files older than 1 hour.

if "delete_cache" in _params:

    blocks_kwargs["delete_cache"] = (
        600,
        3600
    )


# ==========================================
# 13. CLOUDFLARE PUBLIC LINK
# ==========================================

def start_cloudflared(port):

    import threading

    subprocess.run([
        "pkill",
        "-f",
        "cloudflared tunnel"
    ], check=False)

    if not os.path.exists("cloudflared"):

        subprocess.run([
            "wget",
            "-q",
            "-O",
            "cloudflared",
            "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64"
        ], check=True)

        os.chmod(
            "cloudflared",
            0o755
        )

    p = subprocess.Popen([
        "./cloudflared",
        "tunnel",
        "--no-autoupdate",
        "--url",
        f"http://127.0.0.1:{port}"
    ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True
    )

    url = None

    for line in p.stdout:

        m = re.search(
            r"https://[a-z0-9-]+\.trycloudflare\.com",
            line
        )

        if m:

            url = m.group(0)
            break

    threading.Thread(
        target=lambda: [
            None for _ in p.stdout
        ],
        daemon=True
    ).start()

    return url


# ==========================================
# 14. BUILD APPLICATION
# ==========================================

with gr.Blocks(**blocks_kwargs) as demo:

    gr.HTML("""
    <div id='hero'>
        <h1>🎙️ Myanmar TTS Studio</h1>
        <p>မြန်မာ SRT ➜ MP3 အသံဖိုင်</p>
    </div>
    """)

    # INPUT SECTION

    with gr.Group(elem_classes="card"):

        gr.Markdown(
            "### 📄 ၁။ SRT ထည့်ပါ"
        )

        with gr.Tabs():

            with gr.Tab("📁 ဖိုင်"):

                srt_file = gr.File(
                    label="Myanmar SRT ဖိုင်",
                    file_types=[".srt", ".txt"],
                    type="filepath"
                )

            with gr.Tab("📋 Paste"):

                srt_text = gr.Textbox(
                    label="SRT စာသား",
                    lines=6,
                    placeholder=(
                        "1\n"
                        "00:00:01,000 --> 00:00:03,000\n"
                        "မင်္ဂလာပါ"
                    )
                )

    # VOICE SETTINGS

    with gr.Group(elem_classes="card"):

        gr.Markdown(
            "### 🔊 ၂။ အသံရွေးပါ"
        )

        engine = gr.Radio(
            ["Edge", "Gemini"],
            value="Edge",
            label="Engine"
        )

        edge_voice = gr.Dropdown(
            list(EDGE_VOICES),
            value="သီဟ (ကျားအသံ) – Edge",
            label="အသံ (Edge)"
        )

        gem_voice = gr.Dropdown(
            GEMINI_VOICES,
            value="Kore",
            label="အသံ (Gemini)",
            visible=False
        )

        api_key = gr.Textbox(
            label="Gemini API Key",
            type="password",
            value=default_key(),
            visible=False
        )

        model = gr.Textbox(
            label="Gemini TTS model",
            value="gemini-2.5-flash-preview-tts",
            visible=False
        )

        style = gr.Textbox(
            label="Style (optional)",
            visible=False,
            placeholder=(
                "ဥပမာ - Say in a dramatic "
                "movie narrator voice"
            )
        )

    # SPEED SETTINGS

    with gr.Accordion(
        "⚙️ အမြန်နှုန်း setting",
        open=False,
        elem_classes="card"
    ):

        speed = gr.Slider(
            -40,
            60,
            value=0,
            step=5,
            label="အမြန်နှုန်း % (Edge)"
        )

        gr.Markdown("စာတန်းချိန်ထက် ရှည်သောအသံကို ဝင်ဆံ့ရန် အလိုအလျောက် မြန်ပေးပါမည်။")

    # GENERATE BUTTON

    btn = gr.Button(
        "🔊 MP3 ထုတ်မယ်",
        variant="primary",
        elem_id="go"
    )

    # OUTPUT SECTION

    with gr.Group(elem_classes="card"):

        gr.Markdown(
            "### 🎧 ရလဒ်"
        )

        audio = gr.Audio(
            label="နားထောင်ကြည့်ရန်",
            type="filepath"
        )

        dl = gr.DownloadButton(
            "⬇️ MP3 Download လုပ်မယ်",
            variant="secondary",
            interactive=False,
            elem_id="dl"
        )

        status = gr.Textbox(
            label="အခြေအနေ",
            lines=4,
            interactive=False
        )

    # ENGINE SWITCH

    engine.change(
        toggle,
        engine,
        [
            edge_voice,
            gem_voice,
            api_key,
            model,
            style,
            speed
        ]
    )

    # CLEAR OLD RESULT BEFORE GENERATING

    generation = btn.click(
        reset_result,
        None,
        [audio, dl, status],
        queue=False
    ).then(
        run,
        [
            srt_file,
            srt_text,
            engine,
            edge_voice,
            gem_voice,
            speed,
            api_key,
            model,
            style
        ],
        [
            audio,
            dl,
            status
        ]
    )

    # ======================================
    # AUTO CLEAR ON NEW FILE UPLOAD
    # ======================================

    srt_file.upload(
        reset_for_upload,
        None,
        [
            srt_text,
            audio,
            dl,
            status
        ],
        queue=False,
        cancels=[generation]
    )

    # CLEAR WHEN FILE IS REMOVED

    srt_file.clear(
        reset_result,
        None,
        [
            audio,
            dl,
            status
        ],
        queue=False,
        cancels=[generation]
    )

    # CLEAR WHEN NEW TEXT IS PASTED

    srt_text.input(
        reset_for_paste,
        None,
        [
            srt_file,
            audio,
            dl,
            status
        ],
        queue=False,
        cancels=[generation]
    )


# ==========================================
# 15. LAUNCH APPLICATION
# ==========================================

_res = demo.queue().launch(
    **launch_kwargs
)

gradio_url = (
    _res[2]
    if isinstance(_res, tuple)
    and len(_res) > 2
    else None
)

try:

    cf_url = start_cloudflared(PORT)

except Exception as ex:

    cf_url = None

    print(
        "Cloudflare error:",
        ex
    )


print("\n" + "=" * 54)

print(
    "🔗 LINK နှစ်ခု "
    "(ဘယ်တစ်ခုမဆို ဖွင့်လို့ရပါတယ်)"
)

print("=" * 54)

print(
    "1) Gradio     :",
    gradio_url or "❌ မထွက်ပါ"
)

print(
    "2) Cloudflare :",
    cf_url or "❌ မထွက်ပါ"
)

print("=" * 54 + "\n")

demo.block_thread()

# @title 🎙️ Athan Studio (အသံ Studio) — Myanmar SRT to MP3 (Light & Dark Mode Fixed)

import subprocess
import sys

subprocess.run(
    [
        sys.executable, "-m", "pip", "install", "-q", "-U",
        "edge-tts", "gradio", "google-genai", "pydub",
    ],
    check=False,
)

# cloudflared ကိုလည်း အစကတည်းက ဒေါင်းထားမယ် (link မထုတ်ခင် အားလုံး အဆင်သင့်ဖြစ်အောင်)
import os as _os
import urllib.request as _urlreq

try:
    if not (_os.path.exists("cloudflared") and _os.path.getsize("cloudflared") > 1_000_000):
        print("⏬ cloudflared ဒေါင်းလုဒ်ဆွဲနေသည်...", flush=True)
        _urlreq.urlretrieve(
            "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64",
            "cloudflared",
        )
        _os.chmod("cloudflared", 0o755)
    print("✅ လိုအပ်တဲ့ package နဲ့ cloudflared အဆင်သင့်ပါပြီ", flush=True)
except Exception as _ex:
    print("⚠️ cloudflared ကြိုဒေါင်းမရပါ (နောက်မှ ထပ်စမ်းမည်):", _ex, flush=True)

import asyncio
import html
import inspect
import io
import math
import os
import re
import tempfile
import threading
import time

import edge_tts
import gradio as gr
from pydub import AudioSegment
from pydub.silence import detect_nonsilent

# ==========================================
# 1. VOICE & STYLE SETTINGS
# ==========================================

EDGE_VOICE_META = [
    {
        "label": "နီလာ (မ / Nilar) – ETTS",
        "id": "my-MM-NilarNeural",
        "gender": "F",
    },
    {
        "label": "သီဟ (ကျား / Thiha) – ETTS",
        "id": "my-MM-ThihaNeural",
        "gender": "M",
    },
]

GEMINI_VOICE_META = [
    ("Kore", "F"), ("Zephyr", "F"), ("Aoede", "F"), ("Leda", "F"),
    ("Callirrhoe", "F"), ("Autonoe", "F"), ("Despina", "F"), ("Erinome", "F"),
    ("Laomedeia", "F"), ("Achernar", "F"), ("Gacrux", "F"), ("Pulcherrima", "F"),
    ("Vindemiatrix", "F"), ("Sulafat", "F"),
    ("Puck", "M"), ("Charon", "M"), ("Fenrir", "M"), ("Orus", "M"),
    ("Enceladus", "M"), ("Iapetus", "M"), ("Umbriel", "M"), ("Algieba", "M"),
    ("Algenib", "M"), ("Rasalgethi", "M"), ("Alnilam", "M"), ("Schedar", "M"),
    ("Achird", "M"), ("Zubenelgenubi", "M"), ("Sadachbia", "M"), ("Sadaltager", "M"),
]

EDGE_LABEL_TO_ID = {v["label"]: v["id"] for v in EDGE_VOICE_META}
GEMINI_LABEL_TO_ID = {
    f"{name} ({'မ' if g == 'F' else 'ကျား'}) – AI": name
    for name, g in GEMINI_VOICE_META
}

STYLE_PRESETS = {
    "သဘာဝကျကျ (ပုံမှန်)": "Speak in clear, natural native Myanmar voiceover",
    "ရုပ်ရှင်အကျဉ်းချုပ် (Movie Recap)": "Speak as a smooth, gripping, well-paced Myanmar movie recap narrator",
    "မှတ်တမ်းရုပ်ရှင် (Documentary)": "Speak in a calm, authoritative documentary narrator tone",
    "သတင်းကြေညာ (News Anchor)": "Speak like a crisp, professional broadcast news anchor",
    "ပုံပြင် / ဇာတ်လမ်း (Storytelling)": "Speak warmly and expressively like a storyteller",
    "တက်ကြွသွက်လက် (YouTube / Vlog)": "Speak in a friendly, energetic, upbeat video presenter tone",
}

TIMING_MODES = {
    "SRT အချိန်အတိုင်း အတိအကျညှိ (Auto-Fit)": "auto-fit",
    "ကွက်လပ်ချိန်သုံးပြီး ညှိမည် (Use Gap)": "use-gap",
    "မူရင်းအမြန်နှုန်းအတိုင်း (Original)": "original",
}

SAMPLE_SRT_YANGON = """1
00:00:00,500 --> 00:00:04,800
မင်္ဂလာပါ။ ရန်ကုန်မြို့ရဲ့ အေးချမ်းလှတဲ့ နံနက်ခင်းကနေ ကြိုဆိုပါတယ်။

2
00:00:05,800 --> 00:00:10,500
နေခြည်နုနုအောက်မှာ ရွှေတိဂုံစေတီတော်ကြီးဟာ ရွှေရောင်တဝင်းဝင်းနဲ့ တင့်တယ်နေပါတယ်။

3
00:00:11,500 --> 00:00:16,200
လမ်းဘေးလက်ဖက်ရည်ဆိုင်လေးတွေမှာတော့ မြို့သူမြို့သားတွေရဲ့ စကားသံတွေနဲ့ စည်ကားစပြုနေပါပြီ။

4
00:00:17,200 --> 00:00:22,000
ဒီနေ့မှာတော့ ကျွန်တော်တို့နဲ့အတူ ရန်ကုန်မြို့ရဲ့ နေ့စဉ်ဘဝကို လေ့လာကြည့်ကြရအောင်။"""

SAMPLE_SRT_GUIDE = """1
00:00:00,400 --> 00:00:04,200
ဒီဗီဒီယိုလေးမှာ စာတန်းထိုးဖိုင်ကနေ မြန်မာအသံထွက် ဖန်တီးနည်းကို ပြောပြပေးပါမယ်။

2
00:00:05,000 --> 00:00:09,600
ပထမဆုံး မိမိရဲ့ SRT ဖိုင်ကို ထည့်သွင်းပြီး နှစ်သက်ရာ ကျား/မ အသံကို ရွေးချယ်လိုက်ပါ။

3
00:00:10,600 --> 00:00:15,500
စာတန်းတစ်ကြောင်းချင်းစီကို မူရင်းမိနစ် စက္ကန့်အတိုင်း တိကျစွာ ချိန်ညှိပေးသွားမှာ ဖြစ်ပါတယ်။

4
00:00:16,500 --> 00:00:21,000
အားလုံးပြီးသွားရင်တော့ MP3 ဖိုင်အဖြစ် တစ်ခါတည်း ဒေါင်းလုဒ်ဆွဲပြီး အသုံးပြုနိုင်ပါပြီ။"""

PREVIEW_SENTENCE = "မင်္ဂလာပါ။ စာတန်းထိုး မိနစ်အတိုင်း မြန်မာအသံထွက် စမ်းသပ်နားထောင်နေပါတယ်။"


def default_key():
    try:
        from google.colab import userdata
        return userdata.get("GEMINI_API_KEY") or ""
    except Exception:
        return os.environ.get("GEMINI_API_KEY", "")


def filter_edge_voices(gender_choice):
    if gender_choice == "မ (Female)":
        return [v["label"] for v in EDGE_VOICE_META if v["gender"] == "F"]
    if gender_choice == "ကျား (Male)":
        return [v["label"] for v in EDGE_VOICE_META if v["gender"] == "M"]
    return [v["label"] for v in EDGE_VOICE_META]


def filter_gemini_voices(gender_choice):
    out = []
    for name, g in GEMINI_VOICE_META:
        if gender_choice == "မ (Female)" and g != "F":
            continue
        if gender_choice == "ကျား (Male)" and g != "M":
            continue
        out.append(f"{name} ({'မ' if g == 'F' else 'ကျား'}) – AI")
    return out


# ==========================================
# 2. TEXT CLEANING & SRT PARSER
# ==========================================

_ZW = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)
_JUNK = re.compile(r"[♪♫♬#*_~^|\\<>{}\[\]]")

TIME_RE = re.compile(
    r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*"
    r"(\d+):(\d+):(\d+)[,.](\d+)"
)


def clean_text(t):
    t = re.sub(r"\{\\[^}]*\}", "", t)
    t = t.translate(_ZW)
    t = _JUNK.sub(" ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def speakable(t):
    return any(ch.isalnum() for ch in t)


def _sec(h, m, s, ms):
    return (
        int(h) * 3600
        + int(m) * 60
        + int(s)
        + int(ms.ljust(3, "0")[:3]) / 1000.0
    )


def parse_srt(text):
    text = text.replace("\ufeff", "").replace("\r", "").strip()
    cues = []
    for block in re.split(r"\n\s*\n", text):
        lines = [l for l in block.split("\n") if l.strip()]
        for i, l in enumerate(lines):
            m = TIME_RE.search(l)
            if m:
                g = m.groups()
                s = _sec(*g[0:4])
                e = _sec(*g[4:8])
                t = " ".join(x.strip() for x in lines[i + 1:])
                t = re.sub(r"<[^>]+>", "", t).strip()
                if e > s:
                    cues.append((s, e, t))
                break
    return sorted(cues, key=lambda c: c[0])


def fmt_tc(sec):
    ms_total = max(0, int(round(sec * 1000)))
    h = ms_total // 3_600_000
    m = (ms_total % 3_600_000) // 60_000
    s = (ms_total % 60_000) // 1000
    ms = ms_total % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def fmt_compact(sec):
    sec = max(0.0, float(sec))
    total_s = int(sec)
    h, rem = divmod(total_s, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def fmt_time_my(sec):
    sec = int(max(sec, 0))
    m, s = divmod(sec, 60)
    return f"{m} မိနစ် {s} စက္ကန့်" if m else f"{s} စက္ကန့်"


def estimate_mp3_size(total_sec, bitrate_str):
    kbps = int(re.sub(r"\D", "", bitrate_str) or "192")
    size_bytes = max(0.0, total_sec) * (kbps * 1000 / 8.0)
    if size_bytes < 1024 * 1024:
        return f"{max(1, round(size_bytes / 1024))} KB"
    return f"{size_bytes / (1024 * 1024):.2f} MB"


def read_raw_srt(srt_file, srt_text):
    if srt_text and srt_text.strip():
        return srt_text, "pasted_subtitles.srt"
    if srt_file:
        path_str = str(srt_file)
        if os.path.exists(path_str):
            with open(path_str, "r", encoding="utf-8-sig") as f:
                return f.read(), os.path.basename(path_str)
    return "", ""


# ==========================================
# 3. VISUAL METRICS & TIMELINE HTML
# ==========================================

def build_metrics_html(cue_count=0, total_sec=0.0, ready_count=0, bitrate="192k", file_label=""):
    est = estimate_mp3_size(total_sec, bitrate) if total_sec > 0 else "0 KB"
    dur = fmt_compact(total_sec) if total_sec > 0 else "00:00"
    ready_cls = "as-metric-ok" if (cue_count > 0 and ready_count == cue_count) else ""
    sub_note = f"<div class='as-file-note'>ဖိုင်: {html.escape(file_label)}</div>" if file_label else ""
    return f"""
    {sub_note}
    <div class="as-metrics">
      <div class="as-metric">
        <div class="as-metric-label">စာတန်းအရေအတွက်</div>
        <div class="as-metric-val">{cue_count}</div>
      </div>
      <div class="as-metric">
        <div class="as-metric-label">စုစုပေါင်းကြာချိန်</div>
        <div class="as-metric-val">{dur}</div>
      </div>
      <div class="as-metric">
        <div class="as-metric-label">အသံထုတ်ပြီး</div>
        <div class="as-metric-val"><span class="{ready_cls}">{ready_count}</span><span class="as-metric-dim"> / {cue_count}</span></div>
      </div>
      <div class="as-metric">
        <div class="as-metric-label">ခန့်မှန်း MP3 ({html.escape(bitrate)})</div>
        <div class="as-metric-val">{est}</div>
      </div>
    </div>
    """


def build_timeline_html(cues, cue_states=None):
    if not cues:
        return """
        <div class="as-timeline-empty">
          SRT ဖိုင် ထည့်သွင်းပြီးပါက မူရင်းမိနစ်/စက္ကန့်အတိုင်း Timeline အကွက်များကို ဤနေရာတွင် ပြသပေးပါမည်။
        </div>
        """

    cue_states = cue_states or {}
    total_sec = max(1.0, max(e for _, e, _ in cues))
    if cue_states:
        for idx, st in cue_states.items():
            if idx < len(cues) and st.get("actual_sec"):
                total_sec = max(total_sec, cues[idx][0] + st["actual_sec"])

    if total_sec <= 20:
        step = 2
    elif total_sec <= 60:
        step = 5
    elif total_sec <= 180:
        step = 15
    elif total_sec <= 600:
        step = 30
    else:
        step = 60

    ticks_html = []
    t = 0
    while t <= total_sec:
        left = (t / total_sec) * 100.0
        ticks_html.append(
            f"<div class='as-tick' style='left:{left:.3f}%'><span>{fmt_compact(t)}</span></div>"
        )
        t += step

    blocks_html = []
    for i, (s, e, txt) in enumerate(cues):
        left = (s / total_sec) * 100.0
        w = max(0.35, ((e - s) / total_sec) * 100.0)
        tip = html.escape(f"#{i+1} ({fmt_compact(s)} → {fmt_compact(e)}) {txt[:70]}")
        st = cue_states.get(i)
        slot_cls = "as-slot"
        fill_html = ""
        if st:
            status = st.get("status")
            if status == "err":
                slot_cls += " as-slot-err"
            elif status in ("ok", "fitted"):
                aw = max(0.3, (st.get("actual_sec", e - s) / total_sec) * 100.0)
                aw = min(100.0 - left, aw)
                fill_cls = "as-fill-fitted" if status == "fitted" else "as-fill-ok"
                fill_html = f"<div class='as-fill {fill_cls}' style='left:{left:.3f}%;width:{aw:.3f}%'></div>"
        label = f"<span>{i+1}</span>" if w > 2.8 else ""
        blocks_html.append(
            f"<div class='{slot_cls}' title='{tip}' style='left:{left:.3f}%;width:{w:.3f}%'>{label}</div>{fill_html}"
        )

    min_w = "100%" if total_sec <= 180 else f"{min(3200, int(total_sec * 6))}px"
    return f"""
    <div class="as-timeline-wrap">
      <div class="as-timeline-head">
        <span class="as-tl-title">အသံအချိန်ဇယား (Timeline)</span>
        <div class="as-tl-legend">
          <span><i class="lg-slot"></i>SRT အကွက်</span>
          <span><i class="lg-ok"></i>ကိုက်ညီ</span>
          <span><i class="lg-fit"></i>အချိန်ညှိပြီး</span>
          <span><i class="lg-err"></i>မအောင်မြင်</span>
        </div>
      </div>
      <div class="as-timeline-scroll">
        <div class="as-timeline-inner" style="min-width:{min_w}">
          <div class="as-ruler">{''.join(ticks_html)}</div>
          <div class="as-track">{''.join(blocks_html)}</div>
        </div>
      </div>
    </div>
    """


def mm_clock(offset_sec=0.0):
    """Colab server က UTC ဖြစ်လို့ မြန်မာစံတော်ချိန် (UTC+6:30) နဲ့ ပြမည်"""
    t = time.time() + offset_sec + 6.5 * 3600
    return time.strftime("%I:%M %p", time.gmtime(t)).lstrip("0")


def build_progress_html(
    done=0, total=0, elapsed=0.0, remaining=None, current_idx=None,
    current_text="", ok=0, fitted=0, failed=0, skipped=0, phase="idle",
):
    """အသံထုတ်နေစဉ် ပြီး/ကျန် ကြောင်းရေ၊ ကုန်ချိန်၊ ကျန်ချိန်ကို ပြသမည့် card"""
    if phase == "idle" or total <= 0:
        return ""

    pct = 100 if phase == "done" else int(done * 100 / total)
    if phase == "done":
        title = "✅ အသံထုတ်ခြင်း ပြီးဆုံးပါပြီ"
        remain_txt = "0 စက္ကန့်"
        finish_txt = mm_clock()
        finish_label = "ပြီးဆုံးချိန်"
    elif phase == "saving":
        title = "💾 MP3 & WAV ဖိုင် သိမ်းဆည်းနေပါသည်…"
        remain_txt = "ခဏစောင့်ပါ"
        finish_txt = "—"
        finish_label = "ခန့်မှန်း ပြီးချိန်"
    else:
        title = "🎙️ အသံထုတ်နေပါသည်…"
        if remaining is None:
            remain_txt = "တွက်ချက်နေသည်…"
            finish_txt = "—"
        else:
            remain_txt = fmt_time_my(remaining)
            finish_txt = mm_clock(remaining)
        finish_label = "ခန့်မှန်း ပြီးချိန်"

    cur_html = ""
    if phase == "running" and current_idx is not None:
        snippet = current_text if len(current_text) <= 90 else current_text[:90] + "…"
        cur_html = (
            f"<div class='as-prog-current'><b>#{current_idx + 1}</b> "
            f"{html.escape(snippet)}</div>"
        )

    run_cls = " as-prog-running" if phase == "running" else ""
    return f"""
    <div class="as-prog{run_cls}">
      <div class="as-prog-head">
        <span class="as-prog-title">{title}</span>
        <span class="as-prog-pct">{pct}%</span>
      </div>
      <div class="as-prog-bar"><div class="as-prog-bar-fill" style="width:{pct}%"></div></div>
      <div class="as-prog-stats">
        <div><div class="as-prog-k">ထုတ်ပြီး</div><div class="as-prog-v">{done} <span class="as-metric-dim">/ {total} ကြောင်း</span></div></div>
        <div><div class="as-prog-k">ကျန်ရှိ</div><div class="as-prog-v">{max(0, total - done)} ကြောင်း</div></div>
        <div><div class="as-prog-k">ကြာချိန်</div><div class="as-prog-v">{fmt_time_my(elapsed)}</div></div>
        <div><div class="as-prog-k">ကျန်ချိန်</div><div class="as-prog-v">{remain_txt}</div></div>
        <div><div class="as-prog-k">{finish_label}</div><div class="as-prog-v">{finish_txt}</div></div>
      </div>
      <div class="as-prog-chips">
        <span class="chip-ok">ကိုက်ညီ {ok - fitted}</span>
        <span class="chip-fit">ညှိပြီး {fitted}</span>
        <span class="chip-err">မအောင်မြင် {failed}</span>
        <span class="chip-skip">ကျော် {skipped}</span>
      </div>
      {cur_html}
    </div>
    """


def cues_to_rows(cues, cue_states=None):
    cue_states = cue_states or {}
    rows = []
    for i, (s, e, t) in enumerate(cues):
        slot_s = f"{e - s:.1f}s"
        st = cue_states.get(i)
        if not st:
            state_txt = "မထုတ်ရသေး"
        elif st["status"] == "ok":
            state_txt = f"ကိုက်ညီ · {st['actual_sec']:.1f}s"
        elif st["status"] == "fitted":
            state_txt = f"ညှိပြီး · {st['speed']:.2f}×"
        elif st["status"] == "skip":
            state_txt = "ကျော်ထား"
        else:
            state_txt = f"အမှား ({st.get('err', 'Error')})"
        rows.append([i + 1, fmt_tc(s), fmt_tc(e), slot_s, t, state_txt])
    return rows


# ==========================================
# 4. EDGE TTS ENGINE (with Rate + Pitch)
# ==========================================

def edge_once(text, voice, rate, pitch):
    path = tempfile.mktemp(suffix=".mp3")

    async def go():
        await edge_tts.Communicate(
            text, voice, rate=rate, pitch=pitch
        ).save(path)

    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(go())
        return AudioSegment.from_file(path)
    finally:
        loop.close()
        if os.path.exists(path):
            os.remove(path)


def edge_one(text, voice, rate, pitch):
    last = None
    for _ in range(3):
        try:
            return edge_once(text, voice, rate, pitch)
        except Exception as e:
            last = e
            time.sleep(1.5)

    parts = [p.strip() for p in re.split(r"(?<=[။!?.])\s*", text) if p.strip()]
    if len(parts) > 1:
        out = AudioSegment.empty()
        ok = False
        for p in parts:
            if not speakable(p):
                continue
            try:
                out += edge_once(p, voice, rate, pitch)
                ok = True
            except Exception:
                pass
        if ok:
            return out

    raise last


# ==========================================
# 5. GEMINI TTS ENGINE (PCM & WAV safe)
# ==========================================

def gemini_one(client, model, text, voice, style_text, retries=4):
    from google.genai import types

    prompt = f"{style_text.strip()}: {text}" if style_text.strip() else text
    cfg = types.GenerateContentConfig(
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)
            )
        ),
    )

    for a in range(retries):
        try:
            r = client.models.generate_content(
                model=model.strip(),
                contents=prompt,
                config=cfg,
            )
            raw_bytes = r.candidates[0].content.parts[0].inline_data.data
            if raw_bytes[:4] == b"RIFF":
                return AudioSegment.from_file(io.BytesIO(raw_bytes), format="wav")
            return AudioSegment(
                data=raw_bytes,
                sample_width=2,
                frame_rate=24000,
                channels=1,
            )
        except Exception as e:
            if a == retries - 1:
                raise gr.Error(f"Gemini TTS error: {e}")
            time.sleep(6 * (a + 1))


# ==========================================
# 6. AUDIO TIMING & SILENCE TRIM
# ==========================================

def trim_silence_seg(seg, silence_thresh=-42, min_silence_len=40, pad_ms=20):
    if len(seg) < 80:
        return seg
    ranges = detect_nonsilent(
        seg, min_silence_len=min_silence_len, silence_thresh=silence_thresh
    )
    if not ranges:
        return seg
    start_i = max(0, ranges[0][0] - pad_ms)
    end_i = min(len(seg), ranges[-1][1] + pad_ms)
    return seg[start_i:end_i]


def fit(seg, target_frames):
    source_frames = int(seg.frame_count())
    if target_frames <= 0 or source_frames <= target_frames:
        return seg, 1.0

    orig_ratio = source_frames / target_frames
    factor = orig_ratio
    filters = []
    while factor > 2.0:
        filters.append("atempo=2")
        factor /= 2.0
    filters.append(f"atempo={factor:.8f}")

    with tempfile.TemporaryDirectory() as folder:
        src = os.path.join(folder, "source.wav")
        dst = os.path.join(folder, "fitted.wav")
        seg.export(src, format="wav")
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error", "-i", src,
                "-filter:a", ",".join(filters), dst,
            ],
            check=True,
        )
        fitted = AudioSegment.from_file(dst, format="wav")

    fitted_frames = int(fitted.frame_count())
    if 0 < fitted_frames <= target_frames:
        return fitted, orig_ratio

    if fitted_frames == 0:
        fitted = seg
        fitted_frames = source_frames
    frame_rate = seg.frame_rate
    faster_rate = math.ceil(fitted_frames * frame_rate / target_frames)
    resampled = fitted._spawn(
        fitted.raw_data, overrides={"frame_rate": faster_rate}
    ).set_frame_rate(frame_rate)
    return resampled, orig_ratio


# ==========================================
# 7. AUTO FILENAME & PREVIEW HELPERS
# ==========================================

def create_output_paths(srt_file, srt_text):
    if srt_file and not (srt_text and srt_text.strip()):
        original_name = os.path.basename(str(srt_file))
        filename = os.path.splitext(original_name)[0]
    else:
        filename = time.strftime("Athan_Studio_%Y%m%d_%H%M%S")

    if not filename.strip():
        filename = "Athan_Studio"

    output_dir = tempfile.mkdtemp(prefix="athan_studio_")
    return (
        os.path.join(output_dir, f"{filename}.mp3"),
        os.path.join(output_dir, f"{filename}.wav"),
    )


def preview_voice(engine, edge_voice, gem_voice, speed, pitch, api_key, model, style_preset, style_note):
    rate = f"{int(speed):+d}%"
    pitch_str = f"{int(pitch):+d}Hz"
    out_dir = tempfile.mkdtemp(prefix="athan_preview_")
    out_path = os.path.join(out_dir, "preview.mp3")

    if engine == "Gemini AI":
        if not api_key or not api_key.strip():
            raise gr.Error("Gemini AI အသံစမ်းနားထောင်ရန် API Key ထည့်ပါ (သို့) Edge TTS (ETTS) ကို ရွေးပါ။")
        from google import genai
        client = genai.Client(api_key=api_key.strip())
        base_style = STYLE_PRESETS.get(style_preset, "")
        full_style = f"{base_style}. {style_note.strip()}".strip(". ") if style_note and style_note.strip() else base_style
        voice_id = GEMINI_LABEL_TO_ID.get(gem_voice, "Kore")
        seg = gemini_one(client, model, PREVIEW_SENTENCE, voice_id, full_style, retries=2)
    else:
        voice_id = EDGE_LABEL_TO_ID.get(edge_voice, "my-MM-NilarNeural")
        seg = edge_one(PREVIEW_SENTENCE, voice_id, rate, pitch_str)

    seg.export(out_path, format="mp3", bitrate="128k")
    return out_path


def inspect_srt_ui(srt_file, srt_text, bitrate):
    raw, fname = read_raw_srt(srt_file, srt_text)
    if not raw.strip():
        return (
            build_metrics_html(0, 0, 0, bitrate, ""),
            build_timeline_html([]),
            [],
        )
    cues = parse_srt(raw)
    total_sec = max((e for _, e, _ in cues), default=0.0)
    return (
        build_metrics_html(len(cues), total_sec, 0, bitrate, fname),
        build_timeline_html(cues),
        cues_to_rows(cues),
    )


def reset_result():
    return (
        None,
        gr.update(value=None, interactive=False),
        gr.update(value=None, interactive=False),
        "",
        "",
    )


def on_file_upload(srt_file, bitrate):
    m_html, tl_html, rows = inspect_srt_ui(srt_file, "", bitrate)
    return "", *reset_result(), m_html, tl_html, rows


def on_file_clear(bitrate):
    m_html, tl_html, rows = inspect_srt_ui(None, "", bitrate)
    return *reset_result(), m_html, tl_html, rows


def on_text_paste(srt_text, bitrate):
    m_html, tl_html, rows = inspect_srt_ui(None, srt_text, bitrate)
    return None, *reset_result(), m_html, tl_html, rows


def load_sample(sample_text, bitrate):
    m_html, tl_html, rows = inspect_srt_ui(None, sample_text, bitrate)
    return None, sample_text, *reset_result(), m_html, tl_html, rows


# ==========================================
# 8. MAIN SRT TO MP3 FUNCTION
# ==========================================

def run(
    srt_file,
    srt_text,
    engine,
    edge_voice,
    gem_voice,
    speed,
    pitch,
    api_key,
    model,
    style_preset,
    style_note,
    timing_mode_label,
    auto_trim,
    bitrate,
):
    raw, fname = read_raw_srt(srt_file, srt_text)
    if not raw.strip():
        raise gr.Error("SRT ဖိုင် upload လုပ်ပါ (သို့) စာသားကို paste လုပ်ပါ။")

    cues = parse_srt(raw)
    if not cues:
        raise gr.Error("SRT ထဲမှာ subtitle မတွေ့ပါ — timestamp format စစ်ဆေးပါ။")

    client = None
    full_style = ""
    if engine == "Gemini AI":
        if not api_key or not api_key.strip():
            raise gr.Error("Gemini API Key ထည့်ပါ (သို့) Edge TTS (ETTS) ကို ပြောင်းသုံးပါ။")
        from google import genai
        client = genai.Client(api_key=api_key.strip())
        base_style = STYLE_PRESETS.get(style_preset, "")
        full_style = f"{base_style}. {style_note.strip()}".strip(". ") if style_note and style_note.strip() else base_style

    rate = f"{int(speed):+d}%"
    pitch_str = f"{int(pitch):+d}Hz"
    mode = TIMING_MODES.get(timing_mode_label, "auto-fit")

    sample_rate = 24000
    frames_per_ms = sample_rate // 1000
    sample_width = 2
    bytes_per_ms = frames_per_ms * sample_width

    total_ms = round(max(e for _, e, _ in cues) * 1000) + 300
    audio_data = bytearray(total_ms * bytes_per_ms)
    written_end = 0

    log = []
    cue_states = {}
    ok_count = 0
    fitted_count = 0

    t0 = time.time()
    n = len(cues)
    err_count = 0
    skip_count = 0
    tts_time = 0.0      # TTS ထုတ်ရာမှာ တကယ်ကုန်သွားတဲ့ အချိန် (ETA တွက်ရန်)
    tts_done = 0        # TTS ထုတ်ပြီးသော (ကျော်ထားခြင်း မပါ) ကြောင်းရေ
    speak_left = sum(1 for _, _, x in cues if speakable(clean_text(x)))
    refresh_every = max(1, n // 25)   # Timeline/Table ကို ခဏခဏ မဆွဲမိစေရန်
    keep = gr.update()

    def progress_card(done, cur_idx=None, cur_text="", phase="running"):
        elapsed = time.time() - t0
        if phase != "running" or tts_done == 0:
            remaining = None
        else:
            remaining = (tts_time / tts_done) * speak_left
        return build_progress_html(
            done=done, total=n, elapsed=elapsed, remaining=remaining,
            current_idx=cur_idx, current_text=cur_text,
            ok=ok_count, fitted=fitted_count, failed=err_count,
            skipped=skip_count, phase=phase,
        )

    def live_update(done, cur_idx=None, cur_text="", full=False):
        if full:
            m = build_metrics_html(n, max(e for _, e, _ in cues), ok_count, bitrate, fname)
            tl = build_timeline_html(cues, cue_states)
            rows = cues_to_rows(cues, cue_states)
        else:
            m = tl = rows = keep
        status_txt = f"ထုတ်ပြီး {done}/{n} ကြောင်း"
        return (keep, keep, keep, status_txt, m, tl, rows,
                progress_card(done, cur_idx, cur_text))

    yield live_update(0, 0, clean_text(cues[0][2]), full=True)

    for i, (s, e, t) in enumerate(cues):
        cleaned = clean_text(t)
        if not speakable(cleaned):
            log.append(f"#{i+1} ကျော်လိုက်သည် (ဖတ်စရာစာ မရှိ)")
            cue_states[i] = {"status": "skip"}
            skip_count += 1
            continue

        # လက်ရှိ ဖတ်နေသော စာကြောင်းကို ပြမည်
        yield live_update(i, i, cleaned)
        cue_t0 = time.time()

        try:
            if engine == "Gemini AI":
                voice_id = GEMINI_LABEL_TO_ID.get(gem_voice, "Kore")
                seg = gemini_one(client, model, cleaned, voice_id, full_style)
                time.sleep(0.8)
            else:
                voice_id = EDGE_LABEL_TO_ID.get(edge_voice, "my-MM-NilarNeural")
                seg = edge_one(cleaned, voice_id, rate, pitch_str)
        except gr.Error:
            raise
        except Exception as ex:
            err_name = type(ex).__name__
            log.append(f"#{i+1} မအောင်မြင်ပါ: {cleaned[:40]}… ({err_name})")
            cue_states[i] = {"status": "err", "err": err_name}
            err_count += 1
            tts_time += time.time() - cue_t0
            tts_done += 1
            speak_left -= 1
            yield live_update(i + 1, full=True)
            continue

        seg = seg.set_channels(1).set_frame_rate(sample_rate).set_sample_width(sample_width)
        if auto_trim:
            seg = trim_silence_seg(seg)

        start_ms = round(s * 1000)
        slot_ms = max(250, round(e * 1000) - start_ms)
        next_start_ms = round(cues[i + 1][0] * 1000) if i + 1 < n else None
        gap_ms = max(250, next_start_ms - start_ms - 60) if next_start_ms is not None else None

        ratio = 1.0
        if mode == "auto-fit":
            target_ms = min(slot_ms, gap_ms) if gap_ms is not None else slot_ms
            seg, ratio = fit(seg, target_ms * frames_per_ms)
        elif mode == "use-gap" and gap_ms is not None:
            seg, ratio = fit(seg, gap_ms * frames_per_ms)

        if len(seg) > 20:
            seg = seg.fade_in(5).fade_out(5)

        start_byte = start_ms * bytes_per_ms
        cue_bytes = seg.raw_data
        end_byte = start_byte + len(cue_bytes)

        if end_byte > len(audio_data):
            audio_data.extend(bytes(end_byte - len(audio_data) + 300 * bytes_per_ms))

        if start_byte < written_end:
            existing = seg._spawn(bytes(audio_data[start_byte:end_byte]))
            cue_bytes = existing.overlay(seg).raw_data

        audio_data[start_byte:end_byte] = cue_bytes
        written_end = max(written_end, end_byte)

        actual_sec = len(seg) / 1000.0
        is_fitted = ratio > 1.02
        if is_fitted:
            fitted_count += 1
        cue_states[i] = {
            "status": "fitted" if is_fitted else "ok",
            "actual_sec": actual_sec,
            "speed": ratio,
        }
        ok_count += 1
        tts_time += time.time() - cue_t0
        tts_done += 1
        speak_left -= 1
        is_refresh = (i + 1) % refresh_every == 0 or i + 1 == n
        yield live_update(i + 1, full=is_refresh)

    if ok_count == 0:
        raise gr.Error(
            "အသံတစ်ခုမှ မထွက်ပါ။ SRT သည် Zawgyi ဖြစ်နေနိုင်ပါသည် (Unicode ပြောင်းပါ) "
            "သို့မဟုတ် Edge TTS ကို ပြန်စမ်းပါ။"
        )

    yield (keep, keep, keep, "MP3 & WAV ဖိုင် သိမ်းဆည်းနေပါသည်...",
           keep, build_timeline_html(cues, cue_states), cues_to_rows(cues, cue_states),
           progress_card(n, phase="saving"))

    mp3_path, wav_path = create_output_paths(srt_file, srt_text)
    final = AudioSegment(
        data=bytes(audio_data),
        sample_width=sample_width,
        frame_rate=sample_rate,
        channels=1,
    )
    del audio_data

    final.export(mp3_path, format="mp3", bitrate=bitrate)
    final.export(wav_path, format="wav")

    if hasattr(audio, "temp_files"):
        audio.temp_files.add(mp3_path)
        audio.temp_files.add(wav_path)

    final_sec = len(final) / 1000.0
    summary = (
        f"အောင်မြင်: {ok_count}/{n} ကြောင်း"
        f" · အချိန်ညှိပြီး: {fitted_count} ကြောင်း\n"
        f"ဖိုင်အမည်: {os.path.basename(mp3_path)} ({bitrate})\n"
        f"စုစုပေါင်းအသံကြာချိန်: {fmt_compact(final_sec)}"
        f" · ထုတ်လုပ်ချိန်: {fmt_time_my(time.time() - t0)}"
    )
    if log:
        summary += "\n\nပြဿနာရှိ/ကျော်ထားသော အကြောင်းများ:\n" + "\n".join(log[:30])

    yield (
        mp3_path,
        gr.update(value=mp3_path, interactive=True),
        gr.update(value=wav_path, interactive=True),
        summary,
        build_metrics_html(n, final_sec, ok_count, bitrate, fname),
        build_timeline_html(cues, cue_states),
        cues_to_rows(cues, cue_states),
        progress_card(n, phase="done"),
    )


# ==========================================
# 9. DUAL-THEME HIGH-CONTRAST CSS (LIGHT + DARK)
# ==========================================

CSS = """
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600&family=Noto+Sans+Myanmar:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

/* ---------- LIGHT STUDIO TOKENS ---------- */
:root {
    --as-bg: #EEF2F6;
    --as-surface: #FFFFFF;
    --as-surface-alt: #F8FAFC;
    --as-input: #F8FAFC;
    --as-border: #CBD5E1;
    --as-border-soft: #E2E8F0;
    --as-ink: #0F172A;
    --as-ink-soft: #334155;
    --as-muted: #475569;
    --as-dim: #94A3B8;
    --as-accent: #0F766E;
    --as-accent-hover: #115E59;
    --as-ok: #047857;
    --as-slot-bg: #DCE4EE;
    --as-slot-border: #94A3B8;
    --as-slot-ink: #1E293B;
    --as-btn-dark: #0F172A;
    --as-btn-dark-hover: #1E293B;
    --as-shadow: 0 1px 2px rgba(15, 23, 42, 0.05);

    /* Gradio native vars synced to Light */
    --body-background-fill: #EEF2F6 !important;
    --body-text-color: #0F172A !important;
    --body-text-color-subdued: #475569 !important;
    --background-fill-primary: #FFFFFF !important;
    --background-fill-secondary: #F8FAFC !important;
    --block-background-fill: #FFFFFF !important;
    --block-border-color: #CBD5E1 !important;
    --block-label-text-color: #1E293B !important;
    --block-title-text-color: #0F172A !important;
    --border-color-primary: #CBD5E1 !important;
    --border-color-accent: #0F766E !important;
    --input-background-fill: #F8FAFC !important;
    --input-border-color: #CBD5E1 !important;
    --input-placeholder-color: #64748B !important;
    --checkbox-label-text-color: #0F172A !important;
    --checkbox-label-background-fill: #F1F5F9 !important;
    --checkbox-label-background-fill-hover: #E2E8F0 !important;
    --checkbox-label-background-fill-selected: #0F766E !important;
    --checkbox-label-text-color-selected: #FFFFFF !important;
    --checkbox-border-color: #94A3B8 !important;
    --table-even-background-fill: #FFFFFF !important;
    --table-odd-background-fill: #F8FAFC !important;
    --table-border-color: #E2E8F0 !important;
}

/* ---------- DARK STUDIO TOKENS ---------- */
html.dark, body.dark, .dark {
    --as-bg: #0B1120;
    --as-surface: #111827;
    --as-surface-alt: #1E293B;
    --as-input: #0F172A;
    --as-border: #334155;
    --as-border-soft: #1E293B;
    --as-ink: #F1F5F9;
    --as-ink-soft: #CBD5E1;
    --as-muted: #94A3B8;
    --as-dim: #475569;
    --as-accent: #0D9488;
    --as-accent-hover: #0F766E;
    --as-ok: #34D399;
    --as-slot-bg: #1E293B;
    --as-slot-border: #475569;
    --as-slot-ink: #E2E8F0;
    --as-btn-dark: #E2E8F0;
    --as-btn-dark-hover: #FFFFFF;
    --as-shadow: 0 1px 3px rgba(0, 0, 0, 0.35);

    /* Gradio native vars synced to Dark */
    --body-background-fill: #0B1120 !important;
    --body-text-color: #F1F5F9 !important;
    --body-text-color-subdued: #94A3B8 !important;
    --background-fill-primary: #111827 !important;
    --background-fill-secondary: #1E293B !important;
    --block-background-fill: #111827 !important;
    --block-border-color: #334155 !important;
    --block-label-text-color: #E2E8F0 !important;
    --block-title-text-color: #F8FAFC !important;
    --border-color-primary: #334155 !important;
    --border-color-accent: #14B8A6 !important;
    --input-background-fill: #0F172A !important;
    --input-border-color: #334155 !important;
    --input-placeholder-color: #64748B !important;
    --checkbox-label-text-color: #E2E8F0 !important;
    --checkbox-label-background-fill: #1E293B !important;
    --checkbox-label-background-fill-hover: #334155 !important;
    --checkbox-label-background-fill-selected: #0D9488 !important;
    --checkbox-label-text-color-selected: #FFFFFF !important;
    --checkbox-border-color: #475569 !important;
    --table-even-background-fill: #111827 !important;
    --table-odd-background-fill: #0F172A !important;
    --table-border-color: #1E293B !important;
}

body, .gradio-container {
    background-color: var(--as-bg) !important;
    color: var(--as-ink) !important;
    font-family: 'Plus Jakarta Sans', 'Noto Sans Myanmar', system-ui, sans-serif !important;
}

.gradio-container {
    max-width: 1320px !important;
    margin: 0 auto !important;
    padding: 0 16px 36px !important;
}

button, input, textarea, select, label, p, h1, h2, h3, li, td, th, span {
    font-family: 'Plus Jakarta Sans', 'Noto Sans Myanmar', system-ui, sans-serif !important;
}

/* Guarantee readable text in both Light & Dark */
.prose, .prose *, label, .gr-prose, .markdown-text, .label-wrap span {
    color: var(--as-ink) !important;
}

input[type="text"], input[type="password"], input[type="number"], textarea, select {
    background-color: var(--as-input) !important;
    color: var(--as-ink) !important;
    border: 1px solid var(--as-border) !important;
    border-radius: 8px !important;
    line-height: 1.7 !important;
}

footer { display: none !important; }

/* Top Bar */
#as-header-row {
    background: var(--as-surface) !important;
    border-bottom: 1px solid var(--as-border) !important;
    margin: 0 -16px 20px !important;
    padding: 10px 24px !important;
    align-items: center !important;
    gap: 12px !important;
}

.as-brand-wrap {
    display: flex;
    align-items: baseline;
    gap: 14px;
    flex-wrap: wrap;
}

.as-brand {
    font-size: 1.12rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    color: var(--as-ink) !important;
    white-space: nowrap;
}

.as-brand-sub {
    font-size: 0.8rem;
    color: var(--as-muted) !important;
    white-space: nowrap;
}

#as-theme-btn {
    background: var(--as-surface-alt) !important;
    color: var(--as-ink) !important;
    border: 1px solid var(--as-border) !important;
    border-radius: 8px !important;
    font-size: 0.78rem !important;
    font-weight: 600 !important;
    min-height: 36px !important;
    padding: 0 14px !important;
    box-shadow: none !important;
    white-space: nowrap !important;
}
#as-theme-btn:hover {
    border-color: var(--as-accent) !important;
}

/* Flat hairline studio panels */
.as-panel {
    background: var(--as-surface) !important;
    border: 1px solid var(--as-border) !important;
    border-radius: 10px !important;
    padding: 16px !important;
    box-shadow: var(--as-shadow) !important;
}

.as-divider {
    border: none;
    border-top: 1px solid var(--as-border-soft);
    margin: 12px 0;
}

/* Unboxed 4-Column Metrics Strip */
.as-file-note {
    font-size: 0.76rem;
    color: var(--as-muted) !important;
    margin-bottom: 6px;
    font-family: 'JetBrains Mono', monospace !important;
}

.as-metrics {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    background: var(--as-surface);
    border: 1px solid var(--as-border);
    border-radius: 10px;
    box-shadow: var(--as-shadow);
    overflow: hidden;
}

.as-metric {
    padding: 13px 16px;
    border-right: 1px solid var(--as-border-soft);
}
.as-metric:last-child { border-right: none; }

.as-metric-label {
    font-size: 0.74rem;
    color: var(--as-muted) !important;
    margin-bottom: 3px;
}

.as-metric-val {
    font-size: 1.18rem;
    font-weight: 700;
    color: var(--as-ink) !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-variant-numeric: tabular-nums;
}

.as-metric-ok { color: var(--as-ok) !important; }
.as-metric-dim { color: var(--as-dim) !important; font-weight: 400; }

/* Visual Timeline Track */
.as-timeline-empty {
    background: var(--as-surface);
    border: 1px dashed var(--as-border);
    border-radius: 10px;
    padding: 18px 16px;
    font-size: 0.82rem;
    color: var(--as-muted) !important;
    text-align: center;
}

.as-timeline-wrap {
    background: var(--as-surface);
    border: 1px solid var(--as-border);
    border-radius: 10px;
    box-shadow: var(--as-shadow);
    overflow: hidden;
}

.as-timeline-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 10px 14px;
    border-bottom: 1px solid var(--as-border-soft);
    font-size: 0.76rem;
}

.as-tl-title { font-weight: 700; color: var(--as-ink) !important; }

.as-tl-legend {
    display: flex;
    align-items: center;
    gap: 12px;
    color: var(--as-muted) !important;
    flex-wrap: wrap;
}

.as-tl-legend span { display: inline-flex; align-items: center; gap: 5px; color: var(--as-muted) !important; }
.as-tl-legend i { display: inline-block; width: 10px; height: 8px; border-radius: 2px; }
.lg-slot { background: var(--as-slot-bg); border: 1px solid var(--as-slot-border); }
.lg-ok { background: #0D9488; }
.lg-fit { background: #D97706; }
.lg-err { background: #DC2626; }

.as-timeline-scroll { overflow-x: auto; padding: 10px 14px 14px; }
.as-timeline-inner { position: relative; }

.as-ruler {
    position: relative;
    height: 18px;
    border-bottom: 1px solid var(--as-border-soft);
    margin-bottom: 6px;
}

.as-tick {
    position: absolute;
    top: 0;
    font-size: 10px;
    color: var(--as-muted) !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-variant-numeric: tabular-nums;
}

.as-track {
    position: relative;
    height: 46px;
    background: var(--as-surface-alt);
    border: 1px solid var(--as-border);
    border-radius: 6px;
    overflow: hidden;
}

.as-slot {
    position: absolute;
    top: 5px;
    bottom: 5px;
    background: var(--as-slot-bg);
    border: 1px solid var(--as-slot-border);
    border-radius: 3px;
    font-size: 10px;
    color: var(--as-slot-ink) !important;
    font-family: 'JetBrains Mono', monospace !important;
    padding: 0 4px;
    line-height: 32px;
    overflow: hidden;
    white-space: nowrap;
}

.as-slot-err {
    background: rgba(220, 38, 38, 0.16);
    border-color: #EF4444;
    color: #EF4444 !important;
}

.as-fill {
    position: absolute;
    bottom: 5px;
    height: 12px;
    border-radius: 0 0 3px 3px;
    pointer-events: none;
}
.as-fill-ok { background: #0D9488; }
.as-fill-fitted { background: #D97706; }

/* Live Generation Progress Card */
.as-prog {
    background: var(--as-surface);
    border: 1px solid var(--as-border);
    border-radius: 10px;
    box-shadow: var(--as-shadow);
    padding: 14px 16px;
}
.as-prog-running { border-color: var(--as-accent); }
.as-prog-head {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    margin-bottom: 8px;
}
.as-prog-title { font-weight: 700; font-size: 0.9rem; color: var(--as-ink) !important; }
.as-prog-pct {
    font-family: 'JetBrains Mono', monospace !important;
    font-weight: 700;
    font-size: 1.05rem;
    color: var(--as-accent) !important;
    font-variant-numeric: tabular-nums;
}
.as-prog-bar {
    height: 10px;
    background: var(--as-surface-alt);
    border: 1px solid var(--as-border-soft);
    border-radius: 999px;
    overflow: hidden;
}
.as-prog-bar-fill {
    height: 100%;
    background: var(--as-accent);
    border-radius: 999px;
    transition: width 400ms ease;
}
.as-prog-running .as-prog-bar-fill {
    background-image: linear-gradient(45deg, rgba(255,255,255,.18) 25%, transparent 25%,
        transparent 50%, rgba(255,255,255,.18) 50%, rgba(255,255,255,.18) 75%, transparent 75%);
    background-size: 18px 18px;
    animation: as-stripes 1s linear infinite;
}
@keyframes as-stripes { from { background-position: 0 0; } to { background-position: 18px 0; } }
.as-prog-stats {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 10px;
    margin-top: 12px;
}
.as-prog-k { font-size: 0.72rem; color: var(--as-muted) !important; margin-bottom: 2px; }
.as-prog-v {
    font-size: 0.92rem;
    font-weight: 700;
    color: var(--as-ink) !important;
    font-variant-numeric: tabular-nums;
}
.as-prog-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; }
.as-prog-chips span {
    font-size: 0.72rem;
    padding: 2px 9px;
    border-radius: 999px;
    border: 1px solid var(--as-border);
    color: var(--as-ink-soft) !important;
}
.as-prog-chips .chip-ok { border-color: #0D9488; }
.as-prog-chips .chip-fit { border-color: #D97706; }
.as-prog-chips .chip-err { border-color: #DC2626; }
.as-prog-current {
    margin-top: 10px;
    padding: 8px 10px;
    background: var(--as-surface-alt);
    border-left: 3px solid var(--as-accent);
    border-radius: 4px;
    font-size: 0.82rem;
    line-height: 1.7;
    color: var(--as-ink-soft) !important;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

/* Buttons */
#as-generate-btn {
    min-height: 48px !important;
    font-size: 0.94rem !important;
    font-weight: 700 !important;
    border-radius: 8px !important;
    background: var(--as-accent) !important;
    color: #FFFFFF !important;
    border: 1px solid var(--as-accent) !important;
    box-shadow: none !important;
    transition: background-color 150ms ease !important;
}
#as-generate-btn:hover { background: var(--as-accent-hover) !important; }
#as-generate-btn span { color: #FFFFFF !important; }

#as-dl-mp3 {
    min-height: 44px !important;
    font-size: 0.88rem !important;
    font-weight: 700 !important;
    border-radius: 8px !important;
    background: var(--as-btn-dark) !important;
    color: var(--as-surface) !important;
    border: 1px solid var(--as-btn-dark) !important;
    box-shadow: none !important;
}
#as-dl-mp3:hover { background: var(--as-btn-dark-hover) !important; }
#as-dl-mp3[disabled], #as-dl-wav[disabled] { opacity: 0.42 !important; }

#as-dl-wav, #as-preview-btn, .as-ghost-btn {
    border-radius: 8px !important;
    background: var(--as-surface-alt) !important;
    color: var(--as-ink) !important;
    border: 1px solid var(--as-border) !important;
    font-size: 0.8rem !important;
    font-weight: 600 !important;
    box-shadow: none !important;
}
#as-dl-wav:hover, #as-preview-btn:hover, .as-ghost-btn:hover {
    border-color: var(--as-accent) !important;
}

/* Radio & Checkbox selected readability */
label.selected, label.selected span {
    background: var(--as-accent) !important;
    color: #FFFFFF !important;
    border-color: var(--as-accent) !important;
}

/* Dataframe readability */
table td, table th {
    color: var(--as-ink) !important;
    border-color: var(--as-border-soft) !important;
    line-height: 1.65 !important;
}

@media (max-width: 768px) {
    #as-header-row { padding: 10px 14px !important; }
    .as-brand-sub { display: none; }
    .as-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .as-metric { border-bottom: 1px solid var(--as-border-soft); }
    .as-prog-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
"""

theme = gr.themes.Base(
    primary_hue=gr.themes.colors.teal,
    neutral_hue=gr.themes.colors.slate,
    radius_size=gr.themes.sizes.radius_md,
)


def on_engine_or_gender_change(engine, gender_choice, cur_edge, cur_gem):
    is_gemini = engine == "Gemini AI"
    e_choices = filter_edge_voices(gender_choice)
    g_choices = filter_gemini_voices(gender_choice)
    e_val = cur_edge if cur_edge in e_choices else e_choices[0]
    g_val = cur_gem if cur_gem in g_choices else g_choices[0]
    return (
        gr.update(choices=e_choices, value=e_val, visible=not is_gemini),
        gr.update(choices=g_choices, value=g_val, visible=is_gemini),
        gr.update(visible=not is_gemini),
        gr.update(visible=not is_gemini),
        gr.update(visible=is_gemini),
        gr.update(visible=is_gemini),
        gr.update(visible=is_gemini),
        gr.update(visible=is_gemini),
    )


# ==========================================
# 10. GRADIO COMPATIBILITY & CACHE CLEANUP
# ==========================================

_params = inspect.signature(gr.Blocks.__init__).parameters
blocks_kwargs = {"title": "Athan Studio — Myanmar SRT to MP3"}

PORT = 7860
launch_kwargs = {
    "server_name": "0.0.0.0",
    "server_port": PORT,
    "share": True,
    "prevent_thread_lock": True,
}

if "css" in _params:
    blocks_kwargs.update(css=CSS, theme=theme)
else:
    launch_kwargs.update(css=CSS, theme=theme)

if "delete_cache" in _params:
    blocks_kwargs["delete_cache"] = (600, 3600)


# ==========================================
# 11. CLOUDFLARE PUBLIC LINK
# ==========================================

CF_URL = {"url": None, "state": "စတင်ရန် စောင့်နေသည်"}


def _download_cloudflared():
    if os.path.exists("cloudflared") and os.path.getsize("cloudflared") > 1_000_000:
        return
    if os.path.exists("cloudflared"):
        os.remove("cloudflared")
    print("⏬ cloudflared ဒေါင်းလုဒ်ဆွဲနေသည်...", flush=True)
    import urllib.request
    urllib.request.urlretrieve(
        "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64",
        "cloudflared",
    )
    os.chmod("cloudflared", 0o755)
    print("✅ cloudflared ဒေါင်းလုဒ် ပြီးပါပြီ", flush=True)


def _cloudflare_worker(port, timeout=60, retries=3):
    try:
        subprocess.run(["pkill", "-f", "cloudflared tunnel"], check=False, timeout=10)
        _download_cloudflared()
    except Exception as ex:
        CF_URL["state"] = f"ဒေါင်းလုဒ် error: {ex}"
        print("❌ Cloudflare ဒေါင်းလုဒ် error:", ex, flush=True)
        return

    for attempt in range(1, retries + 1):
        print(f"☁️ Cloudflare tunnel စတင်နေသည် ({attempt}/{retries})...", flush=True)
        p = subprocess.Popen(
            [
                "./cloudflared", "tunnel", "--no-autoupdate",
                "--protocol", "http2",
                "--url", f"http://127.0.0.1:{port}",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        box = {"url": None, "ready": False, "log": []}

        def _reader(proc=p, box=box):
            for line in proc.stdout:
                box["log"].append(line.rstrip())
                m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line)
                if m and not box["url"]:
                    box["url"] = m.group(0)
                if "Registered tunnel connection" in line:
                    box["ready"] = True

        threading.Thread(target=_reader, daemon=True).start()

        t0 = time.time()
        while time.time() - t0 < timeout:
            if box["url"] and box["ready"]:
                break
            if p.poll() is not None:
                break
            time.sleep(0.5)

        if box["url"]:
            CF_URL["url"] = box["url"]
            CF_URL["state"] = "ready"
            print("\n" + "=" * 60, flush=True)
            print("✅ Cloudflare LINK :", box["url"], flush=True)
            print("=" * 60 + "\n", flush=True)
            return

        print("⚠️ Cloudflare link မရပါ။ cloudflared log (နောက်ဆုံး ၈ ကြောင်း):", flush=True)
        for l in box["log"][-8:]:
            print("   ", l, flush=True)
        try:
            p.kill()
        except Exception:
            pass
        time.sleep(2)

    CF_URL["state"] = "failed"
    print("❌ Cloudflare link မထွက်ပါ — Gradio link ကိုသာ သုံးပါ", flush=True)


def start_cloudflared(port):
    """Background thread မှာ Cloudflare link ထုတ်မည် (UI ကို မပိတ်ဆို့ပါ)။"""
    t = threading.Thread(target=_cloudflare_worker, args=(port,), daemon=True)
    t.start()
    return t


# ==========================================
# 12. BUILD STUDIO WORKBENCH UI
# ==========================================

with gr.Blocks(**blocks_kwargs) as demo:
    # Top Bar with working Light / Dark toggle
    with gr.Row(elem_id="as-header-row"):
        with gr.Column(scale=9, min_width=200):
            gr.HTML(
                """
                <div class="as-brand-wrap">
                  <span class="as-brand">အသံ Studio</span>
                  <span class="as-brand-sub">မြန်မာ SRT ➜ မိနစ်အတိုင်း MP3 · ETTS & Gemini AI</span>
                </div>
                """
            )
        with gr.Column(scale=1, min_width=130):
            theme_btn = gr.Button("☀ / ☾ Theme", elem_id="as-theme-btn", size="sm")

    theme_btn.click(
        fn=None,
        inputs=None,
        outputs=None,
        js="""() => {
            const isDark = document.body.classList.toggle('dark');
            document.documentElement.classList.toggle('dark', isDark);
        }""",
    )

    with gr.Row(equal_height=False):
        # ---------- LEFT SIDEBAR ----------
        with gr.Column(scale=4, min_width=300):
            with gr.Group(elem_classes="as-panel"):
                gr.Markdown("**၁။ အသံထုတ်စနစ် (TTS Engine)**")
                engine = gr.Radio(
                    ["Edge TTS (ETTS)", "Gemini AI"],
                    value="Edge TTS (ETTS)",
                    show_label=False,
                )

                gr.HTML("<hr class='as-divider'>")
                gr.Markdown("**၂။ အသံရွေးချယ်ရန် (ကျား / မ)**")
                gender_filter = gr.Radio(
                    ["အားလုံး", "မ (Female)", "ကျား (Male)"],
                    value="အားလုံး",
                    show_label=False,
                )

                edge_voice = gr.Dropdown(
                    choices=filter_edge_voices("အားလုံး"),
                    value=EDGE_VOICE_META[0]["label"],
                    label="Edge TTS အသံ",
                )
                gem_voice = gr.Dropdown(
                    choices=filter_gemini_voices("အားလုံး"),
                    value=filter_gemini_voices("အားလုံး")[0],
                    label="Gemini AI အသံ (30 မျိုး)",
                    visible=False,
                )

                preview_btn = gr.Button(
                    "▶ အသံ စမ်းနားထောင်မည်",
                    elem_id="as-preview-btn",
                    size="sm",
                )
                preview_audio = gr.Audio(
                    label="နမူနာအသံ",
                    type="filepath",
                    autoplay=True,
                    interactive=False,
                )

                gr.HTML("<hr class='as-divider'>")

                # Edge TTS sliders
                speed = gr.Slider(
                    -40, 60, value=0, step=5,
                    label="အပြောအမြန်နှုန်း — Rate (%)",
                    visible=True,
                )
                pitch = gr.Slider(
                    -20, 20, value=0, step=2,
                    label="အသံအနိမ့်အမြင့် — Pitch (Hz)",
                    visible=True,
                )

                # Gemini TTS controls
                style_preset = gr.Dropdown(
                    choices=list(STYLE_PRESETS.keys()),
                    value="သဘာဝကျကျ (ပုံမှန်)",
                    label="အသံနေအသံထား (Style)",
                    visible=False,
                )
                style_note = gr.Textbox(
                    label="ထပ်ဆောင်းညွှန်ကြားချက် (Optional)",
                    placeholder="ဥပမာ - ဖြည်းဖြည်းနဲ့ နွေးထွေးစွာ ပြောပါ",
                    visible=False,
                )
                api_key = gr.Textbox(
                    label="Gemini API Key",
                    type="password",
                    value=default_key(),
                    visible=False,
                )
                model = gr.Textbox(
                    label="Gemini TTS Model",
                    value="gemini-2.5-flash-preview-tts",
                    visible=False,
                )

                gr.HTML("<hr class='as-divider'>")
                gr.Markdown("**၃။ မိနစ်/စက္ကန့် ချိန်ညှိမှု & MP3**")
                timing_mode = gr.Radio(
                    choices=list(TIMING_MODES.keys()),
                    value="SRT အချိန်အတိုင်း အတိအကျညှိ (Auto-Fit)",
                    show_label=False,
                )
                auto_trim = gr.Checkbox(
                    value=True,
                    label="အစ/အဆုံး အသံတိတ်အပိုင်းများကို အလိုအလျောက်ဖြတ်မည်",
                )
                bitrate = gr.Radio(
                    choices=["128k", "192k", "256k"],
                    value="192k",
                    label="MP3 အရည်အသွေး (Bitrate)",
                )

        # ---------- RIGHT MAIN WORKSPACE ----------
        with gr.Column(scale=8, min_width=340):
            metrics_html = gr.HTML(build_metrics_html(0, 0, 0, "192k", ""))

            with gr.Group(elem_classes="as-panel"):
                with gr.Tabs():
                    with gr.Tab("SRT ဖိုင်တင်ရန်"):
                        srt_file = gr.File(
                            label="Myanmar .srt / .vtt / .txt ဖိုင်ကို ဆွဲထည့်ပါ",
                            file_types=[".srt", ".vtt", ".txt"],
                            type="filepath",
                        )
                    with gr.Tab("စာသား ကူးထည့်ရန်"):
                        srt_text = gr.Textbox(
                            label="SRT စာသား",
                            lines=6,
                            placeholder="1\n00:00:00,500 --> 00:00:04,200\nမင်္ဂလာပါ။",
                        )

                with gr.Row():
                    sample1_btn = gr.Button(
                        "နမူနာ ၁ — ရန်ကုန်မြို့ နံနက်ခင်း",
                        size="sm",
                        elem_classes="as-ghost-btn",
                    )
                    sample2_btn = gr.Button(
                        "နမူနာ ၂ — ဗီဒီယို အသံသွင်းနည်း",
                        size="sm",
                        elem_classes="as-ghost-btn",
                    )

            btn = gr.Button(
                "အသံအားလုံး ထုတ်မည် (Generate MP3)",
                variant="primary",
                elem_id="as-generate-btn",
            )

            progress_html = gr.HTML("")

            timeline_html = gr.HTML(build_timeline_html([]))

            with gr.Group(elem_classes="as-panel"):
                gr.Markdown("**ရလဒ်နှင့် ဒေါင်းလုဒ် (Master Audio)**")
                audio = gr.Audio(
                    label="အစအဆုံး နားထောင်စစ်ဆေးရန်",
                    type="filepath",
                    interactive=False,
                )
                with gr.Row():
                    dl_mp3 = gr.DownloadButton(
                        "⬇ MP3 ဒေါင်းလုဒ်",
                        interactive=False,
                        elem_id="as-dl-mp3",
                    )
                    dl_wav = gr.DownloadButton(
                        "⬇ WAV ဒေါင်းလုဒ်",
                        interactive=False,
                        elem_id="as-dl-wav",
                    )
                status = gr.Textbox(
                    label="အခြေအနေ / မှတ်တမ်း",
                    lines=3,
                    interactive=False,
                )

            with gr.Accordion("စာတန်းထိုးစာရင်း (Subtitle Cues)", open=True):
                cue_table = gr.Dataframe(
                    headers=["#", "စချိန်", "ပြီးချိန်", "ကြာချိန်", "မြန်မာ စာတန်းထိုး", "အခြေအနေ"],
                    datatype=["number", "str", "str", "str", "str", "str"],
                    interactive=False,
                    wrap=True,
                )

    # ---------- EVENTS ----------
    engine.change(
        on_engine_or_gender_change,
        [engine, gender_filter, edge_voice, gem_voice],
        [edge_voice, gem_voice, speed, pitch, api_key, model, style_preset, style_note],
    )
    gender_filter.change(
        on_engine_or_gender_change,
        [engine, gender_filter, edge_voice, gem_voice],
        [edge_voice, gem_voice, speed, pitch, api_key, model, style_preset, style_note],
    )

    bitrate.change(
        inspect_srt_ui,
        [srt_file, srt_text, bitrate],
        [metrics_html, timeline_html, cue_table],
    )

    preview_btn.click(
        preview_voice,
        [engine, edge_voice, gem_voice, speed, pitch, api_key, model, style_preset, style_note],
        [preview_audio],
    )

    generation = btn.click(
        reset_result,
        None,
        [audio, dl_mp3, dl_wav, status, progress_html],
        queue=False,
    ).then(
        run,
        [
            srt_file, srt_text, engine, edge_voice, gem_voice,
            speed, pitch, api_key, model, style_preset, style_note,
            timing_mode, auto_trim, bitrate,
        ],
        [audio, dl_mp3, dl_wav, status, metrics_html, timeline_html, cue_table, progress_html],
        show_progress="hidden",
    )

    srt_file.upload(
        on_file_upload,
        [srt_file, bitrate],
        [srt_text, audio, dl_mp3, dl_wav, status, progress_html, metrics_html, timeline_html, cue_table],
        queue=False,
        cancels=[generation],
    )
    srt_file.clear(
        on_file_clear,
        [bitrate],
        [audio, dl_mp3, dl_wav, status, progress_html, metrics_html, timeline_html, cue_table],
        queue=False,
        cancels=[generation],
    )
    srt_text.input(
        on_text_paste,
        [srt_text, bitrate],
        [srt_file, audio, dl_mp3, dl_wav, status, progress_html, metrics_html, timeline_html, cue_table],
        queue=False,
        cancels=[generation],
    )
    sample1_btn.click(
        lambda b: load_sample(SAMPLE_SRT_YANGON, b),
        [bitrate],
        [srt_file, srt_text, audio, dl_mp3, dl_wav, status, progress_html, metrics_html, timeline_html, cue_table],
        queue=False,
        cancels=[generation],
    )
    sample2_btn.click(
        lambda b: load_sample(SAMPLE_SRT_GUIDE, b),
        [bitrate],
        [srt_file, srt_text, audio, dl_mp3, dl_wav, status, progress_html, metrics_html, timeline_html, cue_table],
        queue=False,
        cancels=[generation],
    )


# ==========================================
# 13. LAUNCH APPLICATION
# ==========================================

_res = demo.queue().launch(**launch_kwargs)

gradio_url = None
if isinstance(_res, tuple) and len(_res) > 2:
    gradio_url = _res[2]
if not gradio_url:
    gradio_url = getattr(demo, "share_url", None)

print("\n" + "=" * 60, flush=True)
print("✅ Gradio LINK     :", gradio_url or "❌ မထွက်ပါ", flush=True)
print("=" * 60 + "\n", flush=True)

# Cloudflare ကို background မှာ စတင်မည် — ပြီးတာနဲ့ link ကို အလိုအလျောက် print လုပ်ပေးမည်
start_cloudflared(PORT)

demo.block_thread()


import os, math, wave, random, asyncio, textwrap, requests
import numpy as np
import streamlit as st
import edge_tts
from PIL import Image, ImageDraw, ImageFont
from moviepy import ImageClip, VideoFileClip, AudioFileClip, CompositeVideoClip, CompositeAudioClip, concatenate_videoclips

st.set_page_config(page_title="나만의 AI 드라마 & 쇼츠", page_icon="🎬", layout="centered")
st.title("🎬 나만의 AI 드라마 & 쇼츠")

PIXABAY_KEY = "59282241-1499603e4ea7fd5f2347313a7"
FONT_PATH = "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf"
W, H = 1080, 1920
def make_bgm(text, dur, out_wav):
    sad = sum(text.count(w) for w in ["눈물", "미안", "편지", "통장", "빚", "이혼"])
    tense = sum(text.count(w) for w in ["야근", "팀장", "사장", "천마", "장로", "혈투"])
    chords = [(220, 261.6, 329.6), (174.6, 220, 261.6)] if sad >= tense and sad > 0 else ([(146.8, 174.6, 220), (130.8, 155.6, 196)] if tense > sad else [(261.6, 329.6, 392), (196, 246.9, 293.7)])
    sr = 22050
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    audio = np.zeros_like(t)
    spc = int(sr * 2.0)
    for idx in range(0, len(t), spc):
        freqs = chords[(idx // spc) % len(chords)]
        end = min(idx + spc, len(t))
        st_t = t[idx:end] - t[idx]
        audio[idx:end] = (sum(np.sin(2 * np.pi * f * st_t) for f in freqs) / len(freqs)) * np.exp(-1.1 * st_t)
    pcm = (np.clip(audio * 0.5, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(out_wav, "w") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr); wf.writeframes(pcm.tobytes())

def fetch_photo(query, out_path):
    url = "https:" + chr(47) + chr(47) + "pixabay.com" + chr(47) + "api" + chr(47)

    try:
        r = requests.get(url, params={"key": PIXABAY_KEY, "q": query, "image_type": "photo", "per_page": 5}, timeout=8).json()
        hits = r.get("hits", [])
        if hits:
            open(out_path, "wb").write(requests.get(random.choice(hits)["largeImageURL"], timeout=8).content)
            return out_path
    except Exception:
        pass
    return None
def build_scene(img_p, vid_p, txt, dur):
    if vid_p:
        c = VideoFileClip(vid_p).without_audio()
        r, tr = c.w / c.h, W / H
        c = c.cropped(x1=(c.w - int(c.h * tr)) // 2, y1=0, x2=(c.w + int(c.h * tr)) // 2, y2=c.h) if r > tr else c.cropped(x1=0, y1=(c.h - int(c.w / tr)) // 2, x2=c.w, y2=(c.h + int(c.w / tr)) // 2)
        bg = (concatenate_videoclips([c.resized((W, H))] * math.ceil(dur / c.duration)) if c.duration < dur else c.resized((W, H))).subclipped(0, dur)
    else:
        im = Image.open(img_p).convert("RGB").resize((W, H)) if img_p else Image.new("RGB", (W, H), (30, 40, 60))
        bg = ImageClip(np.array(im)).with_duration(dur).resized(lambda t: 1.0 + 0.08 * (t / max(dur, 0.1))).with_position(("center", "center"))
    sub = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(sub)
    ft = ImageFont.truetype(FONT_PATH, 74) if os.path.exists(FONT_PATH) else ImageFont.load_default()
    y = 1130
    for ln in textwrap.wrap(txt, width=14):
        bb = dr.textbbox((0, 0), ln, font=ft)
        dr.text(((W - (bb[2] - bb[0])) // 2, y), ln, font=ft, fill=(255, 255, 255, 255), stroke_width=6, stroke_fill=(0, 0, 0, 255))
        y += 100
    return CompositeVideoClip([bg, ImageClip(np.array(sub)).with_duration(dur)], size=(W, H)).with_duration(dur)

async def run_app(lines, mode, use_bgm, vids):
    os.makedirs("work", exist_ok=True)
    clips, sv = [], sorted(vids, key=lambda x: x.name) if vids else []
    for i, raw in enumerate(lines, 1):
        if mode == "남성 중심 AI 드라마":
            v = "ko-KR-SunHiNeural" if raw.startswith(("[여자]", "[아내]")) else "ko-KR-InJoonNeural"
            p = "-15Hz" if raw.startswith("[천마]") else ("-22Hz" if raw.startswith(("[장로]", "[사부]")) else "+5Hz")
            rt = "+0%" if raw.startswith("[천마]") else ("-5%" if raw.startswith(("[장로]", "[사부]")) else "+8%")
            txt = raw.split("]", 1)[1].strip() if raw.startswith("[") and "]" in raw else raw
        else:
            v, p, rt, txt = "ko-KR-InJoonNeural", "+0Hz", "+10%", raw
        af = f"work/a_{i}.mp3"
        await edge_tts.Communicate(txt, v, rate=rt, pitch=p).save(af)
        ac = AudioFileClip(af)
        dur = ac.duration + 0.25
        vp = None
        if i <= len(sv):
            vp = f"work/v_{i}.mp4"
            open(vp, "wb").write(sv[i - 1].getbuffer())
        ip = None if vp else fetch_photo("korean martial arts" if mode == "남성 중심 AI 드라마" else "healthy food", f"work/i_{i}.jpg")
        clips.append(build_scene(ip, vp, txt, dur).with_audio(ac))
    out = concatenate_videoclips(clips, method="compose")
    if use_bgm:
        make_bgm(" ".join(lines), out.duration, "work/b.wav")
        out = out.with_audio(CompositeAudioClip([out.audio, AudioFileClip("work/b.wav").with_volume_scaled(0.14)]))
    out.write_videofile("work/res.mp4", fps=24, codec="libx264", audio_codec="aac", preset="ultrafast")
    return "work/res.mp4"

mode = st.radio("제작 모드", ["남성 중심 AI 드라마", "건강/정보 실사 모드"], horizontal=True)
use_bgm = st.checkbox("맞춤형 배경음악 자동 생성", value=True)
vids = st.file_uploader("🎬 연기 동영상(.mp4) 올리기 (1.mp4, 2.mp4... 순서)", type=["mp4", "mov"], accept_multiple_files=True)
box = st.text_area("대본 입력 (한 줄 = 한 장면)", height=200)
if st.button("🚀 영상 완성하기", type="primary", use_container_width=True):
    lns = [l.strip() for l in box.splitlines() if l.strip()]
    if lns:
        with st.spinner("합성 중..."):
            res = asyncio.run(run_app(lns, mode, use_bgm, vids))
        st.video(res)
        st.download_button("📥 영상 저장하기 (.mp4)", open(res, "rb"), file_name="완성된_드라마.mp4", use_container_width=True)

    



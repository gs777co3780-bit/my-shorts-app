import os, math, wave, random, asyncio, textwrap, requests
import numpy as np
import streamlit as st
import edge_tts
from PIL import Image, ImageDraw, ImageFont
from moviepy import ImageClip, AudioFileClip, CompositeVideoClip, CompositeAudioClip, concatenate_videoclips

st.set_page_config(page_title="나만의 자동 쇼츠 생성기", page_icon="🎬", layout="centered")
st.title("🎬 나만의 자동 쇼츠 생성기")
st.caption("대본만 붙여넣으면 성우·자막·배경음악·실사 화면이 자동으로 완성됩니다.")

PIXABAY_KEY = "59282241-1499603e4ea7fd5f2347313a7"
FONT_PATH = "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf"
W, H = 1080, 1920

KEYWORDS = {
    "아기": "korean baby", "신생아": "korean newborn baby", "조리원": "korean baby sleeping",
    "엄마": "korean mother baby", "아빠": "korean father baby", "가족": "korean family",
    "시어머니": "korean family dinner", "며느리": "korean woman smiling", "봉투": "letter envelope",
    "달걀": "boiled egg", "계란": "boiled egg", "양배추": "green cabbage",
    "블루베리": "blueberries", "귀리": "oatmeal", "오트밀": "oatmeal bowl",
    "커피": "black coffee", "바나나": "banana", "고구마": "sweet potato",
    "우유": "glass of milk", "토마토": "fresh tomato", "물": "glass of water",
    "건강": "healthy vegetables", "음식": "korean healthy food", "이혼": "sad korean woman",
    "미안": "sad korean man", "통장": "korean woman letter", "빚": "korean man working",
    "눈물": "crying woman", "고마": "korean couple hug", "야근": "korean office",
    "팀장": "business meeting", "사장": "office presentation"
}

def make_bgm(text, dur, out_wav):
    sad = sum(text.count(w) for w in ["눈물", "미안", "편지", "통장", "고생", "바보", "빚", "이혼"])
    tense = sum(text.count(w) for w in ["야근", "기획안", "팀장", "사장", "조작", "증거", "비웃", "꼴랑"])
    if sad >= tense and sad > 0:
        chords, clen = [(220, 261.6, 329.6), (174.6, 220, 261.6), (130.8, 164.8, 196), (196, 246.9, 293.7)], 2.5
    elif tense > sad:
        chords, clen = [(146.8, 174.6, 220), (138.6, 164.8, 207.7), (130.8, 155.6, 196), (123.5, 146.8, 185)], 1.5
    else:
        chords, clen = [(261.6, 329.6, 392), (196, 246.9, 293.7), (220, 261.6, 329.6), (174.6, 220, 261.6)], 2.0
    sr = 22050
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    audio = np.zeros_like(t)
    spc = int(sr * clen)
    for idx in range(0, len(t), spc):
        freqs = chords[(idx // spc) % len(chords)]
        end = min(idx + spc, len(t))
        st_t = t[idx:end] - t[idx]
        env = np.exp(-1.1 * st_t) * (1.0 - np.exp(-25.0 * st_t))
        audio[idx:end] = (sum(np.sin(2 * np.pi * f * st_t) for f in freqs) / len(freqs)) * env
    pcm = (np.clip(audio * 0.5, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(out_wav, "w") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr); wf.writeframes(pcm.tobytes())

def fetch_photo(query, out_path):
    slash = chr(47)
    url = "https:" + slash + slash + "pixabay.com" + slash + "api" + slash
    for q in [query, query.replace("korean ", ""), "healthy lifestyle"]:
        try:
            r = requests.get(url, params={"key": PIXABAY_KEY, "q": q, "image_type": "photo", "orientation": "vertical", "per_page": 6}, timeout=8).json()
            hits = r.get("hits", [])
            if not hits:
                r = requests.get(url, params={"key": PIXABAY_KEY, "q": q, "image_type": "photo", "per_page": 6}, timeout=8).json()
                hits = r.get("hits", [])
            if hits:
                data = requests.get(random.choice(hits[:4])["largeImageURL"], timeout=8).content
                open(out_path, "wb").write(data)
                return out_path
        except Exception:
            pass
    return None

def build_clip(img_path, text, dur):
    if img_path and os.path.exists(img_path):
        im = Image.open(img_path).convert("RGB")
        r, tr = im.width / im.height, W / H
        im = im.crop(((im.width - int(im.height * tr)) // 2, 0, (im.width + int(im.height * tr)) // 2, im.height)) if r > tr else im.crop((0, (im.height - int(im.width / tr)) // 2, im.width, (im.height + int(im.width / tr)) // 2))
        im = im.resize((W, H), Image.Resampling.LANCZOS)
    else:
        im = Image.new("RGB", (W, H), (35, 45, 65))
    dr = ImageDraw.Draw(im)
    ft = ImageFont.truetype(FONT_PATH, 74) if os.path.exists(FONT_PATH) else ImageFont.load_default()
    y = 1130
    for line in textwrap.wrap(text, width=14):
        bb = dr.textbbox((0, 0), line, font=ft)
        dr.text(((W - (bb[2] - bb[0])) // 2, y), line, font=ft, fill=(255, 255, 255), stroke_width=6, stroke_fill=(0, 0, 0))
        y += 100
    base = ImageClip(np.array(im)).with_duration(dur)
    zoomed = base.resized(lambda t: 1.0 + 0.08 * (t / max(dur, 0.1))).with_position(("center", "center"))
    return CompositeVideoClip([zoomed], size=(W, H)).with_duration(dur)

async def create_video(lines, mode, use_bgm):
    os.makedirs("work", exist_ok=True)
    clips = []
    progress = st.progress(0)
    for i, raw in enumerate(lines, 1):
        if mode == "남녀 대화형 드라마":
            is_m = any(raw.startswith(t) for t in ["[남자]", "[남편]", "[아빠]", "[팀장]", "[사장님]", "[아들]", "[상사]"])
            voice = "ko-KR-InJoonNeural" if is_m else "ko-KR-SunHiNeural"
            pitch = "-12Hz" if raw.startswith("[시어머니]") else "+0Hz"
            rate = "-5%" if raw.startswith("[시어머니]") else "+5%"
            txt = raw.split("]", 1)[1].strip() if raw.startswith("[") and "]" in raw else raw
        else:
            voice, pitch, rate, txt = "ko-KR-InJoonNeural", "+0Hz", "+10%", raw

        af, imf = f"work/a_{i}.mp3", f"work/i_{i}.jpg"
        await edge_tts.Communicate(txt, voice, rate=rate, pitch=pitch).save(af)
        ac = AudioFileClip(af)
        dur = ac.duration + 0.25
        kw = "fresh green nature sunlight" if (mode != "남녀 대화형 드라마" and i == len(lines)) else next((v for k, v in KEYWORDS.items() if k in txt), "korean lifestyle")
        res_img = fetch_photo(kw, imf)
        clips.append(build_clip(res_img, txt, dur).with_audio(ac))
        progress.progress(i / len(lines))

    vid = concatenate_videoclips(clips, method="compose")
    if use_bgm:
        make_bgm(" ".join(lines), vid.duration, "work/bgm.wav")
        bgm = AudioFileClip("work/bgm.wav").with_volume_scaled(0.14)
        vid = vid.with_audio(CompositeAudioClip([vid.audio, bgm]))
    out_mp4 = "work/shorts_output.mp4"
    vid.write_videofile(out_mp4, fps=24, codec="libx264", audio_codec="aac", preset="ultrafast")
    return out_mp4

mode = st.radio("제작 모드 선택", ["건강/정보 실사 모드 (남성 성우)", "남녀 대화형 드라마 ([여자]/[남자] 태그)"], horizontal=True)
use_bgm = st.checkbox("대본 분위기 맞춤형 배경음악 자동 생성 포함", value=True)
script_input = st.text_area("쇼츠 대본 입력 (엔터 한 줄 = 한 장면)", height=220, placeholder="여기에 대본을 붙여넣으세요...")

if st.button("🚀 쇼츠 영상 바로 만들기", type="primary", use_container_width=True):
    lines = [l.strip() for l in script_input.splitlines() if l.strip()]
    if not lines:
        st.warning("대본을 먼저 입력해 주세요!")
    else:
        with st.spinner("AI가 성우 녹음, 고화질 화면, 자막을 합성하고 있습니다 (약 20초 소요)..."):
            result_path = asyncio.run(create_video(lines, mode, use_bgm))
        st.success("🎉 쇼츠 영상이 완성되었습니다!")
        st.video(result_path)
        with open(result_path, "rb") as f:
            st.download_button("📥 핸드폰/PC에 영상 저장하기 (.mp4)", f, file_name="완성된_쇼츠.mp4", mime="video/mp4", use_container_width=True)

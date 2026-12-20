
import os, math, wave, random, asyncio, textwrap, requests
import numpy as np
import streamlit as st
import edge_tts
from PIL import Image, ImageDraw, ImageFont
from moviepy import ImageClip, VideoFileClip, AudioFileClip, CompositeVideoClip, CompositeAudioClip, concatenate_videoclips

st.set_page_config(page_title="나만의 AI 드라마 & 쇼츠 생성기", page_icon="🎬", layout="centered")
st.title("🎬 나만의 AI 드라마 & 쇼츠 생성기")
st.caption("연기 영상(.mp4)을 올리면 남녀 대화 성우·자막·배경음악이 자동으로 입혀집니다.")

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
    "건강": "healthy vegetables", "음식": "korean healthy food"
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
            if hits:
                data = requests.get(random.choice(hits[:4])["largeImageURL"], timeout=8).content
                open(out_path, "wb").write(data)
                return out_path
        except Exception:
            pass
    return None

def make_sub_clip(text, dur):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    ft = ImageFont.truetype(FONT_PATH, 74) if os.path.exists(FONT_PATH) else ImageFont.load_default()
    y = 1130
    for line in textwrap.wrap(text, width=14):
        bb = dr.textbbox((0, 0), line, font=ft)
        dr.text(((W - (bb[2] - bb[0])) // 2, y), line, font=ft, fill=(255, 255, 255, 255), stroke_width=6, stroke_fill=(0, 0, 0, 255))
        y += 100
    return ImageClip(np.array(im)).with_duration(dur)

def fit_video_clip(vpath, dur):
    clip = VideoFileClip(vpath).without_audio()
    r, tr = clip.w / clip.h, W / H
    if r > tr:
        nw = int(clip.h * tr)
        clip = clip.cropped(x1=(clip.w - nw) // 2, y1=0, x2=(clip.w + nw) // 2, y2=clip.h)
    else:
        nh = int(clip.w / tr)
        clip = clip.cropped(x1=0, y1=(clip.h - nh) // 2, x2=clip.w, y2=(clip.h + nh) // 2)
    clip = clip.resized((W, H))
    if clip.duration < dur:
        clip = concatenate_videoclips([clip] * math.ceil(dur / clip.duration))
    return clip.subclipped(0, dur)

def fit_image_clip(img_path, dur):
    if img_path and os.path.exists(img_path):
        im = Image.open(img_path).convert("RGB")
        r, tr = im.width / im.height, W / H
        im = im.crop(((im.width - int(im.height * tr)) // 2, 0, (im.width + int(im.height * tr)) // 2, im.height)) if r > tr else im.crop((0, (im.height - int(im.width / tr)) // 2, im.width, (im.height + int(im.width / tr)) // 2))
        im = im.resize((W, H), Image.Resampling.LANCZOS)
    else:
        im = Image.new("RGB", (W, H), (35, 45, 65))
    base = ImageClip(np.array(im)).with_duration(dur)
    zoomed = base.resized(lambda t: 1.0 + 0.08 * (t / max(dur, 0.1))).with_position(("center", "center"))
    return CompositeVideoClip([zoomed], size=(W, H)).with_duration(dur)

async def create_video(lines, mode, use_bgm, uploaded_videos):
    os.makedirs("work", exist_ok=True)
    clips = []
    progress = st.progress(0)
    # 업로드된 파일들을 이름순(1.mp4, 2.mp4...)으로 정렬
    sorted_vids = sorted(uploaded_videos, key=lambda x: x.name) if uploaded_videos else []

    for i, raw in enumerate(lines, 1):
             if mode == "남녀 대화형 AI 드라마":
         if raw.startswith("[천마]"):
             voice, pitch, rate = "ko-KR-InJoonNeural", "-15Hz", "+0%"
         elif raw.startswith(("[장로]", "[사부]")):
             voice, pitch, rate = "ko-KR-InJoonNeural", "-22Hz", "-5%"
         elif raw.startswith(("[여자]", "[아내]", "[며느리]")):
             voice, pitch, rate = "ko-KR-SunHiNeural", "+0Hz", "+5%"
         else:
             voice, pitch, rate = "ko-KR-InJoonNeural", "+5Hz", "+8%"
         txt = raw.split("]", 1)[1].strip() if raw.startswith("[") and "]" in raw else raw

        else:
            voice, pitch, rate, txt = "ko-KR-InJoonNeural", "+0Hz", "+10%", raw

        af = f"work/a_{i}.mp3"
        await edge_tts.Communicate(txt, voice, rate=rate, pitch=pitch).save(af)
        ac = AudioFileClip(af)
        dur = ac.duration + 0.25

        # 해당 순서에 업로드된 연기 동영상(.mp4)이 있으면 최우선 사용
        if i <= len(sorted_vids):
            vpath = f"work/up_{i}.mp4"
            with open(vpath, "wb") as vf:
                vf.write(sorted_vids[i - 1].getbuffer())
            bg = fit_video_clip(vpath, dur)
        else:
            imf = f"work/i_{i}.jpg"
            kw = "fresh green nature sunlight" if (mode != "남녀 대화형 AI 드라마" and i == len(lines)) else next((v for k, v in KEYWORDS.items() if k in txt), "korean lifestyle")
            bg = fit_image_clip(fetch_photo(kw, imf), dur)

        sub = make_sub_clip(txt, dur)
        clips.append(CompositeVideoClip([bg, sub]).with_audio(ac))
        progress.progress(i / len(lines))

    vid = concatenate_videoclips(clips, method="compose")
    if use_bgm:
        make_bgm(" ".join(lines), vid.duration, "work/bgm.wav")
        bgm = AudioFileClip("work/bgm.wav").with_volume_scaled(0.14)
        vid = vid.with_audio(CompositeAudioClip([vid.audio, bgm]))
    out_mp4 = "work/shorts_output.mp4"
    vid.write_videofile(out_mp4, fps=24, codec="libx264", audio_codec="aac", preset="ultrafast")
    return out_mp4

mode = st.radio("제작 모드 선택", ["남녀 대화형 AI 드라마", "건강/정보 실사 모드"], horizontal=True)
use_bgm = st.checkbox("대본 분위기 맞춤형 배경음악 자동 생성", value=True)

uploaded_vids = st.file_uploader(
    "🎬 AI 연기 동영상(.mp4) 올리기 (파일명을 1.mp4, 2.mp4... 순서로 올리면 대사와 자동 매칭됩니다)",
    type=["mp4", "mov"],
    accept_multiple_files=True
)

script_input = st.text_area("쇼츠 대본 입력 (엔터 한 줄 = 한 장면)", height=200, placeholder="[시어머니] 생신 상차림에 꼴랑 이 낡은 봉투 하나니?\n[며느리] 죄송해요 어머니... 한번 열어보세요.")

if st.button("🚀 드라마/쇼츠 영상 완성하기", type="primary", use_container_width=True):
    lines = [l.strip() for l in script_input.splitlines() if l.strip()]
    if not lines:
        st.warning("대본을 먼저 입력해 주세요!")
    else:
        with st.spinner("연기 영상과 남녀 성우 대사·자막·배경음을 합성 중입니다..."):
            result_path = asyncio.run(create_video(lines, mode, use_bgm, uploaded_vids))
        st.success("🎉 진짜 AI 드라마 쇼츠가 완성되었습니다!")
        st.video(result_path)
        with open(result_path, "rb") as f:
            st.download_button("📥 핸드폰/PC에 영상 저장하기 (.mp4)", f, file_name="완성된_AI드라마.mp4", mime="video/mp4", use_container_width=True)

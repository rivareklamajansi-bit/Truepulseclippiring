import asyncio
import json
import os
import re
import subprocess
import sys
import edge_tts
from faster_whisper import WhisperModel
import google.generativeai as genai

URL = sys.argv[1]
DIL = sys.argv[2] if len(sys.argv) > 2 else "en"  # "en" veya "tr"

genai.configure(api_key=os.environ["GEMINI_API_KEY"])

print("1/5 Video indiriliyor...")
subprocess.run(["yt-dlp", "-f", "bestvideo[ext=mp4][height<=720]+bestaudio[ext=m4a]/best[ext=mp4]", "-o", "raw.mp4", URL], check=True)

print("2/5 Ses metne dökülüyor (Whisper)...")
whisper_model = WhisperModel("tiny", device="cpu", compute_type="int8")
segments, _ = whisper_model.transcribe("raw.mp4", word_timestamps=True)
transcript_lines = []
for seg in segments:
    transcript_lines.append(f"[{seg.start:.1f}s - {seg.end:.1f}s] {seg.text.strip()}")
full_transcript = "\n".join(transcript_lines)

print("3/5 Gemini en iyi anı ve yorumu seçiyor...")
model = genai.GenerativeModel("gemini-2.5-flash")
dil_adi = "English" if DIL == "en" else "Turkish"
ses_adi = "en-US-AndrewNeural" if DIL == "en" else "tr-TR-AhmetNeural"

prompt = f"""
Analyze this video transcript and pick the single MOST viral, engaging moment (between 20 and 40 seconds long).
Then write a short, punchy {dil_adi} voiceover commentary (around 45-70 words) reacting to that moment like a top YouTube Shorts creator.

Respond ONLY in valid JSON with this exact format:
{{
  "start": 10.5,
  "end": 35.0,
  "commentary": "Your spoken script here..."
}}

Transcript:
{full_transcript[:12000]}
"""
res = model.generate_content(prompt)
raw_json = re.search(r"\{.*\}", res.text, re.DOTALL).group(0)
data = json.loads(raw_json)

start = float(data["start"])
end = float(data["end"])
duration = max(10.0, end - start)
script = data["commentary"].strip()
print(f"Seçilen Aralık: {start}s - {end}s | Yorum: {script}")

print("4/5 Yorum seslendiriliyor ve altyazı hazırlanıyor...")
async def make_tts():
    comm = edge_tts.Communicate(script, ses_adi, rate="+8%")
    await comm.save("voice.mp3")
asyncio.run(make_tts())

print("5/5 9:16 Dikey kesilip birleştiriliyor...")
subprocess.run([
    "ffmpeg", "-y", "-ss", str(start), "-t", str(duration), "-i", "raw.mp4",
    "-i", "voice.mp3",
    "-filter_complex",
    "[0:v]crop=ih*9/16:ih,scale=1080:1920[v];[0:a]volume=0.12[bg];[1:a]volume=1.3[fg];[bg][fg]amix=inputs=2:duration=first[a]",
    "-map", "[v]", "-map", "[a]",
    "-c:v", "libx264", "-preset", "fast", "-crf", "23", "-c:a", "aac", "-shortest",
    "opus_short.mp4"
], check=True)

print("BİTTİ! opus_short.mp4 hazır.")

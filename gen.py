import asyncio
import json
import os
import subprocess
import urllib.request

import arabic_reshaper
import edge_tts
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
FONT_PATH = "assets/NotoNaskh.ttf"
FONT_URL = (
    "https://raw.githubusercontent.com/google/fonts/main/ofl/"
    "notonaskharabic/NotoNaskhArabic%5Bwght%5D.ttf"
)

os.makedirs("assets", exist_ok=True)
os.makedirs("out", exist_ok=True)


def ensure_font():
    if not os.path.exists(FONT_PATH) or os.path.getsize(FONT_PATH) < 50000:
        urllib.request.urlretrieve(FONT_URL, FONT_PATH)


def ar(text):
    return get_display(arabic_reshaper.reshape(text))


def fnt(size):
    return ImageFont.truetype(FONT_PATH, size)


def wrap(draw, text, font, maxw):
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if draw.textlength(trial, font=font) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def canvas():
    img = Image.new("RGB", (W, H), (10, 58, 79))
    d = ImageDraw.Draw(img)
    for y in range(H):
        r = int(10 + (16 - 10) * y / H)
        g = int(58 + (120 - 58) * y / H)
        b = int(79 + (120 - 79) * y / H)
        d.line([(0, y), (W, y)], fill=(r, g, b))
    return img


def decorate(img):
    d = ImageDraw.Draw(img, "RGBA")
    shapes = [
        (150, 130, 160, (255, 255, 255, 26)),
        (1770, 170, 230, (255, 214, 102, 45)),
        (1690, 900, 190, (255, 255, 255, 22)),
        (210, 930, 130, (18, 164, 164, 70)),
    ]
    for x, y, r, col in shapes:
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)
    return d


def slide(heading, bullets, title_mode, out_path):
    img = canvas()
    d = decorate(img)
    d.rounded_rectangle(
        [110, 110, W - 110, H - 110], radius=46,
        fill=(255, 255, 255, 242), outline=(184, 223, 226), width=4,
    )
    d.rounded_rectangle([W - 150, 110, W - 110, H - 110], radius=46, fill=(11, 79, 108, 255))

    hfont = fnt(96 if title_mode else 76)
    y = 200
    for line in wrap(d, ar(heading), hfont, W - 460):
        d.text((W - 250, y), line, font=hfont, fill=(11, 79, 108), anchor="ra")
        y += 118 if title_mode else 92
    y += 24
    d.line([(W - 250, y), (320, y)], fill=(18, 164, 164), width=5)
    y += 54

    bfont = fnt(54)
    for item in bullets:
        for line in wrap(d, ar("\u2022 " + item), bfont, W - 470):
            d.text((W - 240, y), line, font=bfont, fill=(20, 40, 52), anchor="ra")
            y += 74
        y += 16
    img.save(out_path)


def audio_len(path):
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]
    ).decode().strip()
    return max(2.0, float(out))


async def say(text, path, voice):
    await edge_tts.Communicate(text, voice).save(path)


def main():
    ensure_font()
    cfg = json.load(open("scenes.json", encoding="utf-8"))
    voice = cfg.get("voice", "ar-EG-ShakirNeural")
    segments = []
    for i, scene in enumerate(cfg["scenes"]):
        mp3 = "out/a%d.mp3" % i
        png = "out/s%d.png" % i
        seg = "out/v%d.mp4" % i
        try:
            asyncio.run(say(scene["narration"], mp3, voice))
        except Exception as exc:  # noqa: BLE001
            print("tts failed for scene", i, exc)
            raise
        slide(scene["heading"], scene.get("bullets", []), scene.get("title", False), png)
        seconds = audio_len(mp3) + 0.7
        subprocess.check_call([
            "ffmpeg", "-y", "-loglevel", "error",
            "-loop", "1", "-framerate", "30", "-i", png,
            "-i", mp3,
            "-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p",
            "-preset", "veryfast", "-c:a", "aac", "-b:a", "160k",
            "-t", str(seconds), "-shortest", seg,
        ])
        segments.append(seg)
        print("scene %d done (%.1fs)" % (i, seconds))

    with open("out/list.txt", "w", encoding="utf-8") as fh:
        for seg in segments:
            fh.write("file '%s'\n" % os.path.abspath(seg))
    subprocess.check_call([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
        "-i", "out/list.txt", "-c", "copy", "out/video.mp4",
    ])
    print("video ready: out/video.mp4")


main()

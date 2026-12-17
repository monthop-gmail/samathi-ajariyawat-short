#!/usr/bin/env python3
"""อาจาริยวาท -> คลิปสั้นแนวตั้ง 1080x1920 แบบตัวหนังสือล้วน

ใช้:  python3 make_short.py entry.json out.mp4 [--audio voice.mp3] [--music [วินาทีนำเข้า]] [--frame T out.png]

- --music     : ใส่ดนตรีสังเคราะห์ (tools/music.py) นำเข้าก่อนเสียงบรรยาย (ค่าเริ่มต้น 3.5 วินาที) แล้วเป็นพื้นเบา ๆ ถึงจบ

- ไม่มี --audio : เวลาแต่ละบรรทัดประมาณจากจำนวนตัวอักษร (คลิปเงียบ)
- มี --audio    : ถ้ามีไฟล์ voice.timing.json คู่กัน (จาก tools/tts.py) แต่ละบรรทัดขึ้นตรงกับเวลาที่เริ่มอ่านบรรทัดนั้น
                  ชื่อผู้กล่าวและที่มาขึ้นตอนเริ่มอ่าน ถ้าไม่มี timing ยืด/หดช่วงข้อความให้พอดีกับความยาวเสียง
"""
import json, subprocess, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
HERE = os.path.dirname(os.path.abspath(__file__))
F = lambda name, size: ImageFont.truetype(os.path.join(HERE, "fonts", name), size,
                                          layout_engine=ImageFont.Layout.RAQM)
SERIF_B, SERIF, SANS, SANS_B = ("NotoSerifThai-600.ttf", "NotoSerifThai-400.ttf",
                                "Sarabun-400.ttf", "Sarabun-600.ttf")
CREAM, GOLD, SOFT = (247, 240, 220), (230, 195, 106), (190, 205, 190)

SEC_PER_CHAR = 0.125      # ความเร็วอ่านโดยประมาณ
T_TITLE, T_AUTHOR, T_CLOSE, FADE = 3.2, 5.0, 3.6, 0.6


def background():
    img = Image.new("RGB", (W, H))
    px = img.load()
    top, bot = (12, 38, 30), (22, 62, 46)
    for y in range(H):
        t = y / (H - 1)
        c = tuple(round(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        for x in range(W):
            px[x, y] = c
    glow = Image.new("L", (W // 4, H // 4), 0)
    ImageDraw.Draw(glow).ellipse((20, 110, 250, 370), fill=70)
    glow = glow.filter(ImageFilter.GaussianBlur(60)).resize((W, H))
    img.paste(Image.new("RGB", (W, H), (240, 210, 130)), (0, 0), glow)
    return img


def text_layer(text, font, fill):
    """คืน (ภาพ RGBA ขนาดพอดีข้อความ, กว้าง, สูง)"""
    l, t, r, b = font.getbbox(text)
    pad = 24
    im = Image.new("RGBA", (r - l + pad * 2, b - t + pad * 2), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((pad - l, pad - t), text, font=font, fill=fill + (255,))
    return im


class Item:
    def __init__(self, im, cy, t_in, t_out):
        self.im, self.cy, self.t_in, self.t_out = im, cy, t_in, t_out

    def alpha_dy(self, t):
        if t < self.t_in or t > self.t_out:
            return 0.0, 0
        a_in = min(1.0, (t - self.t_in) / FADE)
        a_out = min(1.0, (self.t_out - t) / FADE)
        ease = 1 - (1 - a_in) ** 3
        return min(ease, a_out), round((1 - ease) * 26)


AUDIO_AT = T_TITLE + 0.5  # เสียงเริ่มพร้อมบรรทัดแรกของข้อความ
INTRO_AT = 0.3            # แบบสามช่วง: เสียงนำเข้าเริ่มพร้อมหัวเรื่อง


MUSIC_LEAD = 0.0          # --music: ดนตรีนำเข้ากี่วินาทีก่อนเสียงบรรยาย


def audio_at(timing):
    return (INTRO_AT if timing and "intro" in timing else AUDIO_AT) + MUSIC_LEAD


def build(entry, audio_len=None, timing=None):
    lines = entry["lines"]
    durs = [max(1.5, len(s) * SEC_PER_CHAR) if s else 0.8 for s in lines]  # "" = ขึ้นย่อหน้าใหม่ (จอใหม่)
    A = audio_at(timing)
    if timing:  # เวลาจริงจากเสียง: บรรทัดถัดไปขึ้นตอนเริ่มอ่าน
        starts = [A + a for a, _ in timing["lines"]] + [A + timing["author"][0]]
        durs = [starts[i + 1] - starts[i] for i in range(len(lines))]
        durs[-1] = max(0.0, durs[-1] - 1.1)  # ให้ข้อความจบก่อนเริ่มอ่านชื่อผู้กล่าว
    elif audio_len:  # เสียงครอบคลุม: ข้อความ + ชื่อผู้กล่าว/ที่มา
        k = max(0.6, (audio_len - T_AUTHOR + 1.0) / sum(durs))
        durs = [d * k for d in durs]
    items = []

    # 1) หัวเรื่อง (แบบสามช่วง: ค้างไว้จนอ่านวันที่จบ)
    t_title = T_TITLE
    if timing and "intro" in timing:
        t_title = max(T_TITLE, A + timing["intro"][1] + 0.4)
    items.append(Item(text_layer("อาจาริยวาท", F(SERIF_B, 132), GOLD), 840, 0.3, t_title))
    items.append(Item(text_layer(entry["date_text"], F(SANS, 46), SOFT), 990, 0.8, t_title))

    # 2) ข้อความ ทีละบรรทัด สะสมบนจอ
    t0 = t_title + 0.2
    if timing:
        t0 = A + timing["lines"][0][0] - 0.3
    t_quote_end = t0 + sum(durs) + 1.0
    items.append(Item(text_layer("อาจาริยวาท", F(SERIF_B, 50), GOLD), 300, t0, t_quote_end))
    # เวลาเริ่มของแต่ละบรรทัด
    line_t, t = [], t0 + 0.3
    for d in durs:
        line_t.append(t)
        t += d
    # แบ่งเป็นจอตามย่อหน้า ("" ใน lines) แต่ละจอจัดกึ่งกลางและย่อตัวอักษรของตัวเอง จอก่อนหายเมื่อจอถัดไปเริ่ม
    pages, cur = [], []
    for i, ln in enumerate(lines):
        if ln == "":
            if cur:
                pages.append(cur)
            cur = []
        else:
            cur.append(i)
    if cur:
        pages.append(cur)
    for k, idx in enumerate(pages):
        page_end = line_t[pages[k + 1][0]] - 0.15 if k + 1 < len(pages) else t_quote_end
        texts = [lines[i] for i in idx]
        qf = F(SERIF_B, 82)
        # ย่อตัวอักษรจนบรรทัดยาวสุดพอดีจอ และทั้งก้อนไม่ชนหัวเรื่องด้านบน
        while max(qf.getlength(x) for x in texts) > W - 150 or round(qf.size * 1.75) * (len(texts) - 1) > 1150:
            qf = F(SERIF_B, qf.size - 4)
        gap = round(qf.size * 1.75)
        y = (960 if len(texts) <= 6 else 1000) - gap * (len(texts) - 1) // 2
        for i in idx:
            items.append(Item(text_layer(lines[i], qf, CREAM), y, line_t[i], page_end))
            y += gap

    # 3) ผู้กล่าวและที่มา
    ta, tb = t_quote_end + 0.1, t_quote_end + T_AUTHOR
    t_src = ta + 0.9
    if timing:
        t_src = max(ta + 0.9, A + timing["source"][0] - 0.2)
        tb = max(tb, A + timing["source"][1] + 1.2)
        if "closing" in timing:
            tb = A + timing["closing"][0] - 0.3
    items.append(Item(text_layer(entry["author"], F(SERIF_B, 76), CREAM), 850, ta, tb))
    items.append(Item(text_layer(entry["author_sub"], F(SANS, 44), SOFT), 960, ta + 0.4, tb))
    rule = Image.new("RGBA", (220, 4), GOLD + (255,))
    items.append(Item(rule, 1050, ta + 0.7, tb))
    # ที่มายาว (ชื่อหนังสือมีชื่อเรื่อง) ตัดเป็นหลายบรรทัดที่ช่องว่าง
    sf = F(SANS_B, 50)
    src_lines, line = [], ""
    words = []
    for w in entry["source"].split():  # "หน้า ๔๒" / "เล่ม ๓" ไม่แยกบรรทัด
        if words and words[-1] in ("หน้า", "เล่ม"):
            words[-1] += " " + w
        else:
            words.append(w)
    for w in words:
        cand = (line + " " + w).strip()
        if line and sf.getlength(cand) > W - 150:
            src_lines.append(line)
            line = w
        else:
            line = cand
    src_lines.append(line)
    for j, sl in enumerate(src_lines):
        items.append(Item(text_layer(sl, sf, GOLD), 1130 + j * 72, t_src + 0.15 * j, tb))

    # 4) ชวนเข้าวิทิสาสมาธิ
    tc, td = tb + 0.1, tb + T_CLOSE
    if timing and "closing" in timing:
        td = max(td, A + timing["closing"][1] + (5.4 if MUSIC_LEAD else 2.0))  # --music: ระฆังจบ 4.5 วิ
    c = entry.get("closing") or []
    if c:
        items.append(Item(text_layer(c[0], F(SERIF_B, 92), CREAM), 900, tc, td + 9))
        if len(c) > 1:
            items.append(Item(text_layer(c[1], F(SERIF_B, 120), GOLD), 1070, tc + 0.5, td + 9))
    return items, (td if c else tb)


def frame(bg, items, t):
    im = bg.copy()
    for it in items:
        a, dy = it.alpha_dy(t)
        if a <= 0:
            continue
        layer = it.im
        if a < 1:
            layer = layer.copy()
            layer.putalpha(layer.getchannel("A").point(lambda v: int(v * a)))
        im.paste(layer, ((W - layer.width) // 2, it.cy - layer.height // 2 + dy), layer)
    return im


def main():
    args = sys.argv[1:]
    entry = json.load(open(args[0], encoding="utf-8"))
    out = args[1]
    audio = args[args.index("--audio") + 1] if "--audio" in args else None
    audio_len = None
    if audio:
        audio_len = float(subprocess.check_output(
            ["ffprobe", "-v", "0", "-show_entries", "format=duration", "-of", "csv=p=0", audio]))
    global MUSIC_LEAD
    music = "--music" in args
    if music:
        i = args.index("--music")
        nxt = args[i + 1] if i + 1 < len(args) else ""
        MUSIC_LEAD = float(nxt) if nxt.replace(".", "", 1).isdigit() else 3.5
    timing = None
    if audio and os.path.exists(os.path.splitext(audio)[0] + ".timing.json"):
        timing = json.load(open(os.path.splitext(audio)[0] + ".timing.json", encoding="utf-8"))
        if len(timing["lines"]) != len(entry["lines"]):
            sys.exit("timing ไม่ตรงกับจำนวนบรรทัดของ entry (ทำเสียงใหม่ด้วย tools/tts.py)")
    bg = background()
    items, total = build(entry, audio_len, timing)
    if "--frame" in args:
        i = args.index("--frame")
        frame(bg, items, float(args[i + 1])).save(args[i + 2])
        print("total", round(total, 2))
        return
    tmp = out + ".part.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    if audio and music:  # เสียงบรรยาย + ดนตรี: ผสมกัน ดนตรีลดลงเองช่วงที่มีเสียงพูด (ซองเสียงใน music.py)
        import music as M
        at = audio_at(timing)
        vlen = timing["total"] if timing else audio_len
        bed = out + ".music.wav"
        M.make(bed, total, MUSIC_LEAD, at, at + vlen)
        ms = int(at * 1000)
        cmd += ["-i", audio, "-i", bed, "-filter_complex",
                f"[1:a]loudnorm=I=-15:TP=-1.5:LRA=11,aresample=44100,adelay={ms}|{ms},aformat=channel_layouts=stereo[v];[2:a]volume=-9dB[m];[v][m]amix=inputs=2:normalize=0:duration=longest[a]",
                "-map", "0:v", "-map", "[a]", "-c:a", "aac", "-b:a", "160k", "-shortest"]
    elif audio:  # เสียงเริ่มพร้อมบรรทัดแรกของข้อความ
        cmd += ["-itsoffset", str(audio_at(timing)), "-i", audio, "-map", "0:v", "-map", "1:a",
                "-c:a", "aac", "-b:a", "160k"]
    cmd += ["-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", tmp]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    last, last_key = None, None
    for n in range(round(total * FPS)):
        t = n / FPS
        key = tuple(it.alpha_dy(t) for it in items)
        if key != last_key:
            last, last_key = frame(bg, items, t).tobytes(), key
        p.stdin.write(last)
    p.stdin.close()
    rc = p.wait()
    if os.path.exists(out + ".music.wav"):
        os.remove(out + ".music.wav")
    if rc == 0:
        os.replace(tmp, out)
        print("ok", out, round(total, 2), "s")


if __name__ == "__main__":
    main()

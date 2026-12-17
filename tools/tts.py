#!/usr/bin/env python3
"""ทำเสียงบรรยายอาจาริยวาทด้วย ElevenLabs พร้อมเวลาของแต่ละบรรทัด (อ่านรวดเดียว ได้จังหวะเป็นธรรมชาติ)

ใช้:  python3 tools/tts.py entries/2569-12-17.json --voice monthop|salee [--out audio/]
      สามช่วง (เบื้องต้น-ท่ามกลาง-ที่สุด):  --voice monthop --frame-voice salee [--close-text "..."] [--name ชื่อชุด]
        เบื้องต้น = "อาจาริยวาท ประจำ<วันที่>"  ท่ามกลาง = ข้อความ + ผู้กล่าว + ที่มา (--voice)  ที่สุด = คำชวนทำสมาธิ
        เบื้องต้นและที่สุดอ่านด้วย --frame-voice ระหว่างช่วงเว้น --gap วินาที

ออก:  audio/<ชื่อไฟล์ entry>_<voice>.mp3  และ  .timing.json
      timing = {"lines": [[เริ่ม, จบ], ...], "author": [เริ่ม, จบ], "source": [เริ่ม, จบ], "total": วินาที}
      ให้ make_short.py --audio ใช้วางบรรทัดตรงกับเสียง

อ่าน ELEVENLABS_API_KEY และ voice_id จาก .env ของโฟลเดอร์นี้ (ไม่ขึ้น git):
  monthop = ELEVENLABS_VOICE_ID, salee = ELEVENLABS_VOICE_ID_FEMALE
บทที่ส่งไปอ่าน = ข้อความตาม lines ทุกตัวอักษร (ไม่แก้คำ) ส่วนชื่อผู้กล่าวและที่มาแปลงเป็นคำอ่าน
(ตัดวงเล็บ ตัดพินทุ เลขไทยเป็นคำ) เพื่อให้อ่านถูก ข้อความบนจอยังเป็นตามต้นฉบับ
"""
import argparse, base64, json, os, subprocess, sys, tempfile, urllib.error, urllib.request, wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOICES = {"monthop": "ELEVENLABS_VOICE_ID", "salee": "ELEVENLABS_VOICE_ID_FEMALE"}
DIGITS = "๐๑๒๓๔๕๖๗๘๙"
WORD = ["ศูนย์", "หนึ่ง", "สอง", "สาม", "สี่", "ห้า", "หก", "เจ็ด", "แปด", "เก้า"]
PLACE = ["", "สิบ", "ร้อย", "พัน", "หมื่น", "แสน"]


def num_words(n):
    """จำนวนเต็มไม่เกินหลักแสน เป็นคำอ่านไทย (๑๒๓ -> หนึ่งร้อยยี่สิบสาม)"""
    if n == 0:
        return WORD[0]
    s, out = str(n), []
    for i, ch in enumerate(s):
        d, p = int(ch), len(s) - i - 1
        if d == 0:
            continue
        if p == 1 and d == 1:
            out.append("สิบ")
        elif p == 1 and d == 2:
            out.append("ยี่สิบ")
        elif p == 0 and d == 1 and len(s) > 1:
            out.append("เอ็ด")
        else:
            out.append(WORD[d] + PLACE[p])
    return "".join(out)


def spoken(s):
    """ข้อความสำหรับอ่านออกเสียง: ตัดวงเล็บและพินทุ, เลขเป็นคำ, 'เล่ม' ให้ชื่อหนังสือที่ตามด้วยเลขเล่ม"""
    s = s.replace("(", "").replace(")", "").replace("\u0e3a", "")
    for q in "“”\"":
        s = s.replace(q, " ")
    s = "".join(str(DIGITS.index(c)) if c in DIGITS else c for c in s)
    out, buf = [], ""
    for c in s + " ":
        if c.isdigit():
            buf += c
            continue
        if buf:
            out.append(num_words(int(buf)))
            buf = ""
        out.append(c)
    words = "".join(out).strip().split()
    # "ธรรมะรุ่งอรุณ ห้า หน้า ..." -> "ธรรมะรุ่งอรุณ เล่มห้า หน้า ..."
    for i in range(1, len(words)):
        if words[i - 1] not in ("หน้า", "เล่ม") and i + 1 < len(words) and words[i + 1] == "หน้า" \
                and all(ch in "".join(WORD + PLACE) + "ยี่เอ็ด" for ch in words[i]):
            words[i] = "เล่ม" + words[i]
    return " ".join(words)


def load_env():
    env = {}
    f = os.path.join(ROOT, ".env")
    if os.path.exists(f):
        for line in open(f, encoding="utf8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    env.update({k: v for k, v in os.environ.items() if k.startswith("ELEVENLABS_")})
    return env


CLOSE_TEXT = "เมื่อได้ฟังอาจาริยวาทแล้ว ขอเชิญทำวิทิสาสมาธิ ห้านาที"
# คำอ่านสำหรับ TTS เฉพาะช่วงนำเข้าและช่วงชวน (ข้อความของทีม) ไม่ใช้กับข้อความอาจาริยวาท
# "อาจาริยวาท" TTS อ่านตัวสะกด ท ท้ายคำหาย (ได้ยิน "อาจาริยวา") จึงเขียนตามเสียงอ่าน
SAY_AS = {"อาจาริยวาท": "อาจาริยวาด"}  # แบบ c ที่ผู้ประสานงานเลือก (ใช้คู่กับเว้นจังหวะหลังคำ)


def say_as(text, table):
    for k, v in table.items():
        text = text.replace(k, v)
    return text


def say(text, vid, key, a):
    """ส่งข้อความไปอ่าน คืน (mp3 bytes, starts, ends) เวลาต่อตัวอักษรตรงกับ text"""
    body = {"text": text, "model_id": a.model, "language_code": "th",
            "voice_settings": {"stability": a.stability, "similarity_boost": 0.8, "speed": a.speed}}
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{vid}/with-timestamps?output_format=mp3_44100_128",
        data=json.dumps(body).encode(), method="POST",
        headers={"xi-api-key": key, "Content-Type": "application/json"})
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=180).read())
    except urllib.error.HTTPError as err:
        sys.exit(f"ElevenLabs ตอบ {err.code}: {err.read()[:300].decode('utf8', 'replace')}")
    for k in ("normalized_alignment", "alignment"):
        al = r.get(k)
        if al and "".join(al["characters"]) == text:
            return base64.b64decode(r["audio_base64"]), al["character_start_times_seconds"], al["character_end_times_seconds"]
    sys.exit("เวลาที่ได้กลับมาไม่ตรงกับบท (จำนวนตัวอักษรต่างกัน)")


def digits_said(s):
    """เลขในข้อความอาจาริยวาทเป็นคำอ่าน (๓๐ -> สามสิบ) เฉพาะบทที่ส่งไปอ่าน ข้อความบนจอยังเป็นเลขตามต้นฉบับ"""
    out, buf = "", ""
    for c in s + "\0":
        d = DIGITS.index(c) if c in DIGITS else (int(c) if c.isascii() and c.isdigit() else None)
        if d is not None:
            buf += str(d)
            continue
        if buf:
            out += num_words(int(buf))
            buf = ""
        out += c
    return out[:-1]


def body_text(e):
    """บทช่วงธรรม: ข้อความตามต้นฉบับ + ผู้กล่าว + ที่มา คืน (text, spans)
    บรรทัด "" = ขึ้นย่อหน้าใหม่: เว้นจังหวะยาว span เป็น None (ใช้เวลาเริ่มของบรรทัดถัดไป)"""
    spans, text = {"lines": []}, ""
    for i, s in enumerate(e["lines"]):
        if s == "":
            text += " ... "
            spans["lines"].append(None)
            continue
        if i and not text.endswith(" "):
            text += " "
        s = digits_said(s)
        spans["lines"].append((len(text), len(text) + len(s)))
        text += s
    author = spoken(e["author"] + " " + e.get("author_sub", ""))
    text += " ... "
    spans["author"] = (len(text), len(text) + len(author))
    text += author
    src = spoken(e["source"])
    text += " ... "
    spans["source"] = (len(text), len(text) + len(src))
    text += src
    return text, spans


def to_pcm(mp3):
    """mp3 -> PCM 16-bit mono 44.1 kHz"""
    return subprocess.run(["ffmpeg", "-v", "0", "-i", "-", "-f", "s16le", "-ac", "1", "-ar", "44100", "-"],
                          input=mp3, capture_output=True, check=True).stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("entry")
    ap.add_argument("--voice", choices=VOICES, required=True, help="เสียงที่อ่านช่วงธรรม")
    ap.add_argument("--frame-voice", choices=VOICES, help="เปิดโหมดสามช่วง: เสียงที่อ่านช่วงนำเข้าและช่วงชวนทำสมาธิ")
    ap.add_argument("--close-text", default=CLOSE_TEXT)
    ap.add_argument("--say-as", action="append", metavar="คำ=คำอ่าน",
                    help="แทนคำอ่านในช่วงนำเข้า/ช่วงชวน เช่น อาจาริยวาท=อาจาริยวาด (ค่าเริ่มต้นดู SAY_AS)")
    ap.add_argument("--no-intro-pause", dest="intro_pause", action="store_false",
                    help="ไม่เว้นจังหวะหลังคำว่า อาจาริยวาท (ค่าเริ่มต้นเว้น ตามแบบ c)")
    ap.add_argument("--gap", type=float, default=0.8, help="ช่วงเงียบระหว่างช่วง (วินาที)")
    ap.add_argument("--name", help="ชื่อไฟล์ผลลัพธ์ (ค่าเริ่มต้น <วัน>_<เสียง>)")
    ap.add_argument("--out", default=os.path.join(ROOT, "audio"))
    ap.add_argument("--model", default="eleven_v4")
    ap.add_argument("--speed", type=float, default=0.9, help="ช้ากว่าปกติเล็กน้อย เหมาะกับข้อความธรรมะ")
    ap.add_argument("--stability", type=float, default=0.6)
    ap.add_argument("--dry", action="store_true", help="แสดงบทที่จะส่งไปอ่าน ไม่เรียก API")
    a = ap.parse_args()

    e = json.load(open(a.entry, encoding="utf-8"))
    text, spans = body_text(e)
    table = dict(SAY_AS)
    for kv in a.say_as or []:
        k, v = kv.split("=", 1)
        table[k] = v
    intro = say_as("อาจาริยวาท" + (" ... " if a.intro_pause else " ") + "ประจำ" + spoken(e["date_text"]), table) \
        if a.frame_voice else None
    close = say_as(a.close_text, table) if a.frame_voice else None
    if a.dry:
        for t in (intro, text, close):
            if t:
                print(t)
        return

    env = load_env()
    key = env.get("ELEVENLABS_API_KEY")
    vid = lambda v: env.get(VOICES[v]) or sys.exit(f"ต้องมี {VOICES[v]} ใน .env")
    if not key:
        sys.exit("ต้องมี ELEVENLABS_API_KEY ใน .env")

    timing = {"voice": a.voice, "model": a.model}
    if not a.frame_voice:  # แบบเดิม: ช่วงธรรมอย่างเดียว ใช้ mp3 ตามที่ได้มา
        mp3, st, en = say(text, vid(a.voice), key, a)
        off = 0.0
    else:  # สามช่วง: ทำเสียงทีละช่วง ต่อกันเป็น PCM คั่นด้วยช่วงเงียบ
        timing["frame_voice"] = a.frame_voice
        pcm, t = b"", 0.0
        silence = b"\0\0" * int(44100 * a.gap)
        parts = {}
        for name, txt, v in (("intro", intro, a.frame_voice), ("body", text, a.voice), ("closing", close, a.frame_voice)):
            m, s_, e_ = say(txt, vid(v), key, a)
            chunk = to_pcm(m)
            parts[name] = (t, s_, e_)
            if name != "body":
                timing[name] = [round(t + s_[0], 3), round(t + e_[-1], 3)]
            pcm += chunk + silence
            t += len(chunk) / 88200 + a.gap
        pcm = pcm[:-len(silence)]
        off, st, en = parts["body"]
        mp3 = subprocess.run(["ffmpeg", "-v", "0", "-f", "s16le", "-ac", "1", "-ar", "44100", "-i", "-",
                              "-c:a", "libmp3lame", "-b:a", "128k", "-f", "mp3", "-"],
                             input=pcm, capture_output=True, check=True).stdout
        timing["texts"] = {"intro": intro, "closing": close}
    span = lambda ab: [round(off + st[ab[0]], 3), round(off + en[ab[1] - 1], 3)]
    ls = [span(x) if x else None for x in spans["lines"]]
    for i in range(len(ls) - 1, -1, -1):  # ย่อหน้า: ใช้เวลาเริ่มของบรรทัดถัดไป
        if ls[i] is None:
            nxt = ls[i + 1][0] if i + 1 < len(ls) else 0.0
            ls[i] = [nxt, nxt]
    timing.update({"text": text, "lines": ls, "author": span(spans["author"]),
                   "source": span(spans["source"])})
    timing["total"] = timing["closing"][1] if a.frame_voice else round(en[-1], 3)

    os.makedirs(a.out, exist_ok=True)
    name = a.name or (os.path.splitext(os.path.basename(a.entry))[0] + "_" + a.voice)
    base = os.path.join(a.out, name)
    open(base + ".mp3", "wb").write(mp3)
    json.dump(timing, open(base + ".timing.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("ok", base + ".mp3", timing["total"], "s")
    for k in ("intro", "author", "source", "closing"):
        if k in timing:
            print(f"  {k:8s} {timing[k][0]:6.2f}–{timing[k][1]:6.2f}")
    for s, (t0, t1) in zip(e["lines"], timing["lines"]):
        print(f"  {t0:6.2f}–{t1:6.2f}  {s}")


if __name__ == "__main__":
    main()

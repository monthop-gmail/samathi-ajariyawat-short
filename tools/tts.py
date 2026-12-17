#!/usr/bin/env python3
"""ทำเสียงบรรยายอาจาริยวาทด้วย ElevenLabs พร้อมเวลาของแต่ละบรรทัด (อ่านรวดเดียว ได้จังหวะเป็นธรรมชาติ)

ใช้:  python3 tools/tts.py entries/2569-12-17.json --voice monthop|salee [--out audio/]

ออก:  audio/<ชื่อไฟล์ entry>_<voice>.mp3  และ  .timing.json
      timing = {"lines": [[เริ่ม, จบ], ...], "author": [เริ่ม, จบ], "source": [เริ่ม, จบ], "total": วินาที}
      ให้ make_short.py --audio ใช้วางบรรทัดตรงกับเสียง

อ่าน ELEVENLABS_API_KEY และ voice_id จาก .env ของโฟลเดอร์นี้ (ไม่ขึ้น git):
  monthop = ELEVENLABS_VOICE_ID, salee = ELEVENLABS_VOICE_ID_FEMALE
บทที่ส่งไปอ่าน = ข้อความตาม lines ทุกตัวอักษร (ไม่แก้คำ) ส่วนชื่อผู้กล่าวและที่มาแปลงเป็นคำอ่าน
(ตัดวงเล็บ ตัดพินทุ เลขไทยเป็นคำ) เพื่อให้อ่านถูก ข้อความบนจอยังเป็นตามต้นฉบับ
"""
import argparse, base64, json, os, sys, urllib.error, urllib.request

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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("entry")
    ap.add_argument("--voice", choices=VOICES, required=True)
    ap.add_argument("--out", default=os.path.join(ROOT, "audio"))
    ap.add_argument("--model", default="eleven_v4")
    ap.add_argument("--speed", type=float, default=0.9, help="ช้ากว่าปกติเล็กน้อย เหมาะกับข้อความธรรมะ")
    ap.add_argument("--stability", type=float, default=0.6)
    ap.add_argument("--dry", action="store_true", help="แสดงบทที่จะส่งไปอ่าน ไม่เรียก API")
    a = ap.parse_args()

    e = json.load(open(a.entry, encoding="utf-8"))
    # ประกอบบท จดตำแหน่งตัวอักษรของแต่ละส่วน (ช่องว่างระหว่างบรรทัด = เว้นจังหวะสั้น, ". " = เว้นยาวก่อนชื่อผู้กล่าว)
    parts, spans, text = [], {"lines": []}, ""
    for i, s in enumerate(e["lines"]):
        if i:
            text += " "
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
    if a.dry:
        print(text)
        return

    env = load_env()
    key, vid = env.get("ELEVENLABS_API_KEY"), env.get(VOICES[a.voice])
    if not key or not vid:
        sys.exit(f"ต้องมี ELEVENLABS_API_KEY และ {VOICES[a.voice]} ใน .env")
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

    al = r.get("normalized_alignment") or r["alignment"]
    chars, st, en = al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]
    if "".join(chars) != text:  # ตำแหน่งตัวอักษรต้องตรงกับบทที่ส่งไป
        al = r["alignment"]
        chars, st, en = al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]
    if "".join(chars) != text:
        sys.exit("เวลาที่ได้กลับมาไม่ตรงกับบท (จำนวนตัวอักษรต่างกัน)")
    span = lambda ab: [round(st[ab[0]], 3), round(en[ab[1] - 1], 3)]
    timing = {"voice": a.voice, "model": a.model, "text": text,
              "lines": [span(x) for x in spans["lines"]], "author": span(spans["author"]),
              "source": span(spans["source"]), "total": round(en[-1], 3)}

    os.makedirs(a.out, exist_ok=True)
    base = os.path.join(a.out, os.path.splitext(os.path.basename(a.entry))[0] + "_" + a.voice)
    open(base + ".mp3", "wb").write(base64.b64decode(r["audio_base64"]))
    json.dump(timing, open(base + ".timing.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("ok", base + ".mp3", timing["total"], "s")
    for s, (t0, t1) in zip(e["lines"], timing["lines"]):
        print(f"  {t0:6.2f}–{t1:6.2f}  {s}")


if __name__ == "__main__":
    main()

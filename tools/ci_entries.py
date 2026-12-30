#!/usr/bin/env python3
"""ใช้ใน .github/workflows/tts.yml: ดึงรายการของวันที่ขอจาก ajariyawat/entries.json ของ samathi101-clock
(ข้อความที่เผยแพร่แล้ว) มาเขียนเป็น ci-entries/<พ.ศ.-เดือน-วัน>.json ให้ tools/tts.py อ่าน

  DATES="2026-12-26 2026-12-27" REF=main python3 tools/ci_entries.py
"""
import json, os, re, sys, urllib.request

dates = os.environ.get("DATES", "").split()
ref = os.environ.get("REF", "main").strip() or "main"
if not dates or not all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) for d in dates):
    sys.exit("DATES ต้องเป็นวันที่ ค.ศ. แบบ 2026-12-26 คั่นด้วยช่องว่าง")
if not re.fullmatch(r"[A-Za-z0-9._/-]{1,100}", ref) or ".." in ref:
    sys.exit("REF ไม่ถูกรูปแบบ")
url = f"https://raw.githubusercontent.com/monthop-gmail/samathi101-clock/{ref}/ajariyawat/entries.json"
entries = {e["date"]: e for e in json.load(urllib.request.urlopen(url, timeout=30))}
os.makedirs("ci-entries", exist_ok=True)
for d in dates:
    if d not in entries:
        sys.exit(f"ไม่มีรายการของ {d} ใน samathi101-clock ({ref})")
    y, m, dd = d.split("-")
    out = f"ci-entries/{int(y) + 543}-{m}-{dd}.json"
    json.dump(entries[d], open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("เขียน", out, "บรรทัด", len(entries[d]["lines"]))

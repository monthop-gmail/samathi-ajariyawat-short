# samathi-ajariyawat-short

ระบบทำคลิปสั้นแนวตั้ง (9:16) แบบตัวหนังสือล้วนจาก "อาจาริยวาท" รายวัน
คือข้อความคัดจากหนังสือของพระอาจารย์หลวงพ่อวิริยังค์ สิรินฺธโร พร้อมอ้างอิงหนังสือ เล่ม และหน้า
ใช้ก่อนเข้าวิทิสาสมาธิ 5 นาที ในหน้า `/ajariyawat` ของแอป samathi101-clock

repo นี้เก็บเฉพาะระบบ (กฎการทำงาน เครื่องมือ) ข้อความ ภาพต้นฉบับ และเสียง เก็บใน repo ส่วนตัวแยกต่างหาก ดู `CLAUDE.md`

```
python3 tools/make_short.py entries/2569-12-17.json out/2569-12-17.mp4                       # คลิปเงียบ
python3 tools/make_short.py entries/2569-12-17.json out/2569-12-17.mp4 --audio audio/x.mp3   # ใส่เสียงบรรยาย
python3 tools/make_short.py entries/2569-12-17.json x --frame 14 out/check.png               # ดูภาพนิ่งที่วินาทีที่ 14
tools/content-git.sh status                                                                 # git ของ repo เนื้อหา
```

ต้องมี Python 3, Pillow ที่รองรับ raqm (จัดสระและวรรณยุกต์ไทย) และ ffmpeg

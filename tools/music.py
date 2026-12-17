#!/usr/bin/env python3
"""ดนตรีประกอบที่สังเคราะห์เอง (ไม่ใช้เพลงของใคร ไม่ติดลิขสิทธิ์): เสียงพื้นนุ่ม ๆ + ขันธิเบต (singing bowl)

  python3 tools/music.py out.wav --total 40 --lead 3.5 --voice 3.8 32.0

- ช่วงนำเข้า (--lead วินาที) ดนตรีเต็มเสียงพร้อมขันดังหนึ่งครั้ง
- ช่วงที่มีเสียงบรรยาย (--voice เริ่ม จบ) ลดดนตรีลงเป็นพื้นเบา ๆ ราว −18 dB
- หลังเสียงบรรยายจบ ดนตรีขึ้นมาเล็กน้อย ขันดังปิด แล้วค่อย ๆ จางหายจนจบคลิป
"""
import argparse, wave
import numpy as np

SR = 44100


def bowl(f0, dur, decay):
    """ขันธิเบต: ฮาร์มอนิกไม่ลงตัว ลดลงแบบเอกซ์โพเนนเชียล มีสั่นเล็กน้อย"""
    t = np.arange(int(dur * SR)) / SR
    out = np.zeros_like(t)
    for ratio, amp, d in ((1.0, 1.0, decay), (2.71, 0.45, decay * 0.6), (5.15, 0.2, decay * 0.35), (8.4, 0.08, decay * 0.2)):
        beat = 1 + 0.25 * np.sin(2 * np.pi * 1.3 * ratio * t)
        out += amp * beat * np.sin(2 * np.pi * f0 * ratio * t) * np.exp(-t / d)
    attack = np.minimum(1, t / 0.01)
    return out * attack


def pad(total):
    """เสียงพื้น D (D2 A2 D3 F#3 A3) แต่ละโน้ตลอยขึ้นลงช้า ๆ ไม่พร้อมกัน"""
    t = np.arange(int(total * SR)) / SR
    out = np.zeros_like(t)
    for i, (f, a) in enumerate(((73.42, 0.5), (110.0, 0.35), (146.83, 0.3), (185.0, 0.18), (220.0, 0.15))):
        lfo = 0.6 + 0.4 * np.sin(2 * np.pi * (0.05 + 0.017 * i) * t + i)
        out += a * lfo * (np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * f * 1.003 * t))
    return out


def envelope(n, pts):
    """ซองเสียงเชิงเส้นจากจุด [(วินาที, gain), ...]"""
    xs, ys = zip(*pts)
    return np.interp(np.arange(n) / SR, xs, ys)


def make(path, total, lead, v0, v1):
    n = int(total * SR)
    mix = pad(total) * 0.35
    for at, f0, amp in ((0.15, 196.0, 0.9), (min(v1 + 0.6, total - 6), 196.0, 0.7)):
        b = bowl(f0, min(9.0, total - at), 4.5) * amp
        i = int(at * SR)
        mix[i:i + len(b)] += b[: n - i]
    env = envelope(n, [(0, 0.0), (0.4, 1.0), (max(0.5, lead - 0.4), 1.0), (lead + 0.4, 0.22),
                       (v1, 0.22), (v1 + 0.8, 0.5), (total - 3.0, 0.45), (total, 0.0)])
    mix *= env
    mix /= max(1e-9, np.abs(mix).max()) / 0.5  # หัวเสียงต่ำกว่าเต็มสเกลราว −6 dB
    # สเตอริโอกว้างเล็กน้อย: ช่องขวาหน่วง 12 ms
    d = int(0.012 * SR)
    st = np.stack([mix, np.concatenate([np.zeros(d), mix[:-d]])], axis=1)
    with wave.open(path, "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((st * 32767).astype("<i2").tobytes())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--total", type=float, required=True)
    ap.add_argument("--lead", type=float, default=3.5)
    ap.add_argument("--voice", type=float, nargs=2, required=True, metavar=("START", "END"))
    a = ap.parse_args()
    make(a.out, a.total, a.lead, *a.voice)

"""Generator dźwięków (rola C): synteza proceduralna wszystkich efektów i pętli do assets/audio/*.ogg.

Uruchom:  python tools/gen_audio.py      (wymaga numpy; do .ogg potrzebny ffmpeg, bez niego zostają .wav)
Gra ładuje .ogg albo .wav; brak pliku = cisza. Wszystko jest deterministyczne (stałe ziarna losowe).
"""
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

SR = 44100
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "audio"
FFMPEG = shutil.which("ffmpeg")
rng = np.random.default_rng(1234)


# --------------------------------------------------------------------------------------------
# podstawy
# --------------------------------------------------------------------------------------------

def t_axis(sec):
    return np.arange(int(sec * SR)) / SR


def noise(sec, seed=None):
    g = np.random.default_rng(seed) if seed is not None else rng
    return g.uniform(-1, 1, int(sec * SR))


def band(x, lo=None, hi=None, soft=0.15):
    """Filtr pasmowy w dziedzinie częstotliwości (zerofazowy, z miękkimi zboczami)."""
    n = len(x)
    if n == 0:
        return x
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    g = np.ones_like(f)
    if lo:
        g *= 1 / (1 + (lo / np.maximum(f, 1)) ** (2 / soft * 0.15 + 2))
    if hi:
        g *= 1 / (1 + (f / hi) ** (2 / soft * 0.15 + 2))
    return np.fft.irfft(X * g, n)


def lowpass(x, hi):
    return band(x, None, hi)


def highpass(x, lo):
    return band(x, lo, None)


def env_exp(n, decay):
    return np.exp(-np.arange(n) / SR / decay)


def adsr(n, a=0.01, d=0.1, s=0.7, r=0.2):
    e = np.ones(n) * s
    na, nd, nr = int(a * SR), int(d * SR), int(r * SR)
    na = min(na, n)
    e[:na] = np.linspace(0, 1, na)
    nd = min(nd, n - na)
    e[na:na + nd] = np.linspace(1, s, nd)
    if nr and nr < n:
        e[-nr:] *= np.linspace(1, 0, nr)
    return e


def sine(freq, sec, phase=0.0):
    t = t_axis(sec)
    if callable(freq):
        f = freq(t)
        return np.sin(2 * np.pi * np.cumsum(f) / SR + phase)
    return np.sin(2 * np.pi * freq * t + phase)


def saw(freq_arr):
    ph = np.cumsum(freq_arr) / SR
    return 2 * (ph - np.floor(ph + 0.5))


def M(*xs):
    """Suma sygnałów o różnej długości (krótsze dopełnione ciszą)."""
    n = max(len(x) for x in xs)
    out = np.zeros(n)
    for x in xs:
        out[: len(x)] += x
    return out


def place(dst, src, at_sec, gain=1.0):
    i = int(at_sec * SR)
    if i >= len(dst):
        return dst
    j = min(len(dst), i + len(src))
    dst[i:j] += src[: j - i] * gain
    return dst


def reverb(x, size=1.2, mix=0.3, damp=4000, seed=5):
    n = int(size * SR)
    ir = noise(size, seed) * np.exp(-np.arange(n) / SR / (size / 5))
    ir = lowpass(ir, damp)
    ir[0] = 0
    L = len(x) + n
    nfft = 1 << (L - 1).bit_length()
    wet = np.fft.irfft(np.fft.rfft(x, nfft) * np.fft.rfft(ir, nfft), nfft)[:L]
    wet /= max(1e-9, np.max(np.abs(wet))) / max(1e-9, np.max(np.abs(x)))
    out = np.zeros(L)
    out[: len(x)] += x * (1 - mix)
    out += wet * mix
    return out


def norm(x, peak=0.9):
    m = np.max(np.abs(x))
    return x * (peak / m) if m > 0 else x


def fade(x, fin=0.005, fout=0.02):
    x = x.copy()
    a, b = min(len(x) // 3, int(fin * SR)), min(len(x) // 3, int(fout * SR))
    if a:
        x[:a] *= np.linspace(0, 1, a)
    if b:
        x[-b:] *= np.linspace(1, 0, b)
    return x


def seamless(x, cross=1.0):
    """Pętla bez kliknięcia: ogon nakładamy płynnie na początek."""
    c = int(cross * SR)
    body = x[:-c].copy()
    w = np.linspace(0, 1, c)
    body[:c] = body[:c] * w + x[-c:] * (1 - w)
    return body


def write(name, x, peak=0.9, loop=False):
    OUT.mkdir(parents=True, exist_ok=True)
    x = norm(x, peak) if peak else x
    if not loop:
        x = fade(x, 0.002, 0.03)
    data = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    wav = OUT / f"{name}.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    if FFMPEG and "--wav" not in sys.argv:
        ogg = OUT / f"{name}.ogg"
        subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(wav), "-c:a", "libvorbis", "-q:a", "4", str(ogg)],
                       check=True)
        wav.unlink()


# --------------------------------------------------------------------------------------------
# klocki
# --------------------------------------------------------------------------------------------

def thump(sec=0.18, freq=70, click=0.5, grit=3000, seed=None):
    n = int(sec * SR)
    body = sine(lambda t: freq * (1 + 1.5 * np.exp(-t * 40)), sec) * env_exp(n, 0.04)
    hit = band(noise(sec, seed), 200, grit) * env_exp(n, 0.012) * click
    return body + hit


def creak(sec=1.0, base=180, wobble=40, seed=3, rough=0.6):
    t = t_axis(sec)
    g = np.random.default_rng(seed)
    slow = np.cumsum(g.normal(0, 1, len(t)))
    slow = lowpass(slow - slow.mean(), 6)
    slow /= max(1e-9, np.max(np.abs(slow)))
    f = base + wobble * slow
    # tarcie: impulsy o zmiennej częstotliwości przepuszczone przez rezonanse drewna
    ph = np.cumsum(f) / SR
    pulses = (np.diff(np.floor(ph), prepend=0) > 0).astype(float)
    pulses *= 0.6 + 0.4 * g.random(len(t))
    sig = band(pulses, 300, 2600) * 2 + band(noise(sec, seed + 1), 800, 3000) * rough * 0.05
    for fr in (520, 1150, 1900):
        sig += band(pulses, fr * 0.95, fr * 1.05) * 1.5
    return sig * adsr(len(t), 0.08, 0.2, 0.8, 0.3)


def click(sec=0.03, hi=6000, lo=1500, seed=None):
    n = int(sec * SR)
    return band(noise(sec, seed), lo, hi) * env_exp(n, 0.004)


def metal_hit(sec=1.2, freqs=(310, 547, 822, 1290, 1910), decay=0.35, seed=7):
    n = int(sec * SR)
    x = np.zeros(n)
    g = np.random.default_rng(seed)
    for k, f in enumerate(freqs):
        x += sine(f * g.uniform(0.98, 1.02), sec) * env_exp(n, decay / (1 + k * 0.4)) / (1 + k * 0.3)
    x += band(noise(sec, seed), 1000, 8000) * env_exp(n, 0.01) * 0.6
    return x


def voice_garble(sec=2.4, seed=11, pitch=115, whisper=False):
    """Zniekształcony głos (formanty na piłokształtnym źródle albo szumie) — niezrozumiały, ale 'ludzki'."""
    t = t_axis(sec)
    g = np.random.default_rng(seed)
    n = len(t)
    # sylaby: obwiednia amplitudy
    syl = np.zeros(n)
    pos = 0.05
    while pos < sec - 0.15:
        ln = g.uniform(0.09, 0.22)
        a = int(pos * SR)
        b = min(n, int((pos + ln) * SR))
        syl[a:b] = np.hanning(b - a) * g.uniform(0.6, 1.0)
        pos += ln + g.uniform(0.02, 0.12) + (0.25 if g.random() < 0.12 else 0)
    if whisper:
        src = noise(sec, seed)
    else:
        f0 = pitch * (1 + 0.12 * np.sin(2 * np.pi * 0.7 * t) + 0.05 * lowpass(g.normal(0, 1, n), 4) * 8)
        src = saw(f0)
    out = np.zeros(n)
    # formanty skaczą między samogłoskami
    vowels = [(700, 1200), (400, 2000), (300, 900), (550, 1700), (350, 2300)]
    seg = int(0.12 * SR)
    for i in range(0, n, seg):
        f1, f2 = vowels[g.integers(len(vowels))]
        chunk = src[i:i + seg + 400]
        y = band(chunk, f1 * 0.8, f1 * 1.25) * 1.2 + band(chunk, f2 * 0.85, f2 * 1.15)
        w = np.hanning(len(y))
        out[i:i + len(y)] += (y * w)[: max(0, min(len(y), n - i))]
    return out * syl


def radio(x, static=0.35, seed=21):
    """Brzmienie starego radia: pasmo 300-3000 Hz, przester, szum i zaniki."""
    n = len(x)
    g = np.random.default_rng(seed)
    y = band(x, 300, 3000)
    y = np.tanh(y / max(1e-9, np.max(np.abs(y))) * 2.2)
    fadeout = 0.6 + 0.4 * lowpass(g.normal(0, 1, n), 3) * 30
    y *= np.clip(fadeout, 0.15, 1.2)
    st = band(noise(n / SR, seed), 500, 7000) * static
    crackle = (g.random(n) < 0.0008) * g.uniform(-1, 1, n) * 1.5
    return M(y, st, band(crackle, 800, 9000))


def wind(sec, seed=31, lo=150, hi=900, gust=0.25):
    t = t_axis(sec)
    g = np.random.default_rng(seed)
    w = band(noise(sec, seed), lo, hi)
    mod = 0.55 + gust * lowpass(g.normal(0, 1, len(t)), 0.4) * 60
    whistle = sine(lambda tt: 620 + 90 * np.sin(2 * np.pi * 0.05 * tt + 1), sec) * 0.04 * np.clip(mod - 0.5, 0, 1)
    return w * np.clip(mod, 0.1, 1.5) + whistle


def room_tone(sec, seed=41, hum=50.0, hum_amt=0.0):
    x = band(noise(sec, seed), 40, 400) * 0.4
    if hum_amt:
        x += (sine(hum, sec) + 0.4 * sine(hum * 2, sec) + 0.15 * sine(hum * 3, sec)) * hum_amt
    return x


def drip(seed=0):
    sec = 0.35
    n = int(sec * SR)
    f = 1400 + np.random.default_rng(seed).uniform(-300, 400)
    return sine(lambda t: f * (1 + 0.8 * np.exp(-t * 60)), sec) * env_exp(n, 0.05)


# --------------------------------------------------------------------------------------------
# dźwięki
# --------------------------------------------------------------------------------------------

def jumpscare_sound():
    """Krzyk Widma: zgrzytliwy, opadający wrzask z szumem, uderzeniem basu i pogłosem (tylko własne ziarna)."""
    sec = 1.6
    t = t_axis(sec)
    n = len(t)
    env = np.minimum(1.0, t / 0.012) * np.exp(-np.maximum(0, t - 0.25) * 2.4)
    voice = np.zeros(n)
    for k, (f0, f1, amp) in enumerate(((980, 420, 0.5), (1240, 530, 0.35), (720, 300, 0.4), (1610, 700, 0.25))):
        f = f0 + (f1 - f0) * (1 - np.exp(-t * 2.2)) + 18 * np.sin(2 * np.pi * (31 + k * 3) * t)
        voice += saw(f) * amp
    voice = band(voice, 300, 6000)
    hiss = band(noise(sec, 900), 1500, 9000) * 0.55
    scream = np.tanh((voice + hiss) * 2.5) * env
    boom = np.concatenate([thump(0.6, 38, 2.5, 600, 901) * 1.6, np.zeros(n - int(0.6 * SR))])
    return reverb(M(scream, boom), 1.4, 0.35)


def ending_film_sounds():
    """Dźwięki filmu końcowego: pozytywka, poranek (ptaki, zegar), radio z muzyką, pukanie, kubki."""
    S, L = {}, {}
    # pozytywka: walc w a-moll / C-dur, szarpane metalowe języczki
    beat = 0.5
    tune = [(69, 3), (72, 1), (76, 2), (74, 3), (72, 1), (71, 2), (72, 3), (69, 1), (67, 2), (69, 6),
            (64, 3), (67, 1), (72, 2), (71, 3), (69, 1), (67, 2), (65, 3), (69, 1), (72, 2), (71, 6),
            (69, 3), (72, 1), (76, 2), (77, 3), (76, 1), (74, 2), (72, 3), (74, 1), (71, 2), (69, 6)]
    length = sum(n for _, n in tune) * beat
    x = np.zeros(int((length + 2) * SR))
    at = 0.0
    for i, (m, n) in enumerate(tune):
        f = 440 * 2 ** ((m - 69) / 12)
        ln = 2.2
        tine = (sine(f, ln) + 0.25 * sine(f * 3.93, ln) * env_exp(int(ln * SR), 0.05) + 0.1 * sine(f * 2, ln))
        place(x, tine * env_exp(int(ln * SR), 0.6) * 0.3, at)
        if n >= 3:  # bas co takt
            fb = f / 4
            place(x, sine(fb, ln) * env_exp(int(ln * SR), 0.8) * 0.12, at)
        at += n * beat
    x = reverb(x, 1.8, 0.35)[: int(length * SR)]
    L["music_ending"] = seamless(x, 1.0)
    # poranek: tykanie zegara, ptaki za oknem, cichy pokój
    sec = 16
    x = room_tone(sec, 600) * 0.15
    for i in range(sec * 2):
        place(x, click(0.02, 5000, 1800, 610 + i) * (0.22 if i % 2 else 0.16), i * 0.5)
    g = np.random.default_rng(620)
    for k in range(14):
        at = g.uniform(0.2, sec - 1.0)
        base = g.uniform(2600, 4200)
        for j in range(g.integers(2, 5)):
            ln = g.uniform(0.06, 0.14)
            tt = t_axis(ln)
            chirp = np.sin(2 * np.pi * (base + 1800 * tt / ln * g.choice((-1, 1))) * tt) * np.hanning(len(tt))
            place(x, chirp * 0.12, at + j * g.uniform(0.1, 0.18))
    L["ambient_morning"] = seamless(reverb(x, 0.8, 0.2)[: sec * SR], 1.0)
    # radio: ciepła muzyka i krótki komunikat spikera, przez głośniczek
    sec = 32
    x = np.zeros(sec * SR)
    chords = [(261.6, 329.6, 392.0), (220.0, 261.6, 329.6), (174.6, 220.0, 261.6), (196.0, 246.9, 293.7)]
    step = 0.3
    for i in range(int((sec - 4.5) / step)):
        ch = chords[(i // 8) % len(chords)]
        f = ch[i % 3] * (2 if (i // 3) % 2 else 1)
        place(x, (sine(f, 0.6) + 0.3 * sine(f * 2, 0.6)) * env_exp(int(0.6 * SR), 0.18) * 0.18, 4.5 + i * step)
        if i % 8 == 0:
            place(x, sine(ch[0] / 2, 2.4) * adsr(int(2.4 * SR), 0.05, 0.3, 0.6, 0.8) * 0.14, 4.5 + i * step)
    place(x, voice_garble(3.2, 630, 150) * 0.5, 0.6)
    x = band(x, 280, 3600)
    x = M(x, band(noise(sec, 631), 1000, 6000) * 0.012)
    L["radio_music"] = seamless(x, 0.5)
    # pukanie w drewniane drzwi pokoju
    kn = np.zeros(int(1.4 * SR))
    for i, at in enumerate((0.0, 0.28, 0.56)):
        place(kn, thump(0.16, 150, 0.9, 2200, 640 + i), at, 1.0 if i < 2 else 0.8)
    S["door_knock"] = reverb(kn, 0.5, 0.2)
    # kubki stawiane na stole
    cu = np.zeros(int(1.6 * SR))
    place(cu, M(metal_hit(0.6, (1870, 2950, 4310), 0.09, 650) * 0.5, thump(0.08, 210, 0.6, 3000, 651) * 0.6), 0.0)
    place(cu, M(metal_hit(0.6, (1720, 2810, 4090), 0.08, 652) * 0.4, thump(0.08, 190, 0.6, 3000, 653) * 0.5), 0.45)
    S["cups"] = reverb(cu, 0.5, 0.2)
    return S, L


def build():
    S = {}
    S["step"] = M(thump(0.16, 65, 0.7, 2500, 1), click(0.05, 5000, 1500, 2) * 0.3)
    sb = np.zeros(int(1.6 * SR))
    for i, at in enumerate((0.0, 0.5, 0.95)):
        place(sb, thump(0.2, 55, 0.9, 1800, 10 + i), at, 1.0 - i * 0.1)
    S["steps_behind"] = reverb(sb, 0.9, 0.45, 2500)
    S["stairs"] = reverb(M(*[place(np.zeros(int(0.9 * SR)), thump(0.15, 70, 0.8, 2400, 20 + i), i * 0.17, 0.8)
                             for i in range(5)]), 0.5, 0.25)
    S["door_open"] = np.concatenate([click(0.04, 4000, 800, 31) * 2, creak(0.85, 160, 60, 32)])
    S["door_creak"] = reverb(creak(1.6, 120, 50, 33) * 0.8, 1.0, 0.35)
    S["door_metal"] = np.concatenate([metal_hit(0.3, (180, 260, 410, 720), 0.1, 34) * 0.6, creak(0.7, 90, 30, 35, 1.0)])
    S["door7_open"] = reverb(np.concatenate([metal_hit(0.4, (90, 140, 230, 400), 0.2, 36), creak(1.6, 70, 25, 37, 1.2)]), 1.4, 0.4)
    lk = np.zeros(int(0.5 * SR))
    for i in range(4):
        place(lk, M(metal_hit(0.12, (900, 1500, 2300), 0.03, 40 + i) * 0.7, click(0.03, 5000, 900, 50 + i)), i * 0.09)
    S["door_locked"] = lk
    S["key_turn"] = place(place(np.zeros(int(0.4 * SR)), click(0.04, 7000, 1200, 61) * 1.5, 0.0),
                          metal_hit(0.2, (1200, 1800, 2600), 0.04, 62), 0.18, 0.8)
    S["flashlight_click"] = M(click(0.035, 8000, 2000, 71), place(np.zeros(int(0.06 * SR)), click(0.02, 6000, 1500, 72), 0.03, 0.6))
    fd = click(0.04, 8000, 2000, 73)
    buzz = saw(np.linspace(180, 40, int(0.5 * SR))) * np.linspace(0.4, 0, int(0.5 * SR))
    S["flashlight_die"] = np.concatenate([fd, band(buzz, 80, 2000)])
    bs = np.zeros(int(0.5 * SR))
    for i, at in enumerate((0.0, 0.12, 0.33)):
        place(bs, click(0.04, 5000, 600, 80 + i) * 1.2, at)
    S["battery_swap"] = bs
    S["pickup"] = M(band(noise(0.25, 90), 1500, 6000) * adsr(int(0.25 * SR), 0.02, 0.05, 0.5, 0.15) * 0.5,
                    place(np.zeros(int(0.25 * SR)), sine(1800, 0.15) * env_exp(int(0.15 * SR), 0.04) * 0.25, 0.05))
    pp = band(noise(0.45, 91), 1500, 9000)
    flutter = np.clip(lowpass(np.random.default_rng(92).normal(0, 1, len(pp)), 30) * 25, 0, 1)
    S["paper"] = pp * flutter * adsr(len(pp), 0.02, 0.1, 0.8, 0.15)
    S["drawer"] = M(band(noise(0.5, 93), 150, 1500) * adsr(int(0.5 * SR), 0.05, 0.1, 0.7, 0.1) * 0.7,
                    place(np.zeros(int(0.5 * SR)), thump(0.12, 90, 0.8, 2000, 94), 0.4))
    S["wardrobe"] = M(creak(0.5, 220, 40, 95) * 0.8, band(noise(0.5, 96), 300, 2500) * 0.15 * adsr(int(0.5 * SR), 0.1, 0.1, 0.5, 0.2))
    S["metal_tap"] = metal_hit(0.5, (600, 1100, 1700), 0.12, 97)

    S["radio_voice"] = radio(voice_garble(2.6, 101, 120), 0.25, 102)
    S["radio_static_burst"] = band(noise(0.4, 103), 400, 8000) * adsr(int(0.4 * SR), 0.01, 0.05, 0.8, 0.2)
    rb = radio(np.concatenate([voice_garble(1.0, 104, 140), np.zeros(int(0.2 * SR)),
                               voice_garble(0.9, 105, 140), np.zeros(int(0.2 * SR)), voice_garble(0.8, 106, 130)]), 0.5, 107)
    S["radio_burst"] = rb
    S["code_beep"] = sine(1650, 0.07) * adsr(int(0.07 * SR), 0.002, 0.01, 0.8, 0.02) * 0.5
    S["code_ok"] = M(np.concatenate([sine(1300, 0.09), sine(1950, 0.16)]) * 0.5,
                     place(np.zeros(int(0.25 * SR)), metal_hit(0.2, (400, 800), 0.05, 108), 0.1, 0.8))
    S["code_wrong"] = band(saw(np.full(int(0.4 * SR), 110.0)), 80, 1500) * adsr(int(0.4 * SR), 0.005, 0.05, 0.8, 0.05)
    S["ui_move"] = M(click(0.025, 4000, 1500, 111) * 0.6, sine(900, 0.025) * 0.15)
    S["ui_select"] = M(sine(lambda t: 500 + 300 * t / 0.2, 0.2) * env_exp(int(0.2 * SR), 0.06) * 0.4, click(0.03, 3000, 500, 112) * 0.4)
    S["ui_tick"] = click(0.02, 3000, 800, 113) * 0.5
    S["type"] = M(click(0.02, 3500, 900, 114) * 0.6, thump(0.03, 180, 0.2, 2000, 115) * 0.2)
    S["fuse_in"] = M(metal_hit(0.25, (700, 1300), 0.05, 121) * 0.6, click(0.04, 4000, 800, 122))
    S["fuse_out"] = M(click(0.05, 3000, 600, 123), metal_hit(0.2, (500, 900), 0.04, 124) * 0.3)
    S["lever"] = M(thump(0.4, 60, 1.0, 1500, 125), metal_hit(0.5, (220, 380, 610), 0.15, 126) * 0.7)
    sp = np.zeros(int(1.2 * SR))
    g = np.random.default_rng(127)
    for _ in range(60):
        place(sp, click(0.01, 12000, 2000, int(g.integers(1e6))) * g.uniform(0.3, 1.2), g.uniform(0, 0.9) ** 2)
    S["spark"] = M(sp, band(saw(np.full(len(sp), 100.0)), 100, 3000) * env_exp(len(sp), 0.2) * 0.4)

    hum_sec = 3.5
    t = t_axis(hum_sec)
    rise = np.clip(t / 2.2, 0, 1)
    hum = (sine(lambda tt: 50 * (0.6 + 0.4 * np.clip(tt / 2.2, 0, 1)), hum_sec)
           + 0.5 * sine(lambda tt: 100 * (0.6 + 0.4 * np.clip(tt / 2.2, 0, 1)), hum_sec)
           + 0.2 * band(saw(np.full(len(t), 150.0)), 100, 2000)) * rise
    po = hum * adsr(len(t), 0.05, 0.2, 1.0, 0.6) * 0.7
    for i, at in enumerate((0.3, 1.1, 1.7, 2.2, 2.4)):
        place(po, M(thump(0.2, 90, 1.0, 3000, 130 + i), metal_hit(0.3, (1800, 2600), 0.05, 140 + i) * 0.3), at, 0.8)
    S["power_on"] = reverb(po, 0.8, 0.3)
    pdn = np.zeros(int(3.5 * SR))
    place(pdn, thump(1.2, 38, 1.5, 1200, 150) * 1.4, 0.0)
    for i in range(7):
        place(pdn, band(noise(0.25, 151 + i), 2000, 10000) * env_exp(int(0.25 * SR), 0.05) * 0.6, 0.2 + i * 0.28 + (i % 2) * 0.07)
    t = t_axis(3.5)
    pdn += (sine(lambda tt: 50 * np.exp(-tt * 0.8), 3.5) * 0.5) * np.exp(-t * 0.7)
    S["power_down"] = reverb(pdn, 1.5, 0.35)
    fl = np.zeros(int(1.6 * SR))
    for i in range(6):
        place(fl, M(band(saw(np.full(int(0.12 * SR), 100.0)), 100, 4000) * 0.5, click(0.02, 9000, 2000, 160 + i)), i * 0.22 + (i % 2) * 0.05)
    S["power_flicker"] = fl

    t = t_axis(3.0)
    drone = (sine(lambda tt: 41 + 3 * tt, 3.0) + 0.5 * sine(lambda tt: 61.5 + 2 * tt, 3.0)) * adsr(len(t), 0.8, 0.5, 0.7, 1.2)
    wh = voice_garble(2.0, 171, whisper=True)
    wh = np.concatenate([np.zeros(int(0.5 * SR)), wh[::-1], np.zeros(int(0.5 * SR))])[: len(t)]
    S["entity_presence"] = reverb(M(drone * 0.8, band(wh, 1500, 7000) * 0.5), 1.2, 0.4)
    hs = band(noise(0.7, 172), 2500, 9000) * adsr(int(0.7 * SR), 0.01, 0.1, 0.6, 0.4)
    hs = M(hs, sine(lambda tt: 300 * np.exp(-tt * 4), 0.7) * env_exp(int(0.7 * SR), 0.2) * 0.4)
    S["entity_hiss"] = reverb(hs, 0.6, 0.3)
    sn = np.zeros(int(1.6 * SR))
    for i, at in enumerate((0.0, 0.25, 0.5, 1.0)):
        place(sn, band(noise(0.15, 180 + i), 1500, 6000) * np.hanning(int(0.15 * SR)), at, 0.9)
    S["entity_sniff"] = reverb(sn, 0.5, 0.25)
    S["whisper"] = reverb(band(voice_garble(1.8, 190, whisper=True), 1200, 8000), 0.7, 0.3)
    br = np.zeros(int(2.4 * SR))
    for i, (at, ln) in enumerate(((0.0, 0.9), (1.1, 1.1))):
        b = band(noise(ln, 195 + i), 400, 3500) * np.hanning(int(ln * SR))
        place(br, b, at, 1.0 if i == 0 else 0.8)
    S["breath_close"] = br
    t = t_axis(1.6)
    bell = (sine(1180, 1.6) + 0.7 * sine(1420, 1.6) + 0.3 * sine(2360, 1.6)) * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 22 * t)))
    S["phone_ring"] = reverb(bell * adsr(len(t), 0.01, 0.1, 0.9, 0.3) * 0.6, 1.0, 0.3)
    t = t_axis(3.0)
    motor = band(saw(70 + 10 * np.sin(2 * np.pi * 0.5 * t)), 40, 600) * 0.4
    slosh = band(noise(3.0, 200), 200, 1200) * (0.5 + 0.5 * np.sin(2 * np.pi * 1.3 * t)) * 0.5
    S["washer_spin"] = (motor + slosh) * adsr(len(t), 0.4, 0.2, 0.9, 0.8)
    kn = np.zeros(int(1.6 * SR))
    for i, at in enumerate((0.0, 0.35, 0.7)):
        place(kn, M(thump(0.25, 95, 1.2, 1500, 210 + i), metal_hit(0.3, (240, 410, 690), 0.08, 220 + i) * 0.3), at)
    S["knock"] = reverb(kn, 1.0, 0.35)
    t = t_axis(2.2)
    S["mirror_hum"] = reverb((sine(880, 2.2) + sine(883.5, 2.2) + 0.6 * sine(1320, 2.2) + 0.4 * sine(1327, 2.2))
                             * adsr(len(t), 0.6, 0.3, 0.6, 0.9) * 0.4, 1.5, 0.5)
    t = t_axis(3.5)
    boom = thump(2.0, 32, 2.0, 800, 230) * 1.5
    ring = sine(4100, 3.5) * np.exp(-t * 0.9) * 0.08
    S["caught"] = reverb(M(np.concatenate([boom, np.zeros(int(1.5 * SR))]), ring), 2.0, 0.5)
    t = t_axis(2.5)
    S["jumpscare"] = jumpscare_sound()
    S["ending_sting"] = reverb((sine(55, 2.5) + 0.6 * sine(82.4, 2.5) + 0.3 * sine(130.8, 2.5)) * adsr(len(t), 1.2, 0.3, 0.8, 0.8), 2.0, 0.4)

    # ---- pętle ----
    L = {}
    sec = 14
    x = room_tone(sec + 1, 300) * 0.6 + wind(sec + 1, 301, 120, 600, 0.3) * 0.5
    place(x, creak(1.2, 90, 20, 302) * 0.15, 6.0)
    L["ambient_flat"] = seamless(x, 1.0)
    x = room_tone(sec + 1, 310) * 0.5 + wind(sec + 1, 311, 200, 1400, 0.4) * 0.6
    x = reverb(x, 1.5, 0.4)[: (sec + 1) * SR]
    place(x, drip(312) * 0.3, 4.0)
    L["ambient_stairs"] = seamless(x, 1.0)
    x = room_tone(13, 320) * 0.5 + wind(13, 321, 120, 500, 0.2) * 0.3
    for i in range(12):
        place(x, M(click(0.03, 4000, 1200, 330 + i) * (0.5 if i % 2 else 0.35), metal_hit(0.08, (2400,), 0.02, 340 + i) * 0.1), 0.2 + i * 1.0)
    L["ambient_clock"] = seamless(x, 1.0)
    x = room_tone(15, 350) * 0.4
    g = np.random.default_rng(351)
    for i in range(9):
        place(x, reverb(drip(360 + i), 0.6, 0.4)[: int(0.9 * SR)] * g.uniform(0.3, 0.6), 0.5 + i * 1.5 + g.uniform(0, 0.6))
    L["ambient_drip"] = seamless(x, 1.0)
    x = room_tone(17, 370, 50, 0.12) * 0.8 + band(noise(17, 371), 30, 120) * 0.4
    place(x, creak(2.5, 50, 15, 372, 1.5) * 0.25, 5.0)
    for i in range(6):
        place(x, reverb(drip(380 + i), 0.8, 0.5)[: SR] * 0.35, 1.0 + i * 2.6)
    L["ambient_cellar"] = seamless(x, 1.0)
    # pokój 7: niski dron i odległa pozytywka
    t = t_axis(17)
    x = (sine(36.7, 17) + 0.5 * sine(55, 17)) * 0.25 + room_tone(17, 390) * 0.3
    melody = [659, 587, 523, 494, 523, 587, 440, 0, 659, 587, 523, 587, 494, 0, 0, 0]
    for i, f in enumerate(melody):
        if f:
            note = (sine(f, 1.4) + 0.3 * sine(f * 2.01, 1.4)) * env_exp(int(1.4 * SR), 0.35) * 0.12
            place(x, note, 0.5 + i * 0.95)
    x = reverb(x, 2.0, 0.5)[: len(t)]
    L["ambient_room7"] = seamless(x, 1.0)
    L["ambient_title"] = seamless(wind(21, 400, 150, 1200, 0.45) * 0.8 + (sine(41.2, 21) + 0.5 * sine(61.7, 21)) * 0.12, 1.0)
    L["ambient_wind"] = seamless(wind(13, 410, 200, 1500, 0.5), 1.0)
    hb = np.zeros(int(6 * 60 / 72 * SR) + SR)
    for i in range(6):
        at = i * 60 / 72
        place(hb, thump(0.22, 48, 0.3, 300, 420 + i), at, 1.0)
        place(hb, thump(0.2, 42, 0.2, 250, 430 + i), at + 0.28, 0.7)
    L["heartbeat"] = seamless(lowpass(hb, 400), 0.5)
    eb = np.zeros(int(9 * SR))
    for i, at in enumerate((0.2, 2.4, 4.6, 6.8)):
        inh = band(noise(1.1, 440 + i), 300, 2500) * np.hanning(int(1.1 * SR))
        exh = band(noise(1.0, 450 + i), 150, 1500) * np.hanning(int(1.0 * SR)) * 1.2
        place(eb, inh, at)
        place(eb, exh, at + 1.1)
    eb = reverb(eb, 0.6, 0.3)[: len(eb)]
    L["entity_breath"] = seamless(M(eb, sine(55, len(eb) / SR) * 0.03), 0.5)
    L["radio_static"] = seamless(radio(voice_garble(9, 460, 130) * 0.25, 0.9, 461), 0.5)
    t = t_axis(17)
    chords = [(220, 261.6, 329.6), (196, 246.9, 293.7), (174.6, 220, 261.6), (196, 246.9, 329.6)]
    x = np.zeros(len(t))
    for i, ch in enumerate(chords):
        seg = np.zeros(int(4.5 * SR))
        for f in ch:
            seg += (sine(f, 4.5) + 0.2 * sine(f * 2, 4.5)) * 0.15
        place(x, seg * adsr(len(seg), 1.2, 0.5, 0.8, 1.6), i * 4.0)
    L["ending_good"] = seamless(reverb(x, 2.5, 0.5)[: len(t)], 1.0)
    t = t_axis(15)
    x = (sine(lambda tt: 46 + 0.6 * np.sin(2 * np.pi * 0.07 * tt), 15) + 0.6 * sine(69.3, 15) + 0.3 * sine(97.9, 15)) * 0.3
    x += wind(15, 470, 80, 400, 0.3) * 0.3
    L["ending_bad"] = seamless(reverb(x, 2.0, 0.4)[: len(t)], 1.0)
    fs, fl = ending_film_sounds()
    S.update(fs)
    L.update(fl)
    return S, L


def main():
    S, L = build()
    for name, x in S.items():
        write(name, x, 0.9)
    for name, x in L.items():
        write(name, x, 0.8, loop=True)
    print(f"Wygenerowano {len(S) + len(L)} dźwięków w {OUT}" + ("" if FFMPEG else " (WAV, brak ffmpeg)"))


if __name__ == "__main__":
    main()

"""Frame-addressed Foley mix. Music and synthesized effects stay separate."""

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

rate, score = wavfile.read("assets/flight.wav")
assert rate == 48000 and score.shape == (13 * rate, 2)
score = score.astype(float) / 32768
fx = np.zeros_like(score)
rng = np.random.default_rng(923)
beat = 30  # 120 BPM at 60 fps
tau = np.pi * 2


def time(seconds):
    return np.arange(round(seconds * rate)) / rate


def layer(frame, samples, pan=0):
    start = round(frame * rate / 60)
    stereo = np.array([1 - pan, 1 + pan]) ** 0.5
    n = min(len(samples), len(fx) - start)
    fx[start : start + n] += samples[:n, None] * stereo[None, :]


def air(t, lo, hi):
    filt = butter(2, [lo, hi], btype="bandpass", fs=rate, output="sos")
    v = sosfilt(filt, rng.normal(size=len(t)))
    return v / np.max(np.abs(v))


def thock(frame, hz, vol, pan=0):
    t = time(0.142)
    click = air(t, 1750, 9100) * np.exp(-270 * t)
    shell = np.sin(tau * (hz * t + 0.9 * (1 - np.exp(-410 * t)))) * np.exp(-57 * t)
    layer(frame, vol * (click * 1.3 + shell * 0.63 + air(t, 185, 860) * np.exp(-53 * t)), pan)
    layer(frame + 2.35, vol * 0.32 * (shell - click), pan)


def pop(frame, hz, vol, pan=0):
    t = time(0.19)
    phase = tau * hz * (t + 0.014 * np.exp(-44 * t))
    signal = (np.sin(phase) + 0.14 * np.sin(2 * phase)) * (1 - np.exp(-750 * t)) * np.exp(-32 * t)
    layer(frame, vol * signal, pan)


def sweep(frame, duration, vol, direction):
    t = time(duration)
    u = t / duration
    for j in range(4):
        env = np.exp(-(((u - 0.27 - j * 0.147) / 0.197) ** 2)) * np.sin(u * np.pi)
        layer(frame, vol * air(t, 240 * 2**j, 710 * 2**j) * env, direction * (j - 1.5) * 0.5)


def chime(frame, hz, vol):
    t = time(1.6)
    for ratio, gain, decay, pan in [
        (1, 1, 4, -0.25),
        (1.004, 0.42, 6, 0.5),
        (2.57, 0.2, 14, 0.2),
        (4.16, 0.08, 21, -0.2),
    ]:
        env = (1 - np.exp(-1300 * t)) * np.exp(-decay * t)
        layer(frame, vol * gain * env * np.sin(tau * hz * ratio * t), pan)


thock(0, 126, 0.13)
thock(15, 252, 0.22, -0.17)
sweep(23, 0.22, 0.085, 1)
pop(45, 737, 0.10, 0.24)
# Mechanical key travel in the break under the four words.
for j, hz in enumerate((192, 263, 201, 342)):
    thock(2 * beat + j * beat / 2, hz, 0.234, 0.22 * (-1) ** j)
sweep(108, 0.44, 0.17, -1)
sweep(137, 0.66, 0.128, 1)
for j, frame in enumerate([180, 300, 420]):
    pan = 0.26 if j != 1 else -0.26
    thock(frame, 164, 0.14, -pan)
    pop(frame + 29, 681 if j != 1 else 539, 0.165, pan)
    if j < 2:
        sweep(frame + 107, 0.28, 0.082, 1 if j == 1 else -1)
thock(329, 376, 0.18)
chime(420, 1047, 0.078)
chime(540, 1319, 0.081)
for j in range(5):
    thock(555 + j * 15, 152 + j * 54, 0.12, 0.19 * (-1) ** j)
sweep(599, 0.51, 0.159, 1)
thock(630, 112, 0.20)
chime(631, 1047, 0.032)
pop(643, 797, 0.05, 0.1)

mix = score + fx
mix[-4800:] *= np.linspace(1, 0, 4800)[:, None]
mix *= min(1.15, 0.855 / np.max(np.abs(mix)))
for name, x in [("foley", fx), ("mix", mix)]:
    wavfile.write("build/" + name + ".wav", rate, np.round(x * 32767).astype(np.int16))

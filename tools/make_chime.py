"""Synthesize assets/chime.wav: a soft two-note bell used for stage changes and reminders.

Generated from plain sine partials so the project ships no third-party audio.
"""
import math
import struct
import wave
from pathlib import Path

RATE = 44100
OUT = Path(__file__).resolve().parents[1] / "assets" / "chime.wav"


def bell(frequency: float, start: float, length: float, samples: list[float]) -> None:
    # Inharmonic partials give a gentle glass-bell timbre.
    partials = ((1.0, 1.0), (2.76, 0.32), (5.4, 0.12), (0.5, 0.18))
    begin = int(start * RATE)
    for i in range(int(length * RATE)):
        t = i / RATE
        attack = min(1.0, t / 0.006)
        envelope = attack * math.exp(-t * 3.2)
        value = sum(a * math.sin(math.tau * frequency * m * t) * math.exp(-t * m * 0.9) for m, a in partials)
        index = begin + i
        if index < len(samples):
            samples[index] += value * envelope


def main() -> None:
    total = 1.9
    samples = [0.0] * int(total * RATE)
    bell(987.77, 0.0, 1.9, samples)   # B5
    bell(1318.51, 0.22, 1.68, samples)  # E6
    peak = max(abs(v) for v in samples) or 1.0
    with wave.open(str(OUT), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(RATE)
        stream.writeframes(b"".join(struct.pack("<h", int(v / peak * 0.7 * 32767)) for v in samples))
    print(OUT)


if __name__ == "__main__":
    main()

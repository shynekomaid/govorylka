"""Text as chirps that a phone can read (the Waver app), by the ggwave library."""
import numpy as np
import ggwave

RATE, MOST = 16000, 140                         # bytes in one message; a Cyrillic letter takes two
ggwave.disableLog()


def encode(text):
    data = text.strip().encode()
    if not data:
        raise RuntimeError("Напиши, що передати")
    if len(data) > MOST:
        raise RuntimeError("Задовге: до 70 українських літер або 140 латинських")
    how = ggwave.getDefaultParameters()
    how["sampleRateOut"], how["sampleFormatOut"] = RATE, 4          # 4: 16-bit
    one = ggwave.init(how)
    try:
        sound = np.frombuffer(ggwave.encode(data, protocolId=1, volume=50, instance=one), np.int16).astype(float)
    finally:
        ggwave.free(one)
    return (sound / np.abs(sound).max() * 30000).astype(np.int16).tobytes()

from __future__ import annotations

import io
import wave

import numpy as np


def float_to_wav(samples: np.ndarray, sample_rate: int) -> bytes:
    """Encode mono float32 [-1, 1] samples as 16-bit PCM WAV."""
    pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm.tobytes())
    return buf.getvalue()

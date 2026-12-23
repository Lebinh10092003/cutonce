"""Tai của máy: chép lời bằng faster-whisper trên máy này, mỗi video một lần."""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np

from .chung import FFMPEG, Loi, chay


class Tai:
    def __init__(self, model: str | None = None):
        try:
            import ctranslate2
            from faster_whisper import WhisperModel
        except ImportError as error:
            raise Loi('Chưa có phần chép lời. Cài: pip install "cutonce[loi]"') from error
        card = os.environ.get("CUTONCE_CPU") != "1" and ctranslate2.get_cuda_device_count() > 0
        self.ten = model or ("turbo" if card else "small")
        self.model = WhisperModel(self.ten, device="cuda" if card else "cpu", compute_type="int8_float16" if card else "int8")

    def chep(self, path: Path, language: str | None = "vi") -> list[tuple]:
        """[(giây đầu, giây cuối, câu, [[giây đầu, giây cuối, chữ], ...]), ...]"""
        # ffmpeg đọc tiếng thay cho PyAV: PyAV 17 đổi cách gọi làm faster-whisper 1.x hỏng (gặp ngày 22/12/2026)
        done = chay([FFMPEG, "-v", "error", "-nostdin", "-i", path, "-map", "0:a:0", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"])
        if done.returncode or not done.stdout:
            raise Loi("không đọc được tiếng: " + done.stderr.decode("utf-8", "replace").strip()[-160:])
        sound = np.frombuffer(done.stdout, "<i2").astype("float32") / 32768
        segments, _ = self.model.transcribe(sound, language=language, vad_filter=True, beam_size=5, word_timestamps=True,
                                            condition_on_previous_text=False)
        out = []
        for s in segments:
            words = s.words or []
            text = s.text.strip()
            # máy hay bịa lời khi chỉ có nhạc: câu máy không chắc thì bỏ, không để nó dẫn việc chọn cảnh đi sai
            sure = sum(w.probability for w in words) / len(words) if words else 0
            if text and sure >= 0.45:
                out.append((round(words[0].start, 3), round(words[-1].end, 3), text, [[round(w.start, 3), round(w.end, 3), w.word.strip()] for w in words if w.word.strip()]))
        return out

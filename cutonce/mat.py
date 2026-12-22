"""Mắt của máy: SigLIP 2 (Google, Apache-2.0, đa ngữ) chạy bằng ONNX trên máy này. Hiểu câu tả cảnh bằng tiếng Việt."""
from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np

from .chung import Loi, thu_muc_du_lieu

REPO = "onnx-community/siglip2-base-patch16-224-ONNX"
REVISION = "dedd1e35000301332db9d8d769b3c0f9d5af72ad"  # ghim đúng bản đã thử
HINH = "onnx/vision_model.onnx"
CHU = "onnx/text_model_fp16.onnx"  # bản int8 nhẹ hơn nhưng tìm tiếng Việt kém hẳn (74% so với 98%, xem docs/KET-QUA-DO.md)
TEN = "siglip2-base-224"


def _tai(name: str) -> str:
    from huggingface_hub import hf_hub_download
    try:
        return hf_hub_download(REPO, name, revision=REVISION, cache_dir=os.environ.get("CUTONCE_MODELS") or str(thu_muc_du_lieu() / "models"))
    except Exception as error:  # noqa: BLE001
        raise Loi(f"Chưa tải được mô hình {name} (cần mạng ở lần đầu, khoảng 970 MB cả bộ): {error}") from error


class Mat:
    ten = TEN

    def __init__(self):
        self._hinh = self._chu = self._tok = None

    def _phien(self, name: str):
        import onnxruntime as ort
        have = ort.get_available_providers()
        # card NVIDIA (onnxruntime-gpu), mọi card trên Windows (onnxruntime-directml), không có thì CPU
        want = [p for p in ("CUDAExecutionProvider", "DmlExecutionProvider") if p in have and os.environ.get("CUTONCE_CPU") != "1"]
        options = ort.SessionOptions()
        options.log_severity_level = 3
        # onnxruntime dưới 1.28 lỗi khi gộp LayerNorm của bản fp16 (phần chữ): tắt đúng phép gộp đó, kết quả không đổi
        tat = {"disabled_optimizers": ["SimplifiedLayerNormFusion"]} if name == CHU else {}
        return ort.InferenceSession(_tai(name), options, providers=[*want, "CPUExecutionProvider"], **tat)

    def hinh(self, images: list) -> np.ndarray:
        """Vector đơn vị của các khung BGR."""
        if self._hinh is None:
            self._hinh = self._phien(HINH)
        rows = []
        for start in range(0, len(images), 16):
            batch = np.stack([cv2.cvtColor(cv2.resize(i, (224, 224), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB) for i in images[start:start + 16]])
            x = (batch.astype("float32") / 127.5 - 1).transpose(0, 3, 1, 2)
            rows.append(self._ra(self._hinh, {"pixel_values": x}))
        return np.concatenate(rows) if rows else np.zeros((0, 768), "float32")

    def chu(self, texts: list[str]) -> np.ndarray:
        if self._chu is None:
            from tokenizers import Tokenizer
            self._chu = self._phien(CHU)
            self._tok = Tokenizer.from_file(_tai("tokenizer.json"))
            self._tok.enable_truncation(64)
            self._tok.enable_padding(length=64, pad_id=0, pad_token="<pad>")
        ids = np.array([self._tok.encode(t.lower().strip()).ids for t in texts], dtype="int64")
        return self._ra(self._chu, {"input_ids": ids})

    @staticmethod
    def _ra(session, feed) -> np.ndarray:
        names = [o.name for o in session.get_outputs()]
        out = session.run(["pooler_output"] if "pooler_output" in names else [names[-1]], feed)[0].astype("float32")
        return out / np.linalg.norm(out, axis=1, keepdims=True)

"""Chạy trong môi trường Python RIÊNG của giọng đọc (xem giong.py), không phải của CutOnce. Mỗi dòng stdin là một yêu cầu JSON,
mỗi dòng stdout là một câu trả lời; mô hình nạp một lần rồi ở lại. Cách gọi học từ tools/tts/vieneu_batch.py của VideoStudio."""
import json
import os
import sys


def main():
    say = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # thư viện có in gì ra stdout cũng không lẫn vào câu trả lời
    from vieneu import Vieneu
    tts = Vieneu(mode="v3turbo", device="cpu", backend="onnx")
    say.write(json.dumps({"giong": [{"ma": i, "ten": n} for n, i in tts.list_preset_voices()]}) + "\n")
    say.flush()
    for line in sys.stdin.buffer:
        ask = json.loads(line.decode("utf-8"))
        try:
            # 0.3: đọc đều và rõ hơn mức mặc định 0.8
            tts.save(tts.infer(ask["chu"], voice=ask["giong"], temperature=0.3), ask["ra"])
            back = {"ok": True}
        except Exception as error:  # noqa: BLE001
            back = {"ok": False, "loi": f"{type(error).__name__}: {error}"[:200]}
        say.write(json.dumps(back) + "\n")
        say.flush()


main()

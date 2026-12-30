"""Bounded CPU-only OCR for shadow drafts. Run each image outside the Django worker."""
import json
import subprocess
import sys


def recognize(png):
    try:
        result = subprocess.run(
            [sys.executable, "-B", "-m", "recruitment.ingestion.ocr"],
            input=png, capture_output=True, check=True, timeout=75,
        )
    except subprocess.SubprocessError as exc:
        raise RuntimeError("OCR failed or exceeded page budget") from exc
    return json.loads(result.stdout)


if __name__ == "__main__":
    import os
    from pathlib import Path
    from rapidocr import RapidOCR

    font = Path(os.getenv("GOVMATCH_OCR_FONT", "C:/Windows/Fonts/arial.ttf"))
    if not font.is_file():
        raise RuntimeError("Set GOVMATCH_OCR_FONT to a local font file")

    engine = RapidOCR(params={
        "Global.log_level": "error",
        "Global.font_path": str(font),
        "EngineConfig.onnxruntime.intra_op_num_threads": 2,
        "EngineConfig.onnxruntime.inter_op_num_threads": 1,
    })
    output = engine(sys.stdin.buffer.read())
    lines = []
    if output.boxes is not None:
        for box, text in zip(output.boxes, output.txts, strict=True):
            lines.append([text, box.min(axis=0).tolist() + box.max(axis=0).tolist()])
    print(json.dumps(lines))

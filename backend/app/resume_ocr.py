"""Render image-only PDF pages and recognize their text locally."""

from contextlib import closing
from functools import cache
from io import BytesIO
from math import isfinite, sqrt
from pathlib import Path
from threading import Lock

import rapidocr
from onnxruntime import disable_telemetry_events
from pypdfium2 import PdfDocument
from rapidocr import RapidOCR

RENDER_DPI = 180
MAX_PIXELS = 4_000_000
MAX_SIDE = 3_000
# PDFium is not thread-safe, and RapidOCR mutates its per-call configuration.
OCR_LOCK = Lock()


class OCRUnavailable(RuntimeError):
    pass


@cache
def _engine() -> RapidOCR:
    model_dir = Path(rapidocr.__file__).parent / "models"
    models = {
        "Det.model_path": model_dir / "PP-OCRv6_det_small.onnx",
        "Cls.model_path": model_dir / "ch_ppocr_mobile_v2.0_cls_mobile.onnx",
        "Rec.model_path": model_dir / "PP-OCRv6_rec_small.onnx",
    }
    if not all(path.is_file() for path in models.values()):
        raise OCRUnavailable("The bundled OCR models are missing.")
    disable_telemetry_events()
    return RapidOCR(params={
        **{key: str(path) for key, path in models.items()},
        "Global.max_side_len": MAX_SIDE,
        "Global.log_level": "error",
        "EngineConfig.onnxruntime.intra_op_num_threads": 2,
        "EngineConfig.onnxruntime.inter_op_num_threads": 1,
    })


def _render_scale(width: float, height: float) -> float:
    if not (isfinite(width) and isfinite(height) and width > 0 and height > 0):
        raise ValueError("Invalid PDF page dimensions.")
    # Use headroom for the renderer rounding each dimension up to a full pixel.
    return min(
        RENDER_DPI / 72,
        (MAX_SIDE - 1) / max(width, height),
        sqrt(MAX_PIXELS - 2 * MAX_SIDE) / (sqrt(width) * sqrt(height)),
    )


def recognize_pages(pdf: BytesIO, page_indexes: list[int]) -> dict[int, str]:
    recognized = {}
    with OCR_LOCK, closing(PdfDocument(pdf.getvalue())) as document:
        for index in page_indexes:
            with closing(document[index]) as page:
                scale = _render_scale(*page.get_size())
                with closing(page.render(scale=scale, draw_annots=False, may_draw_forms=False)) as bitmap:
                    try:
                        result = _engine()(bitmap.to_numpy())
                    except Exception as error:
                        raise OCRUnavailable("Local OCR failed.") from error
                    recognized[index] = "\n".join(line.strip() for line in (result.txts or ()) if line.strip())
    return recognized

"""Text grounding for the computer-use loop (optional RapidOCR backend).

The vision model normally returns pixel coordinates. When a button/link has
clear text, ``click_text`` is more robust: this module finds the text box on the
current screenshot and returns its center. OCR is deliberately on demand, since
recognising a 2560x1600 desktop on CPU can take several seconds.
"""
from __future__ import annotations

import difflib
import re
import sys
import threading
from pathlib import Path

_engine = None
_engine_error: Exception | None = None
_lock = threading.Lock()


def _setup_path() -> None:
    root = Path(__file__).resolve().parent.parent
    libs = root / "_pylibs"
    if libs.is_dir() and str(libs) not in sys.path:
        sys.path.insert(0, str(libs))


def available() -> bool:
    try:
        _engine_or_raise()
        return True
    except Exception:
        return False


def _engine_or_raise():
    global _engine, _engine_error
    if _engine is not None:
        return _engine
    with _lock:
        if _engine is not None:
            return _engine
        _setup_path()
        try:
            from rapidocr_onnxruntime import RapidOCR
            _engine = RapidOCR()
            _engine_error = None
        except Exception as exc:  # optional dependency / model problem
            _engine_error = exc
            raise
    return _engine


def normalize_text(text: str) -> str:
    return re.sub(r"[\W_]+", "", str(text)).lower()


def recognize(img, max_side: int = 1600) -> list[dict]:
    """Return OCR boxes in ORIGINAL screenshot coordinates.

    Each item: ``{"text", "confidence", "x", "y", "w", "h", "cx", "cy"}``.
    """
    engine = _engine_or_raise()
    from PIL import Image
    import numpy as np
    rgb = img.convert("RGB")
    w0, h0 = rgb.size
    scale = min(1.0, max_side / max(w0, h0))
    if scale < 1.0:
        work = rgb.resize((max(1, int(w0 * scale)), max(1, int(h0 * scale))), Image.LANCZOS)
    else:
        work = rgb
    # RapidOCR's OpenCV path expects BGR.
    arr = np.asarray(work)[:, :, ::-1].copy()
    result = engine(arr)
    rows = result[0] if isinstance(result, tuple) else result
    items: list[dict] = []
    for row in rows or []:
        try:
            box, text, confidence = row[0], str(row[1]), float(row[2])
            xs = [float(p[0]) for p in box]
            ys = [float(p[1]) for p in box]
        except (TypeError, ValueError, IndexError):
            continue
        if not text.strip():
            continue
        x = int(min(xs) / scale)
        y = int(min(ys) / scale)
        w = max(1, int((max(xs) - min(xs)) / scale))
        h = max(1, int((max(ys) - min(ys)) / scale))
        items.append(dict(text=text.strip(), confidence=confidence, x=x, y=y, w=w, h=h,
                          cx=x + w // 2, cy=y + h // 2))
    return items


def choose_match(items: list[dict], query: str, min_ratio: float = 0.55) -> dict | None:
    """Pick the best visible text whose label matches ``query``.

    Exact normalized matches win; otherwise prefer containment then sequence
    similarity, tie-broken by OCR confidence and reading order. Duplicate labels
    cannot be disambiguated here (the caller should use coordinate clicks then).
    """
    q = normalize_text(query)
    if not q:
        return None
    best, best_key = None, None
    for order, item in enumerate(items):
        text = normalize_text(item.get("text", ""))
        if not text:
            continue
        ratio = difflib.SequenceMatcher(None, q, text).ratio()
        if q == text:
            kind, rank = 3, 0.0
        elif q in text or text in q:
            kind, rank = 2, abs(len(text) - len(q)) / max(len(text), len(q), 1)
        elif ratio >= min_ratio:
            kind, rank = 1, 1.0 - ratio
        else:
            continue
        key = (kind, rank, float(item.get("confidence", 0.0)), -order)
        if best_key is None or key > best_key:
            best, best_key = item, key
    if best is None:
        return None
    return dict(best, match=dict(kind={3: "exact", 2: "contains", 1: "similar"}[best_key[0]],
                                 ratio=round(difflib.SequenceMatcher(None, q, normalize_text(best["text"])).ratio(), 3)))


def find_text(img, query: str, max_side: int = 1600) -> tuple[dict | None, list[dict]]:
    items = recognize(img, max_side=max_side)
    return choose_match(items, query), items

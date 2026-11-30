"""Measure the observed EBPro text layout model with Windows memory-DC GDI.

Only CreateCompatibleDC(NULL), font selection and text-measurement APIs are used.
No window, screen capture, clipboard, project or controller is accessed. The
model is empirical: at 96 DPI use negative round(Pro size * 96 / 72) as lfHeight,
then add two pixels to GDI's measured width and height. Other environments and
fonts are not automatically declared verified.
"""
from __future__ import annotations

import argparse
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
import os
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parent
MODEL_DPI = 96
BBOX_EXTRA = 2


class SIZE(C.Structure):
    _fields_ = [("cx", W.LONG), ("cy", W.LONG)]


class TEXTMETRICW(C.Structure):
    _fields_ = [
        (name, W.LONG) for name in (
            "height", "ascent", "descent", "internal_leading", "external_leading",
            "average_width", "max_width", "weight", "overhang", "aspect_x", "aspect_y")
    ] + [(name, W.WCHAR) for name in ("first_char", "last_char", "default_char", "break_char")] + [
        (name, W.BYTE) for name in ("italic", "underlined", "struck_out", "pitch_family", "charset")
    ]


def _gdi():
    if os.name != "nt":
        raise RuntimeError("Windows GDI is required")
    gdi = C.WinDLL("gdi32", use_last_error=True)
    declarations = {
        "CreateCompatibleDC": ([W.HDC], W.HDC),
        "DeleteDC": ([W.HDC], W.BOOL),
        "CreateFontW": ([C.c_int] * 5 + [W.DWORD] * 8 + [W.LPCWSTR], W.HFONT),
        "SelectObject": ([W.HDC, W.HGDIOBJ], W.HGDIOBJ),
        "DeleteObject": ([W.HGDIOBJ], W.BOOL),
        "GetDeviceCaps": ([W.HDC, C.c_int], C.c_int),
        "GetTextExtentPoint32W": ([W.HDC, W.LPCWSTR, C.c_int, C.POINTER(SIZE)], W.BOOL),
        "GetTextMetricsW": ([W.HDC, C.POINTER(TEXTMETRICW)], W.BOOL),
        "GetTextFaceW": ([W.HDC, C.c_int, W.LPWSTR], C.c_int),
    }
    for name, (args, result) in declarations.items():
        function = getattr(gdi, name)
        function.argtypes = args
        function.restype = result
    return gdi


def measure_text(font_name: str, pro_size: int, text: str) -> dict:
    """Return font matching, raw GDI extent and the empirical inclusive bbox size.

    Pass the exact stored font name, including ' Bold' when present. GDI resolves
    that name itself; no speculative font-name rewriting is performed.
    """
    if not isinstance(font_name, str) or not font_name or "\0" in font_name:
        raise ValueError("font_name must be a nonempty string without NUL")
    if len(font_name.encode("utf-16le")) // 2 > 31:
        raise ValueError("font_name exceeds GDI LF_FACESIZE; refusing silent truncation")
    if not isinstance(pro_size, int) or isinstance(pro_size, bool) or not 1 <= pro_size <= 255:
        raise ValueError("pro_size must be an integer from 1 to 255")
    if not isinstance(text, str) or not text or any(c in text for c in "\0\r\n\t"):
        raise ValueError("text must be a nonempty single line without NUL or tabs")
    units = len(text.encode("utf-16le")) // 2
    if units > 8192:
        raise ValueError("Text is too long for this probe")
    # Positive integer half-up rounding, consistent with the two observed sizes.
    em_pixels = (pro_size * MODEL_DPI + 36) // 72
    gdi = _gdi()
    hdc = gdi.CreateCompatibleDC(None)
    if not hdc:
        raise C.WinError(C.get_last_error())
    font = None
    previous = None
    try:
        dpi = (gdi.GetDeviceCaps(hdc, 88), gdi.GetDeviceCaps(hdc, 90))
        if dpi != (MODEL_DPI, MODEL_DPI):
            raise RuntimeError(f"The validated model requires a 96-DPI memory DC; observed {dpi}")
        # FW_NORMAL=400, DEFAULT_CHARSET=1, otherwise default GDI mapping/quality.
        # A face named '微软雅黑 Bold' resolves to actual weight 700 on this host.
        font = gdi.CreateFontW(-em_pixels, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 0, 0, font_name)
        if not font:
            raise C.WinError(C.get_last_error())
        previous = gdi.SelectObject(hdc, font)
        if not previous or previous == C.c_void_p(-1).value:
            previous = None
            raise C.WinError(C.get_last_error())
        extent = SIZE()
        metric = TEXTMETRICW()
        face = C.create_unicode_buffer(128)
        if not gdi.GetTextExtentPoint32W(hdc, text, units, C.byref(extent)):
            raise C.WinError(C.get_last_error())
        if not gdi.GetTextMetricsW(hdc, C.byref(metric)):
            raise C.WinError(C.get_last_error())
        if not gdi.GetTextFaceW(hdc, len(face), face):
            raise C.WinError(C.get_last_error())
        width, height = extent.cx + BBOX_EXTRA, extent.cy + BBOX_EXTRA
        return {
            "text": text, "utf16_units": units,
            "requested_font_name": font_name, "pro_size": pro_size,
            "memory_dc_dpi": list(dpi), "model_dpi": MODEL_DPI,
            "gdi_lf_height": -em_pixels, "gdi_requested_weight": 400,
            "actual_font_name": face.value,
            "exact_font_name_match": face.value.casefold() == font_name.casefold(),
            "actual_weight": metric.weight, "actual_italic": bool(metric.italic),
            "gdi_text_extent": {"width": extent.cx, "height": extent.cy},
            "gdi_metrics": {name: getattr(metric, name) for name in (
                "height", "ascent", "descent", "internal_leading", "external_leading")},
            "bbox_model_extra": {"width": BBOX_EXTRA, "height": BBOX_EXTRA},
            "bbox_size": {"width": width, "height": height},
            "inclusive_bbox_at_origin": [0, 0, width - 1, height - 1],
            "model_status": "empirical; validated only against explicitly recorded samples",
            "font_match_note": "Exact face matching does not prove that every glyph avoids fallback.",
        }
    finally:
        if previous:
            gdi.SelectObject(hdc, previous)
        if font:
            gdi.DeleteObject(font)
        gdi.DeleteDC(hdc)


def _short_unicode(data: bytes, offset: int) -> tuple[str, int]:
    if data[offset:offset + 3] != b"\xff\xfe\xff":
        raise ValueError(f"Expected short Unicode CString at {offset}")
    length = data[offset + 3]
    if length == 255:
        raise ValueError("Long CString encoding is outside the captured subset")
    end = offset + 4 + length * 2
    if end > len(data):
        raise ValueError("Truncated CString")
    return data[offset + 4:end].decode("utf-16le"), end


def validate_captures() -> dict:
    cases = [
        ("text_baseline_24_04.bin", 555, "6ed80e66a4ba1b43c51b4574cfb8c4b5e26daed7b66dcc7a5201010fe359b2cf"),
        ("text_size14_05.bin", 555, "fa28d46c5cfadb9719a1e0cbb241d5db4b27694c341ad8916d525d28ee666fd9"),
        ("text_bold14_06.bin", 565, "203f3c25382a7686f6c45d2c0fe8b14ea3337e6d5ebd5e768b3e57cd9564a2ef"),
    ]
    results = []
    for name, length, expected_hash in cases:
        path = ROOT / "samples" / name
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if len(data) != length or digest != expected_hash:
            raise ValueError(f"Captured evidence changed: {name}")
        caption, font_offset = _short_unicode(data, 474)
        font, size_offset = _short_unicode(data, font_offset)
        size = data[size_offset]
        bounds = struct.unpack_from("<4i", data, 24)
        if struct.unpack_from("<4i", data, 411) != bounds:
            raise ValueError(f"Header/object bounds differ: {name}")
        observed = {"width": bounds[2] - bounds[0] + 1, "height": bounds[3] - bounds[1] + 1}
        measured = measure_text(font, size, caption)
        results.append({
            "sample": str(path), "bytes": len(data), "sha256": digest,
            "caption_record_offset": 474, "font_record_offset": font_offset,
            "size_offset": size_offset, "anchor_offset": size_offset + 1,
            "anchor": list(struct.unpack_from("<2i", data, size_offset + 1)),
            "text_rgb_offset": size_offset + 9,
            "text_rgb": list(data[size_offset + 9:size_offset + 12]),
            "observed_bbox": list(bounds), "observed_bbox_size": observed,
            "measurement": measured,
            "exact_bbox_match": measured["bbox_size"] == observed,
        })
    return {
        "schema_version": 1, "record_date": "2026-11-26", "timezone": "Asia/Shanghai",
        "method": "Windows GDI memory DC only, 96 DPI, exact captured font name, negative rounded point-to-pixel lfHeight, raw extent plus 2 in each dimension.",
        "cases": results,
        "all_three_bbox_matches": all(x["exact_bbox_match"] for x in results),
        "all_three_exact_font_name_matches": all(x["measurement"]["exact_font_name_match"] for x in results),
        "limitations": [
            "The +2 rule describes observed bbox dimensions; it does not establish padding distribution around glyphs.",
            "Only the six-character caption including literal backticks, regular size 24/14 and Bold size 14 have capture-based validation.",
            "Other fonts, sizes, scripts, multiline text, alignment modes and DPI require their own checks.",
            "An exact GDI face match does not establish per-glyph fallback behavior or Pro runtime rendering identity.",
            "UI size is not a pixel count. The point-like conversion is an empirical model, not a claim of a published Pro specification.",
        ],
        "access": {"memory_dc_and_fonts_only": True, "window_created": False,
                   "clipboard_accessed": False, "project_modified": False, "controller_accessed": False},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("measure")
    one.add_argument("--font-name", required=True)
    one.add_argument("--pro-size", type=int, required=True)
    one.add_argument("--text", required=True)
    check = commands.add_parser("validate")
    check.add_argument("--output", type=Path, default=ROOT / "evidence" / "text-font-metrics.json")
    args = parser.parse_args()
    if args.command == "measure":
        result = measure_text(args.font_name, args.pro_size, args.text)
    else:
        result = validate_captures()
        if args.output.exists():
            raise FileExistsError("Refusing to overwrite existing font evidence")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

"""Pure offline native styling helpers for the remaining StationDemo pages.

No application/clipboard calls, no top-level generation, no project mutation.
"""
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parent
CODEC_ROOT = Path(__file__).resolve().parents[1] / 'pro_native_overview_20261126'
sys.path.insert(0, str(CODEC_ROOT))
from native_text_payload import encode as text_encode
from native_text_metrics import measure_text

PALETTE = {'bg': '#F0F3F6', 'card': '#FFFFFF', 'header': '#173348', 'ink': '#233747',
           'muted': '#607786', 'border': '#D9E2E8', 'blue': '#236E9F',
           'green': '#287D60', 'red': '#B64B45', 'amber': '#A56A20',
           'light': '#F4F8FB', 'input': '#F7FAFC'}
RECT_DECL = b'\xff\xff\x01\x00\x0b\x00CDrawObject'
REF = b'\x01\x80'
RECT_PATH = CODEC_ROOT / 'samples/rect_border_neutral_03.bin'
RECT_HASH = '72620451f77675bac9449f97db4c1865b717e48add2b05de6a52407728a83399'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def rectangle(name, x, y, width, height, fill, border=None):
    return {'id': name, 'bbox': [x, y, x + width - 1, y + height - 1],
            'fill': fill, 'border': border or fill}


def text(name, value, x, y, size=12, color=None, bold=False):
    return {'id': name, 'text': value, 'x': x, 'y': y, 'pro_size': size,
            'color': color or PALETTE['ink'], 'font_name': '微软雅黑 Bold' if bold else '微软雅黑'}


def fitted_text(name, value, bounds, preferred=14, minimum=8, color=None, bold=False, align='left'):
    l, t, r, b = bounds
    font = '微软雅黑 Bold' if bold else '微软雅黑'
    for size in range(preferred, minimum - 1, -1):
        metric = measure_text(font, size, value)
        w, h = metric['bbox_size']['width'], metric['bbox_size']['height']
        if w <= r - l + 1 and h <= b - t + 1:
            x = l if align == 'left' else r - w + 1 if align == 'right' else l + (r - l + 1 - w) // 2
            y = t + (b - t + 1 - h) // 2
            return text(name, value, x, y, size, color, bold)
    raise ValueError(f'Text does not fit requested box: {name} {value!r} {bounds}')


def shell(number, title, width=1024, height=600, footer=True):
    rects = [rectangle('canvas', 0, 0, width, height, PALETTE['bg']),
             rectangle('header', 0, 0, width, 64, PALETTE['header']),
             rectangle('header_accent', 24, 18, 4, 28, '#48B89D')]
    texts = [text('page_title', title, 40, 13, 20, '#FFFFFF', True),
             fitted_text('page_identity', f'StationDemo  /  {number:03}', [max(540, width-250), 19, width-24, 46], 12, color='#BBD0DC', align='right')]
    if footer:
        rects += [rectangle('footer', 0, height - 72, width, 72, '#FFFFFF'),
                  rectangle('footer_rule', 16, height - 73, width - 32, 2, PALETTE['border'])]
    return rects, texts


def encode_rectangles(items, token, canvas):
    data = RECT_PATH.read_bytes()
    assert len(data) == 310 and digest(data) == RECT_HASH and data[103:120] == RECT_DECL
    assert 1 <= len(items) <= 64
    w, h = canvas
    head = bytearray(data[:103])
    struct.pack_into('<I', head, 2, token)
    struct.pack_into('<H', head, 101, len(items))
    bounds = [min(i['bbox'][0] for i in items), min(i['bbox'][1] for i in items),
              max(i['bbox'][2] for i in items), max(i['bbox'][3] for i in items)]
    struct.pack_into('<4i', head, 24, *bounds)
    bodies = []
    allowed = set(range(31,47)) | set(range(48,51)) | set(range(52,55))
    for item in items:
        l,t,r,b = item['bbox']
        assert 0 <= l < r < w <= 1024 and 0 <= t < b < h <= 600
        body = bytearray(data[120:])
        struct.pack_into('<4i',body,31,l,t,r,b)
        body[48:51] = bytes.fromhex(item['fill'][1:])
        body[52:55] = bytes.fromhex(item['border'][1:])
        assert all(a == b or offset in allowed for offset,(a,b) in enumerate(zip(data[120:],body)))
        assert list(struct.unpack_from('<4i',body,31)) == item['bbox']
        bodies.append(bytes(body))
    return bytes(head) + b''.join((RECT_DECL if i==0 else REF) + body for i,body in enumerate(bodies))

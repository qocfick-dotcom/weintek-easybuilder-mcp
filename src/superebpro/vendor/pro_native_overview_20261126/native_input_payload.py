"""Restricted native 0x1D input codec from controlled captures 13-15.

Only fixed 80x40 translation and four-digit Local HMI LW addresses are edited.
All native format, input, font, limits and auxiliary coordinates are retained.
This module accesses only local files; it does not access clipboard or UI.
"""
import hashlib
import json
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parent
DECL = b'\xff\xff\x01\x00\x0b\x00CPartObject'
REF = b'\x01\x80'
BODY_LEN = 941
CAPTURES = {
    'numeric_input_lw1200_13.bin': 'fbfbe27e7c614676de3cb358bbc0e07c8d65c5efd20cea5066a36a6c6533d38c',
    'numeric_input_moved_14.bin': 'ee285793f80132c3bcdf50537b74a5002e15fe15350de80ee1156b9a82ffa5eb',
    'numeric_input_lw1202_15.bin': '5d1ad72d29de0f14154afb7534956273a2a86459ee500c99c3fe8c7e58aeb5ac',
}
SOURCE_NAME = 'numeric_input_lw1202_15.bin'

def require(condition, message):
    if not condition:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def load_capture(name):
    path = ROOT / 'samples' / name
    data = path.read_bytes()
    meta = json.loads(path.with_suffix('.bin.json').read_text(encoding='utf-8-sig'))
    require(len(data) == meta['bytes'] == 1061, 'Input capture length changed')
    require(sha(data) == meta['sha256'] == CAPTURES[name], 'Input capture hash changed')
    require(data[103:120] == DECL and data[120] == 0x1d, 'Unexpected input class/subtype')
    require(struct.unpack_from('<H', data, 101)[0] == 1, 'Expected one captured input')
    require(data[24:40] == data[611:627], 'Input header/body bounds mismatch')
    require(data[226:230] == b'\xff\xfe\xff\x04', 'Unexpected input address CString')
    require(data[674:686] == b'\xff\xfe\xff\x04' + '####'.encode('utf-16le'), 'Unexpected input placeholder')
    require(data[686:700] == b'\xff\xfe\xff\x05' + 'Arial'.encode('utf-16le'), 'Unexpected input font')
    require(data[700] == 16 and data[709:712] == b'\x00\x00\x00', 'Unexpected input appearance')
    for offset in (731, 775, 805):
        require(struct.unpack_from('<2i', data, offset) == (301, 167), 'Auxiliary coordinates changed')
    return data

def parse_body(body):
    require(len(body) == BODY_LEN and body[0] == 0x1d, 'Unsupported input body')
    require(body[106:110] == b'\xff\xfe\xff\x04', 'Unexpected input address layout')
    return dict(address=body[110:118].decode('utf-16le'),
                bbox=list(struct.unpack_from('<4i', body, 491)),
                anchor=list(struct.unpack_from('<2i', body, 581)))

def encode(items, token):
    source = load_capture(SOURCE_NAME)
    original = source[120:]
    require(1 <= len(items) <= 16 and type(token) is int and 0 <= token <= 0xffffffff, 'Invalid batch header')
    allowed = set(range(110, 118)) | set(range(491, 507)) | set(range(581, 589))
    bodies, manifest = [], []
    for item in items:
        address, x, y = item['address'], item['x'], item['y']
        require(isinstance(address, str) and len(address) == 4 and all('0' <= c <= '9' for c in address), 'Four ASCII address digits required')
        require(type(x) is int and type(y) is int and 0 <= x <= 944 and 0 <= y <= 560, 'Input outside canvas')
        bbox, anchor = [x, y, x+79, y+39], [x+15, y+7]
        body = bytearray(original)
        body[110:118] = address.encode('utf-16le')
        struct.pack_into('<4i', body, 491, *bbox)
        struct.pack_into('<2i', body, 581, *anchor)
        require(all(a == b or i in allowed for i, (a, b) in enumerate(zip(original, body))), 'Unexpected input-body mutation')
        require(parse_body(body) == dict(address=address, bbox=bbox, anchor=anchor), 'Input readback mismatch')
        bodies.append(body)
        manifest.append(dict(**item, bbox=bbox, anchor=anchor, body_bytes=len(body),
                             device='Local HMI', read_write_address='LW'+address,
                             native_properties='retained_from_capture_15', auxiliary_coordinates='unchanged'))
    union = [min(o['bbox'][0] for o in manifest), min(o['bbox'][1] for o in manifest),
             max(o['bbox'][2] for o in manifest), max(o['bbox'][3] for o in manifest)]
    header = bytearray(source[:103])
    struct.pack_into('<I', header, 2, token)
    struct.pack_into('<H', header, 101, len(items))
    struct.pack_into('<4i', header, 24, *union)
    out = bytearray(header)
    for i, body in enumerate(bodies):
        out.extend(DECL if i == 0 else REF)
        out.extend(body)
    cursor = 103
    for i, item in enumerate(manifest):
        marker = DECL if i == 0 else REF
        require(out[cursor:cursor+len(marker)] == marker, 'Invalid class reference')
        cursor += len(marker)
        require(parse_body(out[cursor:cursor+BODY_LEN]) == {k:item[k] for k in ('address', 'bbox', 'anchor')}, 'Batch readback mismatch')
        cursor += BODY_LEN
    require(cursor == len(out), 'Unparsed input package bytes')
    return bytes(out), manifest

def verify_captured_round_trips():
    checks = []
    for name in CAPTURES:
        data = load_capture(name)
        parsed = parse_body(data[120:])
        item = dict(address=parsed['address'], x=parsed['bbox'][0], y=parsed['bbox'][1])
        rebuilt, _ = encode([item], struct.unpack_from('<I', data, 2)[0])
        require(rebuilt == data, 'Captured input reconstruction failed: '+name)
        checks.append(dict(sample=name, exact_byte_match=True))
    return checks

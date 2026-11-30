"""Translate the captured 44x24 native numeric display and edit its LW address.

All appearance, format and alignment bytes come unchanged from capture 16.
This codec does not access UI or clipboard.
"""
import json
import struct
from native_numeric_payload import ROOT, DECL, REF, BODY_LEN, require, sha, parse_body

SOURCE_NAME = 'numeric_step_small_16.bin'
SOURCE_SHA = '73634e76a8681ef2efd177a56ec98782c757a2eeb56472bcd62742bc5a0bbefd'

def load_source():
    p = ROOT/'samples'/SOURCE_NAME
    data = p.read_bytes()
    meta = json.loads(p.with_suffix('.bin.json').read_text(encoding='utf-8-sig'))
    require(len(data) == meta['bytes'] == 966 and sha(data) == meta['sha256'] == SOURCE_SHA, 'Step source changed')
    require(data[103:120] == DECL and data[120] == 0x1e, 'Unexpected step class/subtype')
    require(struct.unpack_from('<H', data, 101)[0] == 1, 'Expected one source object')
    require(data[24:40] == data[612:628], 'Step header/body bbox mismatch')
    require(data[675:687] == b'\xff\xfe\xff\x04'+'####'.encode('utf-16le'), 'Unexpected placeholder')
    require(data[687:709] == b'\xff\xfe\xff\x09'+'微软雅黑 Bold'.encode('utf-16le'), 'Unexpected font')
    require(parse_body(data[120:]) == dict(address='1220', bbox=[198,415,241,438],
                pro_size=11, anchor=[199,417], color='#213344'), 'Unexpected source properties')
    return data

def encode(items, token):
    source = load_source()
    original = source[120:]
    require(1 <= len(items) <= 32 and type(token) is int and 0 <= token <= 0xffffffff, 'Invalid step batch header')
    allowed = set(range(110,118)) | set(range(492,508)) | set(range(590,598))
    bodies, manifest = [], []
    for item in items:
        address, x, y = item['address'], item['x'], item['y']
        require(isinstance(address,str) and len(address)==4 and all('0'<=c<='9' for c in address), 'Four ASCII digits required')
        require(type(x) is int and type(y) is int and 0<=x<=980 and 0<=y<=576, 'Step outside canvas')
        bbox, anchor = [x,y,x+43,y+23], [x+1,y+2]
        body = bytearray(original)
        body[110:118] = address.encode('utf-16le')
        struct.pack_into('<4i', body, 492, *bbox)
        struct.pack_into('<2i', body, 590, *anchor)
        require(all(a==b or i in allowed for i,(a,b) in enumerate(zip(original,body))), 'Unexpected step-body mutation')
        parsed = parse_body(body)
        require(parsed == dict(address=address, bbox=bbox, pro_size=11, anchor=anchor, color='#213344'), 'Step readback mismatch')
        bodies.append(body)
        manifest.append(dict(**item, bbox=bbox, anchor=anchor, pro_size=11, color='#213344',
                             font_name='微软雅黑 Bold', read_address='LW'+address,
                             device='Local HMI', body_bytes=BODY_LEN, native_properties='preserved_from_capture_16'))
    union = [min(o['bbox'][0] for o in manifest), min(o['bbox'][1] for o in manifest),
             max(o['bbox'][2] for o in manifest), max(o['bbox'][3] for o in manifest)]
    header = bytearray(source[:103])
    struct.pack_into('<I', header, 2, token)
    struct.pack_into('<H', header, 101, len(items))
    struct.pack_into('<4i', header, 24, *union)
    out = bytearray(header)
    for i,body in enumerate(bodies):
        out.extend(DECL if i==0 else REF)
        out.extend(body)
    cursor = 103
    for i,item in enumerate(manifest):
        marker = DECL if i==0 else REF
        require(out[cursor:cursor+len(marker)] == marker, 'Invalid step class reference')
        cursor += len(marker)
        require(parse_body(out[cursor:cursor+BODY_LEN]) == {k:item[k] for k in ('address','bbox','pro_size','anchor','color')}, 'Batch step readback mismatch')
        cursor += BODY_LEN
    require(cursor==len(out), 'Unparsed step package bytes')
    return bytes(out), manifest

def verify_source_round_trip():
    data = load_source()
    result,_ = encode([dict(address='1220',x=198,y=415)], struct.unpack_from('<I',data,2)[0])
    require(result==data, 'Step source exact reconstruction failed')
    return dict(sample=SOURCE_NAME, exact_byte_match=True)

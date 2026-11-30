"""Restricted native FunctionKey codec calibrated against UI captures.

Only basic-window navigation / previous-window and release phase are decoded.
Unknown configuration is preserved. Newly generated objects require runtime QA.
"""
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / 'pro_native_overview_20261126'))
from native_wordlamp_variant_payload import _cstring, _read_string
from native_text_metrics import measure_text

def load(name):
    path = ROOT / (name + '.bin')
    data = path.read_bytes()
    meta = json.loads(path.with_suffix('.bin.json').read_text(encoding='utf-8-sig'))
    assert hashlib.sha256(data).hexdigest() == meta['sha256']
    assert len(data) == 996 and data[120] == 0x21
    return data

def calibrate():
    base = load('functionkey_to12')
    expected = {
        'functionkey_to13': {387: 13},
        'functionkey_to13_release': {387: 13, 334: 1},
        'functionkey_previous_release': {387: 13, 334: 1, 385: 1},
    }
    for name, changes in expected.items():
        candidate = bytearray(base)
        for pos, value in changes.items(): candidate[pos] = value
        assert candidate[6:] == load(name)[6:]
    a = bytearray(load('functionkey_previous_release'))
    for pos in (24,28,32,36,428,432,436,440,512,516,548,552):
        struct.pack_into('<i', a, pos, struct.unpack_from('<i', a, pos)[0]+1)
    assert a[6:] == load('functionkey_moved')[6:]
    return {'exact_calibrations': 4}

def make(item):
    base = load('functionkey_to12')
    p = bytearray(base[120:491])
    x,y,w,h = (item[k] for k in ('x','y','width','height'))
    assert 0 <= x < x+w <= 1024 and 0 <= y < y+h <= 600
    target = item.get('target', 12)
    assert target in (10,12,13)
    p[214] = int(item.get('on_release', True))
    p[265] = int(item.get('previous', False))
    struct.pack_into('<H',p,267,target)
    struct.pack_into('<4i',p,308,x,y,x+w-1,y+h-1)
    cursor = 491
    records = bytearray()
    font,size = '微软雅黑',11
    text = item['text']
    metrics = measure_text(font,size,text)
    tw,th = metrics['bbox_size']['width'], metrics['bbox_size']['height']
    for _ in range(2):
        _,cursor = _read_string(base,cursor)
        _,end = _read_string(base,cursor)
        tail = bytearray(base[end:end+16])
        tail[0] = size
        struct.pack_into('<2i',tail,1,x+max(0,(w-tw)//2),y+max(0,(h-th)//2))
        tail[9:12] = bytes.fromhex(item.get('color','#213344')[1:])
        records += _cstring(text)+_cstring(font)+tail
        cursor=end+16
    return bytes(p+records+base[cursor:])

def encode(items, token):
    calibrate()
    header = bytearray(load('functionkey_to12')[:103])
    struct.pack_into('<I',header,2,token)
    bbox = [min(i['x'] for i in items),min(i['y'] for i in items),
            max(i['x']+i['width']-1 for i in items),max(i['y']+i['height']-1 for i in items)]
    struct.pack_into('<4i',header,24,*bbox)
    struct.pack_into('<H',header,101,len(items))
    payload = bytes(header)
    for n,item in enumerate(items):
        payload += (load('functionkey_to12')[103:120] if n==0 else b'\x01\x80')+make(item)
    return payload,dict(bytes=len(payload),sha256=hashlib.sha256(payload).hexdigest(),
        objects=items,eligible_for_replay=True,validation_status='candidate_runtime_pending')

if __name__=='__main__':
    print(calibrate())

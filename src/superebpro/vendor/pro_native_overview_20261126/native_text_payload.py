"""Restricted native CPartObject text codec derived from controlled captures.

Offline construction only; no clipboard, UI, project or controller access.
The codec accepts only the observed single-line Unicode text object format.
"""
from pathlib import Path
import hashlib
import json
import struct

from native_text_metrics import measure_text

ROOT = Path(__file__).resolve().parent
DECL = b'\xff\xff\x01\x00\x0b\x00CPartObject'
REF = b'\x01\x80'
HEADER_LEN = 103
CAPTION_BODY_OFFSET = 354
BBOX_BODY_OFFSET = 291
SOURCE_NAME = 'text_moved_08.bin'
CAPTURES = {
    'text_baseline_24_04.bin': '6ed80e66a4ba1b43c51b4574cfb8c4b5e26daed7b66dcc7a5201010fe359b2cf',
    'text_size14_05.bin': 'fa28d46c5cfadb9719a1e0cbb241d5db4b27694c341ad8916d525d28ee666fd9',
    'text_bold14_06.bin': '203f3c25382a7686f6c45d2c0fe8b14ea3337e6d5ebd5e768b3e57cd9564a2ef',
    'text_gray_bold14_07.bin': '52de4e6b22c3e174651155dda1cc2f992317517d6f9a497a285ff0f7e2f3a7d6',
    'text_moved_08.bin': '2e05316ba9cb1606d9fe009d33980490e2bbe2b50a804fff1ff540cc91de7e17',
}

def require(condition, message):
    if not condition:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def load_capture(name):
    path = ROOT/'samples'/name
    data = path.read_bytes()
    meta = json.loads(path.with_suffix('.bin.json').read_text(encoding='utf-8-sig'))
    require(sha(data)==CAPTURES[name]==meta['sha256'] and len(data)==meta['bytes'], 'Captured evidence changed')
    require(data[103:120]==DECL and struct.unpack_from('<H',data,101)[0]==1, 'Expected a single captured CPartObject')
    return data

def read_cstring(data, offset):
    require(data[offset:offset+3]==b'\xff\xfe\xff', 'Expected short Unicode CString')
    n=data[offset+3]
    require(n<128, 'Only short captured CString subset is supported')
    end=offset+4+2*n
    require(end<=len(data), 'Truncated CString')
    return data[offset+4:end].decode('utf-16le'), end

def cstring(value):
    require(isinstance(value,str) and 1<=len(value)<=120,'Expected 1..120 single-line BMP characters')
    require(all(32<=ord(c)<=0xffff and not 0xd800<=ord(c)<=0xdfff for c in value),'Unsupported character or line break')
    return b'\xff\xfe\xff'+bytes([len(value)])+value.encode('utf-16le')

def parse_body(body):
    text,font_offset=read_cstring(body,CAPTION_BODY_OFFSET)
    font,size_offset=read_cstring(body,font_offset)
    require(len(body)==size_offset+53,'Unexpected text-object suffix length')
    return dict(text=text,font_name=font,pro_size=body[size_offset],
        bbox=list(struct.unpack_from('<4i',body,BBOX_BODY_OFFSET)),
        anchor=list(struct.unpack_from('<2i',body,size_offset+1)),
        color='#'+body[size_offset+9:size_offset+12].hex().upper(),
        font_offset=font_offset,size_offset=size_offset,
        invariant_prefix=body[:BBOX_BODY_OFFSET]+body[BBOX_BODY_OFFSET+16:CAPTION_BODY_OFFSET],
        invariant_suffix=body[size_offset+12:])

def encode(items,token):
    source=load_capture(SOURCE_NAME)
    original=source[120:]
    old=parse_body(original)
    require(1<=len(items)<=128,'Unsupported batch size')
    require(0<=token<=0xffffffff,'Invalid copy token')
    bodies=[]; manifest=[]
    for item in items:
        require(item['font_name'] in ('微软雅黑','微软雅黑 Bold','Segoe UI Symbol'),
                'Use sampled text fonts or the bounded native-symbol candidate')
        if item['font_name'] == 'Segoe UI Symbol':
            require(item['pro_size'] == 12 and item['text'] in tuple('▶■↶◎⌂☰▣▥▲◷↩'),
                    'Symbol candidate is limited to the checked size-12 icon glyphs')
        m=measure_text(item['font_name'],item['pro_size'],item['text'])
        require(m['exact_font_name_match'],'GDI resolved a different font face')
        x,y=item['x'],item['y']
        require(type(x) is int and type(y) is int,'Positions must be integer pixels')
        w,h=m['bbox_size']['width'],m['bbox_size']['height']
        bbox=[x,y,x+w-1,y+h-1]
        require(0<=bbox[0]<bbox[2]<1024 and 0<=bbox[1]<bbox[3]<600,'Text bounds exceed canvas')
        color=item['color']
        require(len(color)==7 and color[0]=='#','Expected #RRGGBB')
        rgb=bytes.fromhex(color[1:]);require(len(rgb)==3,'Invalid RGB')
        prefix=bytearray(original[:CAPTION_BODY_OFFSET])
        struct.pack_into('<4i',prefix,BBOX_BODY_OFFSET,*bbox)
        suffix=bytearray(original[old['size_offset']:])
        suffix[0]=item['pro_size']
        struct.pack_into('<2i',suffix,1,x,y)
        suffix[9:12]=rgb
        body=bytes(prefix)+cstring(item['text'])+cstring(item['font_name'])+bytes(suffix)
        parsed=parse_body(body)
        require(parsed['invariant_prefix']==old['invariant_prefix'],'Unexpected fixed-prefix mutation')
        require(parsed['invariant_suffix']==old['invariant_suffix'],'Unexpected fixed-suffix mutation')
        require(parsed['bbox']==bbox and parsed['anchor']==[x,y],'Text geometry readback failed')
        require(parsed['text']==item['text'] and parsed['font_name']==item['font_name'],'CString readback failed')
        require(parsed['pro_size']==item['pro_size'] and parsed['color']==color.upper(),'Style readback failed')
        bodies.append(body)
        manifest.append(dict(**item,bbox=bbox,anchor=[x,y],body_bytes=len(body),metrics=m))
    union=[min(x['bbox'][0] for x in manifest),min(x['bbox'][1] for x in manifest),
           max(x['bbox'][2] for x in manifest),max(x['bbox'][3] for x in manifest)]
    header=bytearray(source[:HEADER_LEN])
    struct.pack_into('<I',header,2,token)
    struct.pack_into('<H',header,101,len(items))
    struct.pack_into('<4i',header,24,*union)
    result=bytearray(header)
    for i,body in enumerate(bodies):
        result.extend(DECL if i==0 else REF)
        result.extend(body)
    # Independently delimit and parse each emitted variable-length record.
    cursor=HEADER_LEN
    for i,item in enumerate(manifest):
        marker=DECL if i==0 else REF
        require(result[cursor:cursor+len(marker)]==marker,'Wrong class reference')
        cursor+=len(marker)
        _,font_offset=read_cstring(result,cursor+CAPTION_BODY_OFFSET)
        _,size_offset=read_cstring(result,font_offset)
        end=size_offset+53
        readback=parse_body(result[cursor:end])
        require(readback['bbox']==item['bbox'] and readback['text']==item['text'],'Batch readback mismatch')
        cursor=end
    require(cursor==len(result),'Unparsed trailing bytes')
    return bytes(result),manifest

def verify_calibration_round_trips():
    results=[]
    for name in CAPTURES:
        original=load_capture(name)
        p=parse_body(original[120:])
        item=dict(text=p['text'],font_name=p['font_name'],pro_size=p['pro_size'],
                  x=p['bbox'][0],y=p['bbox'][1],color=p['color'])
        generated,_=encode([item],struct.unpack_from('<I',original,2)[0])
        require(generated==original,'Calibration reconstruction failed: '+name)
        results.append(dict(sample=name,exact_byte_match=True))
    return results

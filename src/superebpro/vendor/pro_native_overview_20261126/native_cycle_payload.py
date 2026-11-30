"""Restricted native one-decimal display codec, preserving float capture 17.

Only four-digit LW addresses and translation are changed. Native format bytes,
preview string, font, size, appearance and alignment are retained unchanged.
"""
import json
import struct
from native_numeric_payload import ROOT, DECL, REF, require, sha

SOURCE_NAME = 'numeric_float_one_decimal_17.bin'
SOURCE_SHA = '69d78a2b7a6f2fbab5195ebc72a66a3858dbf3282d12960d658cfe8c0ecbf853'
BODY_LEN = 850

def read_string(data, offset):
    require(data[offset:offset+3] == b'\xff\xfe\xff', 'Expected short Unicode CString')
    count = data[offset+3]
    require(count < 255, 'Long CString unsupported')
    end = offset+4+count*2
    require(end <= len(data), 'Truncated CString')
    return data[offset+4:end].decode('utf-16le'), end

def parse_body(body):
    require(len(body)==BODY_LEN and body[0]==0x1e, 'Unexpected cycle body')
    address, address_end = read_string(body,106)
    preview, font_start = read_string(body,555)
    font, font_end = read_string(body,font_start)
    require(address_end==118 and len(address)==4, 'Unexpected cycle address layout')
    require(preview=='####.#' and font=='微软雅黑 Bold' and font_end==593, 'Unexpected cycle text structure')
    return dict(address=address, bbox=list(struct.unpack_from('<4i',body,492)),
        preview=preview, font=font, pro_size=body[font_end],
        anchor=list(struct.unpack_from('<2i',body,font_end+1)),
        color='#'+body[font_end+9:font_end+12].hex().upper(),
        font_end=font_end, anchor_body_offset=font_end+1)

def load_source():
    path = ROOT/'samples'/SOURCE_NAME
    data = path.read_bytes()
    meta = json.loads(path.with_suffix('.bin.json').read_text(encoding='utf-8-sig'))
    require(len(data)==meta['bytes']==970 and sha(data)==meta['sha256']==SOURCE_SHA, 'Cycle source changed')
    require(data[103:120]==DECL and struct.unpack_from('<H',data,101)[0]==1, 'Expected single native cycle object')
    require(data[24:40]==data[612:628], 'Cycle header/body bounds mismatch')
    expected=dict(address='1280',bbox=[218,435,317,474],preview='####.#',font='微软雅黑 Bold',
        pro_size=20,anchor=[221,436],color='#213344',font_end=593,anchor_body_offset=594)
    require(parse_body(data[120:])==expected, 'Unexpected captured cycle properties')
    return data

def encode(items, token):
    source = load_source()
    original = source[120:]
    base = parse_body(original)
    anchor_offset = base['anchor_body_offset']
    relative = [base['anchor'][i]-base['bbox'][i] for i in (0,1)]
    require(relative==[3,1], 'Unexpected native anchor offset')
    require(1<=len(items)<=16 and type(token) is int and 0<=token<=0xffffffff, 'Invalid cycle batch header')
    allowed=set(range(110,118)) | set(range(492,508)) | set(range(anchor_offset,anchor_offset+8))
    bodies,manifest=[],[]
    for item in items:
        address,x,y=item['address'],item['x'],item['y']
        require(isinstance(address,str) and len(address)==4 and all('0'<=c<='9' for c in address), 'Four ASCII digits required')
        require(type(x) is int and type(y) is int and 0<=x<=924 and 0<=y<=560, 'Cycle outside canvas')
        bbox,anchor=[x,y,x+99,y+39],[x+relative[0],y+relative[1]]
        body=bytearray(original)
        body[110:118]=address.encode('utf-16le')
        struct.pack_into('<4i',body,492,*bbox)
        struct.pack_into('<2i',body,anchor_offset,*anchor)
        require(all(a==b or i in allowed for i,(a,b) in enumerate(zip(original,body))), 'Unexpected cycle-body mutation')
        expected=dict(base,address=address,bbox=bbox,anchor=anchor)
        require(parse_body(body)==expected, 'Cycle readback mismatch')
        bodies.append(body)
        manifest.append(dict(**item,bbox=bbox,anchor=anchor,pro_size=20,color='#213344',font='微软雅黑 Bold',
            preview='####.#',device='Local HMI',read_address='LW'+address,body_bytes=BODY_LEN,
            native_properties='preserved_from_capture_17'))
    union=[min(o['bbox'][0] for o in manifest),min(o['bbox'][1] for o in manifest),
           max(o['bbox'][2] for o in manifest),max(o['bbox'][3] for o in manifest)]
    header=bytearray(source[:103])
    struct.pack_into('<I',header,2,token)
    struct.pack_into('<H',header,101,len(items))
    struct.pack_into('<4i',header,24,*union)
    out=bytearray(header)
    for i,body in enumerate(bodies):
        out.extend(DECL if i==0 else REF)
        out.extend(body)
    cursor=103
    for i,item in enumerate(manifest):
        marker=DECL if i==0 else REF
        require(out[cursor:cursor+len(marker)]==marker, 'Invalid cycle class reference')
        cursor+=len(marker)
        expected=dict(base,address=item['address'],bbox=item['bbox'],anchor=item['anchor'])
        require(parse_body(out[cursor:cursor+BODY_LEN])==expected, 'Cycle batch readback mismatch')
        cursor+=BODY_LEN
    require(cursor==len(out), 'Unparsed cycle package bytes')
    return bytes(out),manifest

def verify_source_round_trip():
    source=load_source()
    rebuilt,_=encode([dict(address='1280',x=218,y=435)],struct.unpack_from('<I',source,2)[0])
    require(rebuilt==source, 'Cycle source exact reconstruction failed')
    return dict(sample=SOURCE_NAME,exact_byte_match=True)

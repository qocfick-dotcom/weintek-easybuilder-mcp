"""Restricted read-only numeric CPartObject codec from four UI captures.

Only fixed 80x40 objects, four-digit Local HMI LW addresses, and the two
captured font sizes are supported. Data type, decimal format and alignment
remain unchanged. No UI, clipboard, project or controller access.
"""
import hashlib
import json
from pathlib import Path
import struct

from native_text_metrics import measure_text

ROOT=Path(__file__).resolve().parent
DECL=b'\xff\xff\x01\x00\x0b\x00CPartObject'
REF=b'\x01\x80'
BODY_LEN=846
CAPTURES={
    'numeric_uint32_lw1000_09.bin':'39e1af5caf7c11020d7946427a5ea07249f340ccd4dc4691cd943193d322314b',
    'numeric_moved_10.bin':'fc07cb344c057dd8e701692fbfc35043e8646cf8ddd518190928c7f84ffb4d6c',
    'numeric_lw1200_11.bin':'dc19423686f7a9369d26f7c3b7ec2246e1d12c1fb3eeefb2784bee5cbe0ba814',
    'numeric_size20_12.bin':'9c5aa55dd7433bdf7e6c0d301fd013e889b60aa4bb4833a004cad03979c89d63',
}
SOURCE_NAME='numeric_size20_12.bin'
ANCHOR_OFFSETS={14:(15,6),20:(5,1)}

def require(condition,message):
    if not condition:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def load_capture(name):
    p=ROOT/'samples'/name;data=p.read_bytes()
    meta=json.loads(p.with_suffix('.bin.json').read_text(encoding='utf-8-sig'))
    require(len(data)==meta['bytes']==966 and sha(data)==meta['sha256']==CAPTURES[name],'Numeric capture changed')
    require(data[103:120]==DECL and data[120]==0x1e,'Unexpected numeric object class/subtype')
    require(struct.unpack_from('<H',data,101)[0]==1,'Expected one source object')
    require(data[24:40]==data[612:628],'Header and body bounds differ')
    require(data[226:230]==b'\xff\xfe\xff\x04','Expected four-digit address CString')
    require(data[675:687]==b'\xff\xfe\xff\x04'+('####').encode('utf-16le'),'Unexpected editor placeholder')
    require(data[687:691]==b'\xff\xfe\xff\x09' and data[691:709].decode('utf-16le')=='微软雅黑 Bold','Unexpected numeric font')
    return data

def parse_body(body):
    require(len(body)==BODY_LEN and body[0]==0x1e,'Unsupported numeric body')
    require(body[106:110]==b'\xff\xfe\xff\x04','Unexpected address layout')
    return dict(address=body[110:118].decode('utf-16le'),bbox=list(struct.unpack_from('<4i',body,492)),
        pro_size=body[589],anchor=list(struct.unpack_from('<2i',body,590)),
        color='#'+body[598:601].hex().upper())

def encode(items,token):
    source=load_capture(SOURCE_NAME);original=source[120:]
    require(1<=len(items)<=64,'Unsupported batch count')
    require(0<=token<=0xffffffff,'Invalid copy token')
    allowed=set(range(110,118)) | set(range(492,508)) | set(range(589,601))
    bodies=[];manifest=[]
    for item in items:
        addr=item['address'];size=item['pro_size'];x=item['x'];y=item['y'];color=item['color']
        require(isinstance(addr,str) and len(addr)==4 and all('0'<=c<='9' for c in addr),'Use four ASCII address digits')
        require(size in ANCHOR_OFFSETS,'Only captured numeric font sizes 14 and 20 are enabled')
        require(type(x) is int and type(y) is int and 0<=x and x+79<1024 and 0<=y and y+39<600,'Out-of-canvas numeric bounds')
        require(color in ('#213344','#315F8A'),'Use baseline or the explicit blue color probe')
        metric=measure_text('微软雅黑 Bold',size,'####')
        w,h=metric['bbox_size']['width'],metric['bbox_size']['height']
        relative=ANCHOR_OFFSETS[size]
        require(relative==((80-w)//2,(40-h)//2),'Font metrics differ from captured placeholder positioning')
        bbox=[x,y,x+79,y+39];anchor=[x+relative[0],y+relative[1]]
        body=bytearray(original)
        body[110:118]=addr.encode('utf-16le')
        struct.pack_into('<4i',body,492,*bbox)
        body[589]=size
        struct.pack_into('<2i',body,590,*anchor)
        body[598:601]=bytes.fromhex(color[1:])
        require(all(a==b or i in allowed for i,(a,b) in enumerate(zip(original,body))),'Unexpected numeric-body mutation')
        readback=parse_body(body)
        require(readback==dict(address=addr,bbox=bbox,pro_size=size,anchor=anchor,color=color),'Numeric readback mismatch')
        bodies.append(body)
        manifest.append(dict(**item,bbox=bbox,anchor=anchor,body_bytes=len(body),
                             font_name='微软雅黑 Bold',editor_placeholder='####',
                             device='Local HMI',read_address='LW'+addr,format_and_alignment='retained_from_source',metrics=metric))
    union=[min(v['bbox'][0] for v in manifest),min(v['bbox'][1] for v in manifest),
           max(v['bbox'][2] for v in manifest),max(v['bbox'][3] for v in manifest)]
    header=bytearray(source[:103])
    struct.pack_into('<I',header,2,token)
    struct.pack_into('<H',header,101,len(items))
    struct.pack_into('<4i',header,24,*union)
    out=bytearray(header)
    for i,body in enumerate(bodies):
        out.extend(DECL if i==0 else REF);out.extend(body)
    cursor=103
    for i,item in enumerate(manifest):
        marker=DECL if i==0 else REF
        require(out[cursor:cursor+len(marker)]==marker,'Bad class reference')
        cursor+=len(marker)
        readback=parse_body(out[cursor:cursor+BODY_LEN])
        require(readback['bbox']==item['bbox'] and readback['address']==item['address'] and readback['color']==item['color'],'Batch readback mismatch')
        cursor+=BODY_LEN
    require(cursor==len(out),'Unparsed trailing bytes')
    return bytes(out),manifest

def verify_captured_round_trips():
    checks=[]
    for name in CAPTURES:
        data=load_capture(name);parsed=parse_body(data[120:])
        item=dict(address=parsed['address'],pro_size=parsed['pro_size'],
                  x=parsed['bbox'][0],y=parsed['bbox'][1],color=parsed['color'])
        rebuilt,_=encode([item],struct.unpack_from('<I',data,2)[0])
        require(rebuilt==data,'Captured numeric reconstruction failed: '+name)
        checks.append(dict(sample=name,exact_byte_match=True))
    return checks

"""Candidate translator for the captured four-state native WordLamp.

The four label anchors follow the shared font-record layout. Their translation
and same-class batching are hypotheses pending a Pro paste/runtime test.
The 512 auxiliary coordinate pairs and all other unknown data are preserved.
"""
import json
import struct
from native_numeric_payload import ROOT, DECL, REF, require, sha
from native_cycle_payload import read_string

SOURCE_NAME='wordlamp_four_modes_18.bin'
SOURCE_SHA='0ec8cd6eb9d9516590e5b5ce328a532b3bfd4d0e922da6c29ffefa9006c71467'
BODY_LEN=5997
CAPTIONS=['未上电','手动','自动待机','自动运行']
SOURCE_COLORS=['#74808A','#AD7D2D','#2D5F8A','#397E63']
SOURCE_RELATIVE_ANCHORS=[[36,3],[42,3],[30,3],[30,3]]

def parse_body(body):
    require(len(body)==BODY_LEN and body[0]==0x18,'Unexpected WordLamp body')
    address,address_end=read_string(body,106)
    require(address_end==118 and len(address)==4,'Unexpected WordLamp address layout')
    bbox=list(struct.unpack_from('<4i',body,353))
    cursor=416
    states=[]
    for i,caption in enumerate(CAPTIONS):
        text,font_start=read_string(body,cursor)
        font,font_end=read_string(body,font_start)
        require(text==caption and font=='微软雅黑' and body[font_end]==9,'Unexpected WordLamp label record')
        states.append(dict(state=i,text=text,font=font,pro_size=body[font_end],
            text_body_offset=cursor,font_end_body_offset=font_end,anchor_body_offset=font_end+1,
            rgb_body_offset=font_end+9,anchor=list(struct.unpack_from('<2i',body,font_end+1)),
            color='#'+body[font_end+9:font_end+12].hex().upper()))
        cursor=font_end+16
    require(cursor==570,'Unexpected WordLamp label sequence length')
    return dict(address=address,bbox=bbox,states=states,unchanged_suffix_start=cursor)

def load_source():
    path=ROOT/'samples'/SOURCE_NAME
    data=path.read_bytes()
    meta=json.loads(path.with_suffix('.bin.json').read_text(encoding='utf-8-sig'))
    require(len(data)==meta['bytes']==6117 and sha(data)==meta['sha256']==SOURCE_SHA,'WordLamp source changed')
    require(data[103:120]==DECL and struct.unpack_from('<H',data,101)[0]==1,'Expected one native WordLamp')
    require(data[24:40]==data[473:489],'WordLamp header/body bbox mismatch')
    parsed=parse_body(data[120:])
    require(parsed['address']=='1300' and parsed['bbox']==[689,212,798,235],'Unexpected source address or bounds')
    require([s['color'] for s in parsed['states']]==SOURCE_COLORS,'Unexpected captured state colors')
    require([[s['anchor'][0]-689,s['anchor'][1]-212] for s in parsed['states']]==SOURCE_RELATIVE_ANCHORS,'Unexpected state anchors')
    require(all(struct.unpack_from('<2i',data,o)==(689,212) for o in range(728,5328,9)),'Auxiliary pair array changed')
    return data

def encode(items,token,normalize_palette=False):
    source=load_source()
    original=source[120:]
    base=parse_body(original)
    require(1<=len(items)<=32 and type(token) is int and 0<=token<=0xffffffff,'Invalid WordLamp batch header')
    allowed=set(range(110,118)) | set(range(353,369))
    for state in base['states']:
        allowed.update(range(state['anchor_body_offset'],state['anchor_body_offset']+8))
    if normalize_palette:
        allowed.update(range(base['states'][2]['rgb_body_offset'],base['states'][2]['rgb_body_offset']+3))
    bodies,manifest=[],[]
    for item in items:
        address,x,y=item['address'],item['x'],item['y']
        require(isinstance(address,str) and len(address)==4 and all('0'<=c<='9' for c in address),'Four ASCII digits required')
        require(type(x) is int and type(y) is int and 0<=x<=914 and 0<=y<=576,'WordLamp outside canvas')
        bbox=[x,y,x+109,y+23]
        dx,dy=x-base['bbox'][0],y-base['bbox'][1]
        body=bytearray(original)
        body[110:118]=address.encode('utf-16le')
        struct.pack_into('<4i',body,353,*bbox)
        for state in base['states']:
            struct.pack_into('<2i',body,state['anchor_body_offset'],state['anchor'][0]+dx,state['anchor'][1]+dy)
        if normalize_palette:
            pos=base['states'][2]['rgb_body_offset']
            body[pos:pos+3]=bytes.fromhex('315F8A')
        require(all(a==b or i in allowed for i,(a,b) in enumerate(zip(original,body))),'Unexpected WordLamp body mutation')
        require(body[570:]==original[570:],'Unknown suffix or auxiliary coordinates changed')
        parsed=parse_body(body)
        require(parsed['address']==address and parsed['bbox']==bbox,'WordLamp readback mismatch')
        for i,state in enumerate(parsed['states']):
            require(state['anchor']==[x+SOURCE_RELATIVE_ANCHORS[i][0],y+SOURCE_RELATIVE_ANCHORS[i][1]],'State anchor mismatch')
            require(state['color']==('#315F8A' if normalize_palette and i==2 else SOURCE_COLORS[i]),'State color mismatch')
        bodies.append(body)
        manifest.append(dict(**item,bbox=bbox,states=parsed['states'],device='Local HMI',read_address='LW'+address,
            body_bytes=BODY_LEN,kind='wordlamp',temporary=False,translation_status='candidate_pending_runtime',
            auxiliary_coordinate_policy='all_512_pairs_retained_unchanged'))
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
        require(out[cursor:cursor+len(marker)]==marker,'Invalid WordLamp class reference')
        cursor+=len(marker)
        parsed=parse_body(out[cursor:cursor+BODY_LEN])
        require(parsed['bbox']==item['bbox'] and parsed['address']==item['address'] and parsed['states']==item['states'],'WordLamp batch parse mismatch')
        cursor+=BODY_LEN
    require(cursor==len(out),'Unparsed WordLamp bytes')
    return bytes(out),manifest

def verify_source_round_trip():
    source=load_source()
    out,_=encode([dict(address='1300',x=689,y=212)],struct.unpack_from('<I',source,2)[0])
    require(out==source,'WordLamp source exact reconstruction failed')
    return dict(sample=SOURCE_NAME,exact_byte_match=True)

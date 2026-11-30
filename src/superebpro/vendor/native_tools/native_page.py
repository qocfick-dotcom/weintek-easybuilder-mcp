"""Captured EBPro page inspection and translation; disk access only.

Mixed CDrawObject/CPartObject archives are split using their MFC class map.
Native +dx,+dy and independent restoration captures establish every translated
coordinate. No address, action, font, format, or permission bytes are changed.
Unsupported structures fail closed and retain their original captures.
"""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct

CLASS_NAMES=('CDrawObject','CPartObject')
DECLS={n:b'\xff\xff\x01\x00'+struct.pack('<H',len(n))+n.encode('ascii') for n in CLASS_NAMES}
PART_TYPES={0x15:'TX',0x17:'BL',0x18:'WL',0x1a:'SW',0x1b:'BL',0x1d:'NI',
            0x1e:'ND',0x1f:'AE',0x20:'AD',0x21:'FK',0x30:'AB',0x47:'CB'}
FONTS=('微软雅黑','宋体','仿宋','黑体','楷体','Arial','Microsoft YaHei','Segoe UI',
       'Tahoma','Times New Roman','Courier','SimSun','SimHei','FangSong')


def sha(data): return hashlib.sha256(data).hexdigest()
def require(ok,message):
    if not ok: raise ValueError(message)
def jload(path): return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def jwrite(path,value): Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
def tokenless(data): return data[:2]+bytes(4)+data[6:]
def union(boxes):
    return [min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)]


def initial_header(data):
    hits=[(data.find(decl),name) for name,decl in DECLS.items() if data.find(decl)>=0]
    require(hits,'No supported object declaration')
    at,name=min(hits)
    require(80<=at<=4096,'Unsupported clipboard header length')
    count=struct.unpack_from('<H',data,at-2)[0]
    require(1<=count<=4096,'Unexpected native object count')
    return at,count,name


def plausible_body(data,start,cls):
    if start+32>len(data): return False
    if cls=='CDrawObject': return 0<=struct.unpack_from('<I',data,start)[0]<=32
    ordinary=data[start+1:start+4]==b'\xff\xfe\xff'
    compact=data[start+2]==0 and data[start+3:start+7]==b'\x06\x00\x04\x00'
    return data[start]<=0x80 and (ordinary or compact)


def split(data):
    """Split only archives satisfying one complete class/object map and count.

    MFC stores a new class as a declaration and adds both class and object IDs
    to its map. Thus a class first used after N objects and C earlier classes
    receives class ID N+C+1. Later objects use UInt16(0x8000|class_id).
    """
    header,count,_=initial_header(data)
    records=[];classes={};offset=header
    for index in range(count):
        declared=next((name for name,decl in DECLS.items() if data.startswith(decl,offset)),None)
        if declared:
            require(declared not in classes.values(),'Duplicate class declaration')
            class_id=index+len(classes)+1
            classes[class_id]=declared
            marker=DECLS[declared];cls=declared
        else:
            ref=struct.unpack_from('<H',data,offset)[0]
            require(ref&0x8000 and (ref&0x7fff) in classes,f'Invalid class reference at {offset}')
            class_id=ref&0x7fff;cls=classes[class_id];marker=data[offset:offset+2]
        start=offset+len(marker)
        require(plausible_body(data,start,cls),f'Unsupported {cls} body at {start}')
        if index==count-1:
            end=len(data)
        else:
            candidates=[]
            # Only the first occurrence of each valid class marker after the
            # current body minimum can be the following top-level object.
            minimum=start+(80 if cls=='CPartObject' else 47)
            for name,decl in DECLS.items():
                pos=data.find(decl,minimum)
                if pos>=0 and plausible_body(data,pos+len(decl),name): candidates.append(pos)
            for cid,name in classes.items():
                tag=struct.pack('<H',0x8000|cid);pos=data.find(tag,minimum)
                while pos>=0:
                    if plausible_body(data,pos+2,name):
                        candidates.append(pos);break
                    pos=data.find(tag,pos+1)
            require(candidates,f'Missing next object after record {index}')
            end=min(candidates)
        require(end>start,f'Empty object {index}')
        body=data[start:end]
        subtype=struct.unpack_from('<I',body)[0] if cls=='CDrawObject' else body[0]
        records.append(dict(index=index,marker_start=offset,start=start,end=end,
                            class_name=cls,class_id=class_id,marker_hex=marker.hex(),
                            subtype=subtype,body=body))
        offset=end
    require(offset==len(data),'Unparsed archive tail')
    rebuilt=data[:header]+b''.join(bytes.fromhex(r['marker_hex'])+r['body'] for r in records)
    require(rebuilt==data,'Exact archive round trip failed')
    return dict(header_bytes=header,count=count,classes=classes,records=records)


def cstring(data,offset):
    require(data[offset:offset+3]==b'\xff\xfe\xff','Expected short Unicode CString')
    count=data[offset+3]
    require(count<255 and offset+4+count*2<=len(data),'Unsupported/truncated CString')
    end=offset+4+count*2
    return data[offset+4:end].decode('utf-16le'),end


def strings(data,compact_utf8=False):
    result=[];cursor=0
    while (at:=data.find(b'\xff\xfe\xff',cursor))>=0:
        cursor=at+3
        try: text,end=cstring(data,at)
        except (ValueError,UnicodeError,IndexError): continue
        if text and all(c.isprintable() or c in '\r\n\t' for c in text):
            result.append(dict(offset=at,end=end,text=text,encoding='short_unicode_cstring'))
        cursor=end
    if compact_utf8:
        # New Qt-style parts use byte-length UInt16 UTF-8 strings. Candidate
        # strings are displayed as evidence; they are not used to rewrite data.
        seen=set()
        for at in range(len(data)-4):
            size=struct.unpack_from('<H',data,at)[0]
            if not 2<=size<=256 or at+2+size>len(data): continue
            raw=data[at+2:at+2+size]
            try: text=raw.decode('utf-8')
            except UnicodeError: continue
            if not all(c.isprintable() for c in text): continue
            if not (any(ord(c)>127 for c in text) or text.startswith(('DB','Siemens','Local','Label')) or re.match(r'[A-Za-z_][A-Za-z0-9_]*\.',text)): continue
            if (at,text) in seen: continue
            seen.add((at,text));result.append(dict(offset=at,end=at+2+size,text=text,encoding='uint16_utf8_candidate'))
    return sorted(result,key=lambda r:r['offset'])


def geometry(a,b,record,delta):
    require(len(a)==len(b),'Translation changed body length')
    dx,dy=delta
    if a==b:
        # A locked decorative part can remain byte-identical during Select All
        # translation. Its frame can be inspected using the observed caption /
        # font layout, but this supplies NO authorization to move its bytes.
        candidates=[];cursor=0
        while (pos:=a.find(b'\xff\xfe\xff',cursor))>=0:
            cursor=pos+3
            try:
                caption,font_start=cstring(a,pos);font,font_end=cstring(a,font_start)
                at=pos-63
                if at<0 or not any(font.startswith(f) for f in FONTS): continue
                box=list(struct.unpack_from('<4i',a,at))
                if -2000<=box[0]<box[2]<=10000 and -2000<=box[1]<box[3]<=10000:
                    candidates.append(dict(offset=at,bbox=box))
            except (ValueError,UnicodeError,IndexError,struct.error): continue
        require(len(candidates)==1,f"Unmoved object {record['index']} has no unique inspectable frame")
        chosen=candidates[0]
        return dict(bbox=chosen['bbox'],bbox_body_offset=chosen['offset'],coordinate_type='i',
                    coordinate_pairs=[],bbox_candidates=candidates,immutable_geometry=True,
                    geometry_contract='Object was byte-identical during native move; frame inspected only, translation prohibited')
    unit=2 if record['class_name']=='CPartObject' and a[1:4]!=b'\xff\xfe\xff' else 4
    code='h' if unit==2 else 'i'
    boxes=[]
    for at in range(len(a)-unit*4+1):
        vals=struct.unpack_from('<4'+code,a,at)
        if not (-2000<=vals[0]<=vals[2]<=10000 and -2000<=vals[1]<=vals[3]<=10000): continue
        if vals[2]-vals[0]>8192 or vals[3]-vals[1]>8192: continue
        moved=struct.unpack_from('<4'+code,b,at)
        if moved==tuple(v+(dx if i%2==0 else dy) for i,v in enumerate(vals)):
            boxes.append(dict(offset=at,bbox=list(vals)))
    if record['class_name']=='CDrawObject':
        boxes=[v for v in boxes if v['offset']==31]
    else:
        # The primary native frame precedes label origins. Reject degenerate
        # repeated anchor pairs, which do not describe a visible object frame.
        boxes=[v for v in boxes if v['bbox'][2]>v['bbox'][0] and v['bbox'][3]>v['bbox'][1]]
    require(boxes,f"No native-translated bbox for record {record['index']}")
    # Actual frame is the first non-degenerate moved rectangle in known parts;
    # later text-bound rectangles remain separately learned coordinates.
    chosen=boxes[0];bbox=chosen['bbox'];at=chosen['offset']
    allow=set(range(at,at+unit*4));pairs=[]
    for pos in range(len(a)-unit*2+1):
        if any(i in allow for i in range(pos,pos+unit*2)) or a[pos:pos+unit*2]==b[pos:pos+unit*2]: continue
        x,y=struct.unpack_from('<2'+code,a,pos);mx,my=struct.unpack_from('<2'+code,b,pos)
        if -2000<=x<=10000 and -2000<=y<=10000 and (mx-x,my-y)==(dx,dy):
            pairs.append(dict(offset=pos,source=[x,y]));allow.update(range(pos,pos+unit*2))
    unknown=[i for i,(x,y) in enumerate(zip(a,b)) if x!=y and i not in allow]
    if unknown:
        return dict(bbox=bbox,bbox_body_offset=at,coordinate_type=code,
                    coordinate_pairs=[],bbox_candidates=boxes,immutable_geometry=True,
                    unexplained_native_move_offsets=unknown,
                    geometry_contract='Native move has unexplained non-coordinate changes; preserve complete source object at original position')
    return dict(bbox=bbox,bbox_body_offset=at,coordinate_type=code,
                coordinate_pairs=pairs,bbox_candidates=boxes,
                geometry_contract='First non-degenerate native-translated frame; all moved bytes covered')


def describe(record,g):
    body=record['body'];compact=record['class_name']=='CPartObject' and body[1:4]!=b'\xff\xfe\xff';ss=strings(body,compact)
    typ=PART_TYPES.get(record['subtype'],f'PART_{record["subtype"]:02X}') if record['class_name']=='CPartObject' else f'DRAW_{record["subtype"]}'
    caption=None;font=None;font_size=None;navigation=None
    if record['class_name']=='CPartObject' and not compact:
        try:
            caption,font_start=cstring(body,g['bbox_body_offset']+63)
            font,font_end=cstring(body,font_start)
            if not any(font.startswith(f) for f in FONTS): caption=font=None
            else: font_size=body[font_end]
        except (ValueError,UnicodeError,IndexError): pass
    if typ=='FK':
        at=g['bbox_body_offset']
        if at>=94:
            navigation=dict(target=struct.unpack_from('<H',body,at-41)[0],
                            operation_byte=body[at-43],on_release=body[at-94],
                            evidence='Relative offsets reproduced across sampled native FunctionKey variants')
    # Project names are not fixed to StationDemo: source pages also contain StationExample
    # references. Preserve full prefix strings so downstream removal audits do
    # not mistake a static caption for an unbound native object.
    prefix_strings=[s for s in ss if s['offset']<g['bbox_body_offset']]
    device_names=[]
    if record['class_name']=='CPartObject' and not compact:
        try:
            _,after_name=cstring(body,1);pos=after_name+12
            for _ in range(3):
                device,pos=cstring(body,pos)
                if device and device!='Local HMI': device_names.append(device)
        except (ValueError,UnicodeError,IndexError): pass
    bindings=list(dict.fromkeys([s['text'] for s in ss if
        re.match(r'^OP\d+\.',s['text']) or '.Blocks.' in s['text'] or
        s['text'].startswith(('DB','Siemens')) or s['text'] in device_names]+device_names))
    return dict(type=typ,name=caption or typ,text=caption,font=font,font_size=font_size,
                strings=ss,prefix_strings=prefix_strings,device_names=list(dict.fromkeys(device_names)),
                bindings=bindings,binding_scan_version=2,navigation=navigation,
                navigation_target=navigation['target'] if navigation else None,
                static_text_candidate=typ=='TX',**g)


def analyze(source,moved,restored,delta=(1,1)):
    source,moved,restored=map(Path,(source,moved,restored))
    a,b,c=source.read_bytes(),moved.read_bytes(),restored.read_bytes()
    require(source.resolve()!=restored.resolve(),'Independent restoration capture required')
    restoration_equal=tokenless(a)==tokenless(c)
    require(len(a)==len(b),'Whole-page native translation changed archive size')
    sa,sb=split(a),split(b)
    require(sa['header_bytes']==sb['header_bytes'] and sa['count']==sb['count'],'Native archive header structure changed')
    hb=sa['header_bytes'];allowed_header=set(range(2,6))|set(range(24,40))
    require(all(x==y or i in allowed_header for i,(x,y) in enumerate(zip(a[:hb],b[:hb]))),'Unexpected native header changes')
    dx,dy=delta
    require(dx and dy,'Both delta axes must be nonzero')
    header_box=list(struct.unpack_from('<4i',a,24))
    require(list(struct.unpack_from('<4i',b,24))==[v+(dx if i%2==0 else dy) for i,v in enumerate(header_box)],'Header translation mismatch')
    counters=Counter();objects=[]
    for ra,rb in zip(sa['records'],sb['records']):
        require(all(ra[k]==rb[k] for k in ('start','end','class_name','subtype','marker_hex')),'Native record structure changed')
        g=geometry(ra['body'],rb['body'],ra,delta)
        restored_body=c[ra['start']:ra['end']]
        if ra['body']!=restored_body:
            g.update(immutable_geometry=True,coordinate_pairs=[],
                restoration_changed_offsets=[i for i,(x,y) in enumerate(zip(ra['body'],restored_body)) if x!=y],
                geometry_contract='Restoration changed this object outside token; preserve complete source object at original position')
        d=describe(ra,g)
        identity=f"{d['type']}_{counters[d['type']]}";counters[d['type']]+=1
        objects.append(dict(id=identity,index=ra['index'],class_name=ra['class_name'],subtype=ra['subtype'],
            start=ra['start'],end=ra['end'],marker_hex=ra['marker_hex'],body_bytes=len(ra['body']),body_sha256=sha(ra['body']),**d))
    require(union([o['bbox'] for o in objects])==header_box,'Inferred object frames do not match page union')
    report=dict(schema='ebpro.native_page_evidence.v1',source=str(source.resolve()),source_sha256=sha(a),
        moved=str(moved.resolve()),moved_sha256=sha(b),restored=str(restored.resolve()),restored_sha256=sha(c),
        bytes=len(a),header_bytes=hb,count=len(objects),selection_bbox=header_box,objects=objects,
        classes=sa['classes'],native_translation=list(delta),restoration_verified=restoration_equal,
        geometry_proven=True,binding_scan_version=2,scope='Native move evidence, not online behavior verification')
    # Exact reconstruction checks exercise both serialization and learned fields.
    no_op,_=build(report,dict(objects=[dict(id=o['id']) for o in objects],enforce_canvas=False))
    require(no_op==a,'No-op whole archive reconstruction failed')
    translated,_=build(report,dict(objects=[dict(id=o['id'],x=o['bbox'][0]+(0 if o.get('immutable_geometry') else dx),y=o['bbox'][1]+(0 if o.get('immutable_geometry') else dy)) for o in objects],enforce_canvas=False))
    exact_shift=tokenless(translated)==tokenless(b)
    immutable=[o for o in objects if o.get('immutable_geometry')]
    if not immutable: require(exact_shift,'Native moved whole archive reconstruction failed')
    moved_check=split(translated)
    for obj,emitted,observed in zip(objects,moved_check['records'],sb['records']):
        if not obj.get('immutable_geometry'):
            require(emitted['body']==observed['body'],f"Movable object {obj['id']} failed exact native shift reconstruction")
    report['exact_no_op_reconstruction']=True;report['exact_native_shift_reconstruction']=exact_shift
    report['movable_objects_exact_native_shift_reconstruction']=True
    report['immutable_object_ids']=[o['id'] for o in immutable]
    return report


def build(evidence,layout):
    require(evidence.get('geometry_proven') is True,'Native A/B/A evidence required')
    source=Path(evidence['source']).read_bytes()
    require(sha(source)==evidence['source_sha256'],'Source changed')
    by_id={o['id']:o for o in evidence['objects']};requests=layout['objects']
    require(requests and len({r['id'] for r in requests})==len(requests),'Object IDs must be unique')
    records=[];out_objects=[];classes={};class_count=0
    canvas=layout.get('canvas',[1024,600]);width,height=(canvas['width'],canvas['height']) if isinstance(canvas,dict) else canvas
    for index,r in enumerate(requests):
        o=by_id[r['id']];a=source[o['start']:o['end']]
        require(sha(a)==o['body_sha256'],'Object body changed')
        x,y=r.get('x',o['bbox'][0]),r.get('y',o['bbox'][1]);dx,dy=x-o['bbox'][0],y-o['bbox'][1]
        require(not o.get('immutable_geometry') or (dx,dy)==(0,0),f"Unmoved/locked object {r['id']} cannot be translated")
        box=[v+(dx if i%2==0 else dy) for i,v in enumerate(o['bbox'])]
        if layout.get('enforce_canvas',True):
            require(0<=box[0]<=box[2]<width and 0<=box[1]<=box[3]<height,f"Out of canvas: {r['id']} {box}")
        code=o['coordinate_type'];unit=struct.calcsize('<'+code);at=o['bbox_body_offset'];b=bytearray(a)
        struct.pack_into('<4'+code,b,at,*box);allow=set(range(at,at+unit*4))
        for p in o['coordinate_pairs']:
            at=p['offset'];px,py=p['source'];struct.pack_into('<2'+code,b,at,px+dx,py+dy);allow.update(range(at,at+unit*2))
        require(all(v==w or i in allow for i,(v,w) in enumerate(zip(a,b))),'Mutation outside native-move fields')
        cls=o['class_name']
        if cls not in classes:
            classes[cls]=index+class_count+1;class_count+=1;marker=DECLS[cls]
        else: marker=struct.pack('<H',0x8000|classes[cls])
        records.append(marker+bytes(b))
        invariant=bytes(v for i,v in enumerate(a) if i not in allow)
        out_objects.append(dict(id=o['id'],class_name=cls,subtype=o['subtype'],bbox=box,translation=[dx,dy],body_bytes=len(b),
            source_body_sha256=sha(a),result_body_sha256=sha(b),preserved_non_coordinate_bytes=len(invariant),preserved_non_coordinate_sha256=sha(invariant)))
    header=bytearray(source[:evidence['header_bytes']]);struct.pack_into('<H',header,len(header)-2,len(records));struct.pack_into('<4i',header,24,*union([o['bbox'] for o in out_objects]))
    if 'token' in layout: struct.pack_into('<I',header,2,layout['token'])
    data=bytes(header)+b''.join(records);check=split(data)
    require(check['count']==len(records),'Generated object count mismatch')
    metadata=dict(format='EBClipboardObject',bytes=len(data),sha256=sha(data),eligible_for_replay=True,
        validation_status='native_geometry_proven_runtime_pending',objects=out_objects,object_count=len(records),source_sha256=sha(source),
        omitted_source_ids=[k for k in by_id if k not in {r['id'] for r in requests}],
        scope='Only native-move-proven coordinates and archive class/object map changed; all object business bytes retained')
    if b'CCharDouble' in source:
        # Embedded MFC objects consume IDs in the same archive map as the
        # top-level controls. Rebuild those type references after selection.
        from native_mfc import remap
        data,metadata=remap(data,metadata,evidence)
    return data,metadata


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('analyze');a.add_argument('--source',type=Path,required=True);a.add_argument('--moved',type=Path,required=True);a.add_argument('--restored',type=Path,required=True);a.add_argument('--output',type=Path,required=True);a.add_argument('--delta',nargs=2,type=int,default=[1,1])
    b=sub.add_parser('build');b.add_argument('--inventory',type=Path,required=True);b.add_argument('--layout',type=Path,required=True);b.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    if args.command=='analyze':
        result=analyze(args.source,args.moved,args.restored,args.delta);jwrite(args.output,result)
        print(json.dumps(dict(inventory=str(args.output),objects=result['count'],classes=result['classes'],exact_native_shift_reconstruction=result['exact_native_shift_reconstruction'],immutable_object_ids=result['immutable_object_ids']),ensure_ascii=False))
    else:
        result,meta=build(jload(args.inventory),jload(args.layout));require(not args.output.exists(),'Refusing to overwrite output archive')
        args.output.write_bytes(result);jwrite(args.output.with_suffix('.bin.json'),meta)
        print(json.dumps(dict(output=str(args.output),objects=meta['object_count'],bytes=len(result)),ensure_ascii=False))


if __name__=='__main__': main()

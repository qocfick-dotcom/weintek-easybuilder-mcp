"""Proven MFC CCharDouble array map reconstruction, without UI access.

MFC allocates IDs for classes AND every serialized object, including objects
inside a CPartObject. Removing an earlier top-level object therefore changes
the class references in a later CCharDouble array. Numeric values are opaque
payloads retained byte for byte; only archive type tags are reconstructed.
Unknown nested classes or reused-object pointers fail closed.
"""
from pathlib import Path
import re
import struct
import native_page as n

CHAR_NAME='CCharDouble'
CHAR_DECL=b'\xff\xff\x01\x00\x0b\x00CCharDouble'


def declarations(data):
    result=[]
    for match in re.finditer(b'\xff\xff\x01\x00',data):
        at=match.start()
        if at+6>len(data): continue
        length=struct.unpack_from('<H',data,at+4)[0]
        name=data[at+6:at+6+length]
        if 2<=length<=64 and len(name)==length and name.startswith(b'C') and all(32<=x<127 for x in name):
            result.append(dict(offset=at,name=name.decode('ascii'),bytes=6+length))
    return result


def arrays(body,class_id):
    """Find complete UInt16-count CObArrays of length-prefixed numeric text."""
    tag=struct.pack('<H',0x8000|class_id)
    starts=set(m.start() for marker in (CHAR_DECL,tag) for m in re.finditer(re.escape(marker),body))
    result=[];covered=set()
    for at in sorted(starts):
        if at in covered or at<2: continue
        count=struct.unpack_from('<H',body,at-2)[0]
        if not 1<=count<=4096: continue
        cursor=at;items=[]
        try:
            for index in range(count):
                marker=CHAR_DECL if body.startswith(CHAR_DECL,cursor) else tag
                if body[cursor:cursor+len(marker)]!=marker: raise ValueError('Unexpected array type tag')
                value_at=cursor+len(marker)
                length=struct.unpack_from('<I',body,value_at)[0]
                if not 1<=length<=128: raise ValueError('Unexpected numeric string length')
                end=value_at+4+length;raw=body[value_at+4:end]
                if len(raw)!=length or not re.fullmatch(rb'[-+0-9.eE]+',raw): raise ValueError('Unexpected numeric string value')
                items.append(dict(offset=cursor,marker=marker,raw_payload=body[value_at:end],value=raw.decode('ascii'),end=end))
                cursor=end
        except (ValueError,struct.error): continue
        result.append(dict(start=at-2,end=cursor,count=count,items=items))
        covered.update(i['offset'] for i in items)
    actual_decls={m.start() for m in re.finditer(re.escape(CHAR_DECL),body)}
    n.require(actual_decls<=covered,'Unparsed CCharDouble declaration')
    # A plausible class reference outside complete arrays is not rewritten.
    for at in starts-covered:
        if body.startswith(CHAR_DECL,at): raise ValueError('Unparsed nested class')
        if at+6<=len(body):
            length=struct.unpack_from('<I',body,at+2)[0]
            if 1<=length<=128 and re.fullmatch(rb'[-+0-9.eE]+',body[at+6:at+6+length]):
                raise ValueError(f'Unparsed plausible CCharDouble reference at {at}')
    return result


def analyze(data):
    archive=n.split(data);map_next=1;classes={};rows=[]
    unknown=[d for d in declarations(data) if d['name'] not in (*n.CLASS_NAMES,CHAR_NAME)]
    n.require(not unknown,f'Unsupported nested MFC classes: {unknown}')
    for record in archive['records']:
        name=record['class_name']
        marker=bytes.fromhex(record['marker_hex'])
        if name not in classes:
            n.require(marker==n.DECLS[name],'Missing top-level declaration')
            classes[name]=map_next;map_next+=1
        else:
            n.require(marker==struct.pack('<H',0x8000|classes[name]),'Top-level class map mismatch')
        object_id=map_next;map_next+=1
        if CHAR_DECL in record['body']:
            n.require(CHAR_NAME not in classes,'Repeated nested class declaration')
            nested_cid=map_next
        else: nested_cid=classes.get(CHAR_NAME)
        found=arrays(record['body'],nested_cid) if nested_cid else []
        for array in found:
            for item in array['items']:
                if item['marker']==CHAR_DECL:
                    n.require(CHAR_NAME not in classes,'Repeated CCharDouble declaration')
                    classes[CHAR_NAME]=map_next;map_next+=1
                    n.require(classes[CHAR_NAME]==nested_cid,'Nested class allocation mismatch')
                else: n.require(CHAR_NAME in classes,'Nested class referenced before declaration')
                map_next+=1
        rows.append(dict(record=record,object_id=object_id,arrays=found))
    return dict(archive=archive,classes=classes,next_map_id=map_next,records=rows)


def remap(data,meta,inventory):
    """Remap selected/reordered original objects, preserving all value bytes."""
    source=Path(inventory['source']).read_bytes()
    n.require(n.sha(source)==inventory['source_sha256'],'Source SHA changed')
    original=analyze(source);current=n.split(data)
    n.require(len(current['records'])==len(meta['objects']),'Metadata count mismatch')
    source_by_id={o['id']:o for o in inventory['objects']}
    map_next=1;classes={};chunks=[];proof=[];new_meta=[]
    for record,item in zip(current['records'],meta['objects']):
        oid=item['id'];source_obj=source_by_id[oid];old=original['records'][source_obj['index']]
        name=record['class_name']
        if name not in classes:
            classes[name]=map_next;map_next+=1;marker=n.DECLS[name]
        else: marker=struct.pack('<H',0x8000|classes[name])
        target_object_id=map_next;map_next+=1
        body=record['body'];pieces=[];cursor=0;edits=[];array_values=[];references=[]
        for array in old['arrays']:
            # Typography follows these arrays; translated geometry does not
            # alter their offsets or contents in the currently proven codec.
            a,b=array['start'],array['end']
            source_array=old['record']['body'][a:b]
            normalized=bytearray(body[a:b])
            for entry in array['items']:
                offset=entry['offset']-a;length=len(entry['marker'])
                actual=bytes(normalized[offset:offset+length])
                if length==2:
                    n.require(len(actual)==2 and struct.unpack('<H',actual)[0]&0x8000,f'Invalid nested class tag: {oid}')
                else:n.require(actual==CHAR_DECL,f'Changed nested class declaration: {oid}')
                normalized[offset:offset+length]=entry['marker']
            n.require(bytes(normalized)==source_array,f'Nested values changed: {oid}')
            pieces.append(body[cursor:a+2]);values=[]
            for entry in array['items']:
                if CHAR_NAME not in classes:
                    classes[CHAR_NAME]=map_next;map_next+=1;new_tag=CHAR_DECL
                else:new_tag=struct.pack('<H',0x8000|classes[CHAR_NAME])
                new_offset=sum(len(piece) for piece in pieces)
                map_next+=1;pieces.append(new_tag+entry['raw_payload']);values.append(entry['value'])
                references.append(dict(source_body_offset=entry['offset'],target_body_offset=new_offset,
                    source_tag=entry['marker'].hex(),target_tag=new_tag.hex(),
                    payload_sha256=n.sha(entry['raw_payload']),value=entry['value']))
                input_tag=body[entry['offset']:entry['offset']+len(entry['marker'])]
                if new_tag!=input_tag:
                    edits.append(dict(body_offset=entry['offset'],before=input_tag.hex(),after=new_tag.hex(),class_name=CHAR_NAME))
            array_values.append(values);cursor=b
        pieces.append(body[cursor:]);changed=b''.join(pieces)
        chunks.append(marker+changed)
        new_meta.append(dict(item,body_bytes=len(changed),result_body_sha256=n.sha(changed)))
        if old['arrays']:
            proof.append(dict(id=oid,source_index=source_obj['index'],array_counts=[a['count'] for a in old['arrays']],
                values=array_values,all_numeric_payload_bytes_exact=True,all_bytes_outside_type_tags_exact=True,
                source_class_id=original['classes'][CHAR_NAME],target_class_id=classes[CHAR_NAME],
                source_top_object_map_id=old['object_id'],target_top_object_map_id=target_object_id,
                source_preceding_map_entries=old['object_id']-1,target_preceding_map_entries=target_object_id-1,
                source_class_preceding_map_entries=original['classes'][CHAR_NAME]-1,
                target_class_preceding_map_entries=classes[CHAR_NAME]-1,
                declaration_source_body_offsets=[ref['source_body_offset'] for ref in references if ref['source_tag']==CHAR_DECL.hex()],
                declaration_target_body_offsets=[ref['target_body_offset'] for ref in references if ref['target_tag']==CHAR_DECL.hex()],
                references=references,
                before_sha256=n.sha(body),after_sha256=n.sha(changed),edits=edits))
    result=data[:current['header_bytes']]+b''.join(chunks)
    # Full parsing checks every class reference against true object counts.
    validated=analyze(result)
    n.require(validated['classes']==classes,'Emitted MFC map failed independent parse')
    return result,dict(meta,sha256=n.sha(result),bytes=len(result),objects=new_meta,
        mfc_parent_sha256=n.sha(data),mfc_source_sha256=n.sha(source),mfc_reconstruction=proof,
        mfc_classes=classes,validation_status='native_mfc_map_reconstructed_runtime_pending')


def run_page(page):
    root=Path(__file__).resolve().parents[1]
    inv=n.jload(root/f'inventory/{page}.json');plan=n.jload(root/f'plans/window_{page}.json')
    outputs=[]
    for filename in plan['install_files']:
        if filename.startswith(f'{page:03}_') and ('_dynamic' in filename or '_keyboard' in filename) and not filename.endswith('_mfc.bin'):
            path=root/'generated'/filename;data=path.read_bytes();meta=n.jload(path.with_suffix('.bin.json'))
            repaired,outmeta=remap(data,meta,inv)
            if repaired!=data:
                target=path.with_stem(path.stem+'_mfc');target.write_bytes(repaired);n.jwrite(target.with_suffix('.bin.json'),outmeta)
                outputs.append(dict(source=filename,output=target.name,bytes_changed=sum(a!=b for a,b in zip(data,repaired)),length_changed=len(repaired)-len(data),sha256=n.sha(repaired)))
    return dict(window=page,outputs=outputs)


if __name__=='__main__':
    import sys,json
    for arg in sys.argv[1:]:print(json.dumps(run_page(int(arg)),ensure_ascii=False))

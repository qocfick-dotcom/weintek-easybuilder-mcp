"""Bounded direct-file editing. No whole-project reserialization after parser failure."""
import importlib.metadata,re,struct
from pathlib import Path
from .core import absolute,read,write,sha,load_native

def backend():
    try:
        versions={name:importlib.metadata.version(name) for name in ('emtp-toolkit','pycryptodome')}
    except importlib.metadata.PackageNotFoundError as exc:
        raise RuntimeError('Direct backend missing; install with install.ps1 -Direct') from exc
    if versions!={'emtp-toolkit':'1.0.0','pycryptodome':'4.6.0'}:raise RuntimeError('Qualified emtp-toolkit 1.0.0 and pycryptodome 4.6.0 required')
    from emtp_toolkit.crypto import unpack_emtp,pack_emtp
    return unpack_emtp,pack_emtp

def unpack(path):
    u,p=backend();source=absolute(path)
    if source.suffix.lower() not in ('.cmtp','.emtp'):raise ValueError('Editable engineering file required')
    data=source.read_bytes();stream,meta=u(data)
    rebuilt=p(stream,format_code=meta['format'],version=meta['version'],format2=meta['format2'])
    if rebuilt!=data:raise ValueError('Container no-op roundtrip is not byte-exact; write disabled')
    return source,data,stream,meta

def inspect(path):
    source,data,stream,meta=unpack(path)
    result=dict(path=str(source),sha256=sha(data),stream_sha256=sha(stream),container=meta,container_roundtrip_exact=True,
        backend='emtp-toolkit 1.0.0',full_parser_supported=False,full_rewrite_allowed=False)
    try:
        from .parser_compat import load
        doc=load(source);serialized=doc.save();after,_=backend()[0](serialized)
        windows=doc.list_windows()
        result.update(full_parser_supported=True,full_parser_roundtrip_exact=after==stream,supported_edit_available=after==stream,
            windows=[dict(id=w.slot_index,title=w.title,objects=len(w.all_objects)) for w in windows],
            object_count=sum(len(w.all_objects) for w in windows))
    except Exception as exc:result['full_parser_error']=str(exc)
    result['editing_scope']='Direct color patch: unique captured static rectangle. For lossless supported projects use project_scan/project_edit; opaque fields remain protected, no arbitrary rewrite.'
    return result

def roundtrip(path,output):
    source,data,stream,meta=unpack(path);dst=absolute(output)
    if dst.suffix.lower()!=source.suffix.lower():raise ValueError('Retain project extension')
    dst.parent.mkdir(parents=True,exist_ok=True)
    with dst.open('xb') as f:f.write(backend()[1](stream,format_code=meta['format'],version=meta['version'],format2=meta['format2']))
    result=dict(source=str(source),output=str(dst),source_sha256=sha(data),output_sha256=sha(dst.read_bytes()),byte_exact=True)
    write(dst.with_suffix(dst.suffix+'.direct.json'),result);return result

def color(value):
    if not re.fullmatch(r'#[0-9A-Fa-f]{6}',value):raise ValueError('Expected #RRGGBB')
    return int.from_bytes(bytes.fromhex(value[1:]),'little')

def plan_color(project,native_packet,object_index,fill,border,output):
    source,data,stream,meta=unpack(project);dst=absolute(output)
    if dst.exists():raise FileExistsError(dst)
    # This profile has been qualified with native 190-byte rectangle captures.
    if (meta['format'],meta['format2'],meta['version'])!=(492,492,'6.10.02.284'):
        raise ValueError('Direct rectangle profile requires 6.10.02.284 / format 492,492')
    packet=absolute(native_packet);raw=packet.read_bytes();rows=load_native().split(raw)['records']
    if not 0<=object_index<len(rows):raise ValueError('Object index outside captured packet')
    record=rows[object_index];body=record['body']
    if record['class_name']!='CDrawObject' or len(body)!=190 or body[0]!=4:raise ValueError('Only calibrated native static rectangle supported')
    # seq_index is UInt32 at offset 1 (CBaseObjectData). It differs between a
    # selected clipboard packet and the persisted project. No other byte masked.
    matches=[];at=stream.find(body[5:])
    while at>=0:
        start=at-5
        if start>=0 and stream[start]==body[0]:matches.append(start)
        at=stream.find(body[5:],at+1)
    if len(matches)!=1:raise ValueError(f'Captured rectangle is not unique in project: {len(matches)} matches')
    offset=matches[0];old=stream[offset:offset+190]
    # Qualified persisted objects use a two-byte MFC class reference. The
    # complete class registry cannot be trusted when the full parser fails.
    tag=struct.unpack_from('<H',stream,offset-2)[0] if offset>=2 else 0
    if not 0x8001<=tag<0xFFFF:raise ValueError('Expected native MFC class-reference boundary')
    from emtp_toolkit.objects import CDrawObject
    from emtp_toolkit.carchive import CArchiveReader,CArchiveWriter
    obj=CDrawObject();reader=CArchiveReader(old,archive_version=meta['archive_version']);obj.deserialize_from(reader)
    writer=CArchiveWriter(archive_version=meta['archive_version']);obj.serialize_to(writer)
    if reader.pos!=190 or writer.to_bytes()!=old:raise ValueError('Isolated rectangle codec is not lossless')
    if obj.dyn_flags or obj.base.data_blocks_280 or obj.base.state_count!=1:raise ValueError('Dynamic shape is outside static appearance scope')
    previous=obj.base.state_colors[0]
    obj.base.state_colors[0]=((previous[0]&0xFF000000)|color(fill),(previous[1]&0xFF000000)|color(border))
    writer=CArchiveWriter(archive_version=meta['archive_version']);obj.serialize_to(writer);new=writer.to_bytes()
    allowed=set(range(48,51))|set(range(52,55));changed=[i for i,(a,b) in enumerate(zip(old,new)) if a!=b]
    if len(new)!=190 or not changed or not set(changed)<=allowed:raise ValueError('Change is empty or exceeds color-only profile')
    result=dict(schema='superebpro.direct_color_plan.v1',project=str(source),source_sha256=sha(data),stream_sha256=sha(stream),
        native_packet=str(packet),packet_sha256=sha(raw),object_index=object_index,project_sequence_index=obj.base.seq_index,
        bbox=list(obj.rect),offset=offset,old_hex=old.hex(),new_hex=new.hex(),changed_offsets=changed,fill=fill,border=border,
        scope='Only six RGB bytes in one proven static rectangle; all other decrypted bytes identical',requires_native_validation=True)
    write(dst,result);return dict(result,plan_path=str(dst))

def apply_color(plan_path,output):
    plan=read(absolute(plan_path))
    # Recompute from source evidence, ignoring any supplied raw offsets/hex.
    import tempfile
    with tempfile.TemporaryDirectory(prefix='superebpro-direct-plan-') as temp:
        fresh=plan_color(plan['project'],plan['native_packet'],plan['object_index'],plan['fill'],plan['border'],str(Path(temp)/'plan.json'))
    for key in ('source_sha256','stream_sha256','packet_sha256','offset','old_hex','new_hex','changed_offsets'):
        if fresh[key]!=plan[key]:raise ValueError('Stale or modified plan: '+key)
    source,data,stream,meta=unpack(plan['project']);dst=absolute(output)
    if sha(data)!=fresh['source_sha256'] or sha(stream)!=fresh['stream_sha256']:raise ValueError('Source changed during plan verification')
    if dst.suffix.lower()!=source.suffix.lower():raise ValueError('Retain project extension')
    at=fresh['offset'];new=bytes.fromhex(fresh['new_hex']);changed=stream[:at]+new+stream[at+190:]
    permitted={at+i for i in fresh['changed_offsets']}
    actual={i for i,(a,b) in enumerate(zip(stream,changed)) if a!=b}
    if len(stream)!=len(changed) or actual!=permitted:raise ValueError('Whole-stream invariant failed')
    u,p=backend();packed=p(changed,format_code=meta['format'],version=meta['version'],format2=meta['format2'])
    if u(packed)[0]!=changed:raise ValueError('Encrypted output readback failed')
    dst.parent.mkdir(parents=True,exist_ok=True)
    with dst.open('xb') as f:f.write(packed)
    result=dict(output=str(dst),output_sha256=sha(packed),source_sha256=sha(data),changed_plaintext_bytes=len(actual),
        other_plaintext_bytes_exact=True,full_parser_used=False,compiled=False,runtime_verified=False,plan_path=str(absolute(plan_path)))
    write(dst.with_suffix(dst.suffix+'.direct.json'),result);return result

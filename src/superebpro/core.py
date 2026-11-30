from __future__ import annotations
import hashlib, importlib, json, os, platform, shutil, struct, subprocess, sys, tempfile
from pathlib import Path
from . import __version__

ROOT = Path(__file__).resolve().parent
VENDOR = ROOT / 'vendor'

def sha(data): return hashlib.sha256(data).hexdigest()
def read(path): return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def write(path, value):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_name(p.name+'.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,p)
def absolute(path):
    p=Path(path)
    if not p.is_absolute():raise ValueError('An explicit absolute path is required')
    return p.resolve()
def load_native():
    for sub in ('pro_native_overview_20261126','pro_native_probe_20261126','pro_full_hmi_learning_20261126','native_tools'):
        p=str(VENDOR/sub)
        if p not in sys.path:sys.path.insert(0,p)
    return importlib.import_module('native_page')

def capabilities(): return read(ROOT/'catalog.json')

def doctor():
    import importlib.metadata as md
    deps={}
    for name in ('mcp','Pillow','pywin32','pywinauto','psutil','comtypes'):
        try:deps[name]=md.version(name)
        except md.PackageNotFoundError:deps[name]=None
    candidates=[os.environ.get('EBPRO_EXE',''),r'C:\EBpro\EasyBuilder Pro.exe',r'D:\EBpro\EasyBuilder Pro.exe']
    exe=next((Path(p) for p in candidates if p and Path(p).is_file()),None)
    evidence=read(VENDOR/'pro_uia_learning_20261127/official_help_command_evidence.json')
    exe_sha=sha(exe.read_bytes()) if exe else None
    manifest=read(VENDOR/'manifest.json');bad=[]
    optional={}
    for name in ('emtp-toolkit','pycryptodome'):
        try:optional[name]=md.version(name)
        except md.PackageNotFoundError:optional[name]=None
    for row in manifest['files']:
        p=VENDOR/row['path']
        if not p.is_file() or sha(p.read_bytes())!=row['sha256']:bad.append(row['path'])
    return dict(version=__version__,python=sys.version,platform=platform.platform(),dependencies=deps,
        direct_backend=dict(dependencies=optional,ready=optional=={'emtp-toolkit':'1.0.0','pycryptodome':'4.6.0'},scope='Lossless compatible project parsing, explicit template generation and supported edits; unknown fields preserved'),
        executable=str(exe) if exe else None,executable_sha256=exe_sha,
        supported_ui_version=exe_sha==evidence['executable']['sha256'],
        vendor_files=len(manifest['files']),vendor_integrity_errors=bad,
        offline_ready=os.name=='nt' and not bad,ui_ready=os.name=='nt' and all(deps.values()) and exe_sha==evidence['executable']['sha256'],
        note='Read-only environment check; no project, clipboard or controller access.')

def project_inspect(path):
    p=absolute(path);data=p.read_bytes()
    if p.suffix.lower() not in ('.cmtp','.emtp'):raise ValueError('Expected editable .cmtp/.emtp')
    result=dict(path=str(p),bytes=len(data),sha256=sha(data),scope='container_header_only',
        objects_parsed=False,note='No decryption or full-project parser is claimed. Use native capture for objects.')
    if len(data)>=12 and data[4:7]==b'\xff\xfe\xff':
        end=8+2*data[7]
        if end+4<=len(data):
            result.update(format=struct.unpack_from('<I',data)[0],version=data[8:end].decode('utf-16le'),format2=struct.unpack_from('<I',data,end)[0])
    return result

def workspace_create(source, destination):
    src=absolute(source);dst=absolute(destination)
    if dst.exists():raise FileExistsError('Workspace destination must not exist')
    info=project_inspect(str(src));dst.mkdir(parents=True)
    for name in ('source','spec','build','work','evidence','delivery'):(dst/name).mkdir()
    backup=dst/'source'/src.name;work=dst/'work'/src.name
    shutil.copy2(src,backup);shutil.copy2(src,work)
    result=dict(schema='superebpro.workspace.v1',source=info,backup=str(backup),project=str(work))
    write(dst/'workspace.json',result);return result

def native_inspect(path):
    p=absolute(path);data=p.read_bytes();n=load_native();parts=n.split(data)
    rows=[]
    for i,r in enumerate(parts['records']):
        rows.append(dict(index=i,class_name=r['class_name'],subtype=r.get('subtype'),body_sha256=sha(r['body']),body_bytes=len(r['body'])))
    return dict(path=str(p),sha256=sha(data),bytes=len(data),count=parts['count'],bbox=list(struct.unpack_from('<4i',data,24)),objects=rows,
        scope='Native clipboard structure; hashes do not decode all addresses/actions.')

def native_compare(before, after):
    n=load_native();a=absolute(before).read_bytes();b=absolute(after).read_bytes();aa=n.split(a);bb=n.split(b)
    differences=[]
    for i in range(max(len(aa['records']),len(bb['records']))):
        x=aa['records'][i] if i<len(aa['records']) else None;y=bb['records'][i] if i<len(bb['records']) else None
        if x is None or y is None or (x['class_name'],x['body'])!=(y['class_name'],y['body']):differences.append(i)
    return dict(exact_equal=a==b,copy_token_only_equal=n.tokenless(a)==n.tokenless(b),
        ordered_object_bodies_equal=not differences,changed_objects=differences,before_count=aa['count'],after_count=bb['count'],
        business_equivalence='not_proven' if differences else 'all_ordered_object_bodies_exact',
        note='No broad volatility masks or heuristic business-byte exemptions.')

ENCODERS={k:f'native_{k}_payload' for k in ('text','numeric','input','step','cycle','button','functionkey')}

def _build(spec_path, output):
    n=load_native();spec=read(absolute(spec_path));dst=absolute(output)
    if dst.exists():raise FileExistsError('Build output must be a new directory')
    canvas=spec.get('canvas',[1024,600])
    if canvas!=[1024,600]:raise ValueError('v0.1 codecs are qualified for 1024x600 only')
    batches=spec['batches']
    if not 1<=len(batches)<=128:raise ValueError('Expected 1..128 batches')
    prepared=[]
    for index,batch in enumerate(batches):
        kind=batch['type'];items=batch['items'];token=27113000+index
        if kind=='rectangle':
            import native_rectangles as rect
            payload=rect.encode_rectangles(items,token,canvas);objects=items
        elif kind in ENCODERS:
            codec=importlib.import_module(ENCODERS[kind]);payload,objects=codec.encode(items,token)
        else:raise ValueError(f'Unsupported encoder: {kind}')
        parts=n.split(payload);box=list(struct.unpack_from('<4i',payload,24))
        if not (0<=box[0]<box[2]<1024 and 0<=box[1]<box[3]<600):raise ValueError('Batch exceeds canvas')
        prepared.append((f'{index:03}_{kind}.bin',payload,dict(type=kind,objects=objects,bytes=len(payload),sha256=sha(payload),
            count=parts['count'],bbox=box,eligible_for_replay=True,validation_status='offline_generated_pending_native_validation')))
    dst.mkdir(parents=True)
    rows=[]
    for name,payload,meta in prepared:
        (dst/name).write_bytes(payload);write(dst/(name+'.json'),meta)
        rows.append(dict(file=name,sha256=sha(payload),objects=meta['count'],type=meta['type']))
    result=dict(schema='superebpro.build.v1',canvas=canvas,source_spec_sha256=sha(absolute(spec_path).read_bytes()),packages=rows,
        native_validated=False,compiled=False,live_plc_verified=False)
    write(dst/'build.json',result);return dict(result,directory=str(dst))

def worker(action, args, timeout=120):
    proc=subprocess.run([sys.executable,'-m','superebpro.worker',action],input=json.dumps(args),capture_output=True,text=True,encoding='utf-8',timeout=timeout)
    if proc.returncode:raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or f'Worker failed {proc.returncode}')
    return json.loads(proc.stdout)

def native_build(spec_path, output): return worker('build',dict(spec_path=spec_path,output=output))

def native_relayout(inventory, layout, output):
    n=load_native();inv=read(absolute(inventory));plan=read(absolute(layout));dst=absolute(output)
    if dst.exists() or dst.with_suffix(dst.suffix+'.json').exists():raise FileExistsError(dst)
    data,meta=n.build(inv,plan);dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(data)
    write(dst.with_suffix(dst.suffix+'.json'),meta);return native_inspect(str(dst))

def _style(inventory,layout,output):
    n=load_native();inv=read(absolute(inventory));plan=read(absolute(layout));dst=absolute(output)
    if dst.exists() or dst.with_suffix(dst.suffix+'.json').exists():raise FileExistsError(dst)
    if {o['id'] for o in plan['objects']}!={o['id'] for o in inv['objects']}:raise ValueError('Style operation must retain every original object')
    data,meta=n.build(inv,plan);parts=n.split(data);source={o['id']:o for o in inv['objects']}
    from style_fk_states import restyle,restyle_tx
    chunks=[];audits=[]
    for record,item in zip(parts['records'],meta['objects']):
        body=record['body'];obj=source[item['id']];style=plan.get('styles',{}).get(item['id'])
        proof=dict(id=item['id'],operation='unchanged_after_proven_translation')
        if style:
            if obj['type'] not in ('FK','TX'):raise ValueError('Only calibrated FK/TX typography styles are supported')
            fn=restyle if obj['type']=='FK' else restyle_tx
            body,p=fn(body,item['bbox'],obj['bbox_body_offset'],font=style.get('font','微软雅黑'),preferred=style.get('size',14),color=style.get('color','#23343A'))
            proof.update(p)
        item.update(body_bytes=len(body),result_body_sha256=sha(body));audits.append(proof)
        chunks.append(bytes.fromhex(record['marker_hex'])+body)
    result=data[:parts['header_bytes']]+b''.join(chunks);n.split(result)
    meta.update(bytes=len(result),sha256=sha(result),style_audit=audits)
    dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(result);write(dst.with_suffix(dst.suffix+'.json'),meta)
    return dict(path=str(dst),sha256=sha(result),objects=len(audits),original_controls_retained=True,native_readback_pending=True)

def native_style(inventory,layout,output):return worker('style',dict(inventory=inventory,layout=layout,output=output))

def native_learn_geometry(source,moved,restored,output,dx=1,dy=1):
    n=load_native();out=absolute(output)
    if out.exists():raise FileExistsError(out)
    report=n.analyze(absolute(source),absolute(moved),absolute(restored),delta=(dx,dy));write(out,report)
    return dict(path=str(out),objects=len(report['objects']),geometry_proven=report.get('geometry_proven'))

def deliver(project,evidence_dir,output):
    p=absolute(project);ev=absolute(evidence_dir);dst=absolute(output)
    if dst.exists() or dst.is_relative_to(ev):raise ValueError('Delivery must be new and outside evidence')
    dst.mkdir(parents=True);shutil.copy2(p,dst/p.name)
    compiled=p.with_suffix('.cxob')
    if compiled.exists():shutil.copy2(compiled,dst/compiled.name)
    shutil.copytree(ev,dst/'evidence')
    files=[dict(path=str(f.relative_to(dst)),bytes=f.stat().st_size,sha256=sha(f.read_bytes())) for f in dst.rglob('*') if f.is_file()]
    result=dict(schema='superebpro.delivery.v1',files=files,verification='See evidence; existence of compiled file is not a compile pass.')
    write(dst/'manifest.json',result)
    import html
    from urllib.parse import quote
    links=''.join('<li><a href="'+quote(row['path'].replace('\\','/'))+'">'+html.escape(row['path'])+'</a> · '+str(row['bytes'])+' bytes</li>' for row in files)
    images=''.join('<figure><img loading="lazy" src="'+quote(row['path'].replace('\\','/'))+'"><figcaption>'+html.escape(row['path'])+'</figcaption></figure>' for row in files if row['path'].lower().endswith('.png'))
    (dst/'REPORT.html').write_text('<!doctype html><meta charset="utf-8"><title>SuperEBPro 交付报告</title><style>body{font:16px "Microsoft YaHei",sans-serif;margin:40px;color:#23343a;background:#edf0f1}img{max-width:100%}figure{background:white;padding:20px}li{margin:8px}</style><h1>'+html.escape(p.stem)+'</h1><p>工程及证据交付。编译产物存在不等于验证通过；请查看 evidence 中的当前记录。</p><h2>文件</h2><ul>'+links+'</ul><h2>画面与验证截图</h2>'+images,encoding='utf-8')
    return dict(directory=str(dst),files=len(files),report=str(dst/'REPORT.html'))

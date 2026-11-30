"""Serialized, version-bound native UI operations. Called in isolated workers."""
import ctypes,json,os,re,shutil,struct,subprocess,sys,time
from pathlib import Path
from .core import VENDOR,absolute,read,write,sha,load_native,native_inspect

def modules():
    sys.path.insert(0,str(VENDOR/'pro_uia_learning_20261127'))
    import adapter,native_fields
    return adapter,native_fields

def list_projects():
    ad,_=modules()
    return [w for w in ad.top_windows() if w['cls']=='EasyBuilderPro']

def wait_compiler(dialog,timeout=240):
    # EBPro temporarily removes/recreates controls while rebuilding fonts.
    from pywinauto.findwindows import ElementNotFoundError
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        try:
            if dialog.child_window(auto_id='1297',control_type='Button').is_enabled():return
        except ElementNotFoundError:pass
        time.sleep(.5)
    raise TimeoutError('Compiler did not return to idle')

def bound(project,verify_path=True):
    ad,nf=modules();p=absolute(project)
    if not p.is_file():raise FileNotFoundError(p)
    a=ad.Adapter(str(p));exe=Path(ad.psutil.Process(a.pid).exe())
    expected=read(VENDOR/'pro_uia_learning_20261127/official_help_command_evidence.json')['executable']['sha256']
    if sha(exe.read_bytes())!=expected:raise RuntimeError('EBPro executable differs from qualified version; UI writes are unavailable')
    if a.dialogs():raise RuntimeError('Resolve existing modal dialog before this operation')
    if verify_path:
        a.restore()
        ad.wg.PostMessage(a.hwnd,ad.wc.WM_COMMAND,33365,0);d=a.wait_dialog('编译',15)
        dialog=ad.Desktop(backend='uia').window(handle=d)
        found=dialog.child_window(auto_id='1224',control_type='Text').window_text()
        if Path(found).resolve()!=p:
            nf.click_button(d,a.pid,1);raise RuntimeError(f'Open project path differs: {found}')
        wait_compiler(dialog)
        nf.click_button(d,a.pid,1);a.wait_closed(d,10)
    return a,ad,nf

def active(a,window):
    ad,_=modules()
    if not re.search(r'\['+str(window)+r'\s*-',ad.wg.GetWindowText(a.hwnd)):
        raise RuntimeError(f'Window {window} must be the active editor window; no guessed ribbon coordinates')

def copy(a,select_all=False):
    ad,_=modules();import win32clipboard as cb
    if select_all:ad.wg.PostMessage(a.hwnd,ad.wc.WM_COMMAND,26220,0);time.sleep(.15)
    seq=cb.GetClipboardSequenceNumber();a.observed_command('复制');deadline=time.monotonic()+3
    while cb.GetClipboardSequenceNumber()==seq:
        if time.monotonic()>deadline:return None
        time.sleep(.04)
    for attempt in range(30):
        try:cb.OpenClipboard();break
        except Exception:
            if attempt==29:raise
            time.sleep(.03)
    try:return cb.GetClipboardData(cb.RegisterClipboardFormat('EBClipboardObject'))
    finally:cb.CloseClipboard()

def replay(data):
    import win32clipboard as cb
    for attempt in range(30):
        try:cb.OpenClipboard();break
        except Exception:
            if attempt==29:raise
            time.sleep(.03)
    try:cb.EmptyClipboard();cb.SetClipboardData(cb.RegisterClipboardFormat('EBClipboardObject'),data)
    finally:cb.CloseClipboard()

def capture(project,output,window):
    dst=absolute(output)
    if dst.exists():raise FileExistsError(dst)
    a,ad,nf=bound(project);active(a,window);dst.mkdir(parents=True)
    a.restore();a.screenshot(str(dst/'editor.png'))
    data=copy(a,True)
    result=dict(project=str(absolute(project)),window=window,pid=a.pid,empty=data is None,clipboard_changed=True)
    if data:(dst/'page.bin').write_bytes(data);result['native']=native_inspect(str(dst/'page.bin'))
    write(dst/'capture.json',result);return result

def activate(project,window):
    a,ad,nf=bound(project);rows=ad.children(a.hwnd,2,500)
    mdi=next(r['hwnd'] for r in rows if r['cls']=='MDIClient')
    hits=[r['hwnd'] for r in rows if r.get('parent')==mdi and r['title'].startswith(str(window)+' - ')]
    if len(hits)!=1:raise RuntimeError('Requested window must already be open as an editor tab')
    nf._Win32().post(mdi,a.pid,0x222,hits[0],0);time.sleep(.3);active(a,window)
    return dict(window=window,pid=a.pid)

def plan_apply(project,build_dir,output,window,mode='append'):
    if mode not in ('append','replace'):raise ValueError('mode must be append or replace')
    p=absolute(project);build=absolute(build_dir);dst=absolute(output)
    if dst.exists():raise FileExistsError(dst)
    manifest=read(build/'build.json');packages=[]
    for row in manifest['packages']:
        file=(build/row['file']).resolve()
        if file.parent!=build:raise ValueError('Package escapes build directory')
        data=file.read_bytes()
        if sha(data)!=row['sha256']:raise ValueError('Build package hash differs')
        native_inspect(str(file));packages.append(dict(path=str(file),sha256=sha(data)))
    a,ad,nf=bound(str(p));active(a,window);before=copy(a,True)
    dst.mkdir(parents=True);shutil.copy2(p,dst/'project_before.cmtp')
    if before:(dst/'page_before.bin').write_bytes(before)
    result=dict(schema='superebpro.apply_plan.v1',project=str(p),project_sha256=sha(p.read_bytes()),window=window,mode=mode,
        before_sha256=sha(load_native().tokenless(before)) if before else None,packages=packages,status='planned',
        note='Review this concrete plan before apply. No objects edited; clipboard selection changed.')
    write(dst/'plan.json',result);return dict(result,plan_path=str(dst/'plan.json'))

def apply(plan_path):
    file=absolute(plan_path);plan=read(file);journal=file.parent/'apply.json'
    if journal.exists():raise RuntimeError('An apply journal already exists. Inspect it before retrying; no automatic replay.')
    p=absolute(plan['project'])
    if sha(p.read_bytes())!=plan['project_sha256']:raise RuntimeError('Project changed since planning')
    n=load_native();packets=[]
    for item in plan['packages']:
        data=Path(item['path']).read_bytes()
        if sha(data)!=item['sha256']:raise RuntimeError('Package changed since planning')
        n.split(data);packets.append(data)
    a,ad,nf=bound(str(p));active(a,plan['window']);before=copy(a,True)
    if (sha(n.tokenless(before)) if before else None)!=plan['before_sha256']:raise RuntimeError('Active window changed since planning')
    log=dict(state='applying',plan_sha256=sha(file.read_bytes()),applied=[],pid=a.pid)
    write(journal,log)
    try:
        if plan['mode']=='replace' and before:a.observed_command('删除');time.sleep(.2)
        for index,data in enumerate(packets):
            active(a,plan['window']);replay(data);a.observed_command('粘贴');time.sleep(.5)
            if a.dialogs():raise RuntimeError('Unexpected paste dialog')
            actual=copy(a)
            if actual is None:raise RuntimeError('Pasted selection not copied')
            want=struct.unpack_from('<4i',data,24);got=struct.unpack_from('<4i',actual,24)
            if (want[2]-want[0],want[3]-want[1])!=(got[2]-got[0],got[3]-got[1]):raise RuntimeError('Native size changed')
            dx,dy=want[0]-got[0],want[1]-got[1]
            if abs(dx)>60 or abs(dy)>60:raise RuntimeError('Unexpected paste offset')
            h=a.canvas()
            for delta,negative,positive in ((dx,ad.wc.VK_LEFT,ad.wc.VK_RIGHT),(dy,ad.wc.VK_UP,ad.wc.VK_DOWN)):
                for _ in range(abs(delta)):
                    key=negative if delta<0 else positive
                    ad.wg.PostMessage(h,ad.wc.WM_KEYDOWN,key,1);ad.wg.PostMessage(h,ad.wc.WM_KEYUP,key,0xC0000001);time.sleep(.02)
            time.sleep(.15);after=copy(a);(file.parent/f'{index:03}_readback.bin').write_bytes(after)
            aa=n.split(data)['records'];bb=n.split(after)['records']
            if [(x['class_name'],x['body']) for x in aa]!=[(x['class_name'],x['body']) for x in bb]:raise RuntimeError('Object bodies differ; stopped for explicit readback review')
            if struct.unpack_from('<4i',after,24)!=want:raise RuntimeError('Position verification failed')
            log['applied'].append(index);write(journal,log)
        final=copy(a,True);expected=sum(n.split(d)['count'] for d in packets)+(n.split(before)['count'] if before and plan['mode']=='append' else 0)
        if n.split(final)['count']!=expected:raise RuntimeError('Final object count differs')
        (file.parent/'page_after.bin').write_bytes(final)
        ad.wg.PostMessage(a.hwnd,ad.wc.WM_COMMAND,57603,0);time.sleep(1)
        if a.dialogs():raise RuntimeError('Unexpected save dialog')
        log.update(state='saved',objects=expected,project_sha256=sha(p.read_bytes()));write(journal,log);return log
    except Exception as exc:
        log.update(state='needs_review',error=str(exc));write(journal,log);raise

def compile_project(project,output):
    p=absolute(project);dst=absolute(output)
    if dst.exists():raise FileExistsError(dst)
    a,ad,nf=bound(str(p));dst.mkdir(parents=True)
    ad.wg.PostMessage(a.hwnd,ad.wc.WM_COMMAND,33365,0);d=a.wait_dialog('编译',15)
    dialog=ad.Desktop(backend='uia').window(handle=d)
    wait_compiler(dialog)
    compiled=Path(dialog.child_window(auto_id='1232',control_type='Text').window_text()).resolve()
    if compiled.parent!=p.parent or compiled.stem!=p.stem:raise RuntimeError('Compile destination differs')
    nf.set_field(d,a.pid,2477,True);started=time.time();nf.click_button(d,a.pid,1297);time.sleep(2)
    wait_compiler(dialog)
    rows=[dict(type=e.element_info.control_type,name=e.element_info.name,id=e.element_info.automation_id) for e in dialog.descendants()]
    ok=any(x['name']=='0 错误' for x in rows) and compiled.is_file() and compiled.stat().st_mtime>=started-2
    result=dict(ok=ok,project=str(p),project_sha256=sha(p.read_bytes()),compiled=str(compiled),
        compiled_sha256=sha(compiled.read_bytes()) if compiled.exists() else None,full_font=True,rows=rows)
    write(dst/'compile.json',result);nf.click_button(d,a.pid,1);a.wait_closed(d,15)
    if not ok:raise RuntimeError(f'Compilation failed or produced no fresh output; see {dst}')
    return result

def simulate(project):
    a,ad,nf=bound(project)
    if any(p.name().lower()=='cmtviewer.exe' for p in ad.psutil.Process(a.pid).children()):raise RuntimeError('Simulator already exists; inspect it rather than launching a duplicate')
    ad.wg.PostMessage(a.hwnd,ad.wc.WM_COMMAND,25203,0)
    return dict(requested=True,project=project,parent_pid=a.pid,mode='offline',runtime_verified=False)

def simulator_capture(project,output,x=None,y=None):
    # No foreground desktop interaction; scope to the unique Pro-owned offline viewer.
    a,ad,nf=bound(project,False);children=ad.psutil.Process(a.pid).children()
    candidates=[]
    for p in children:
        if p.name().lower()=='cmtviewer.exe':
            candidates += [(p,w) for w in ad.top_windows(p.pid) if w['title']=='cMT Viewer ( Simulation )' and w['visible']]
    if len(candidates)!=1:raise RuntimeError('Unique owned offline cMT simulator required')
    proc,w=candidates[0];h=w['hwnd']
    ad.wg.ShowWindow(h,ad.wc.SW_RESTORE)
    client=ad.wg.GetClientRect(h)
    if x is not None or y is not None:
        if x is None or y is None or not (0<=x<client[2] and 0<=y<client[3]):raise ValueError('Invalid client coordinates')
        lp=ad.wa.MAKELONG(x,y)
        for msg,param in ((ad.wc.WM_MOUSEMOVE,0),(ad.wc.WM_LBUTTONDOWN,ad.wc.MK_LBUTTON),(ad.wc.WM_LBUTTONUP,0)):ad.wg.PostMessage(h,msg,param,lp)
        time.sleep(.8)
    out=absolute(output)
    if out.exists():raise FileExistsError(out)
    from pywinauto.controls.hwndwrapper import HwndWrapper
    ad.wg.ShowWindow(h,ad.wc.SW_RESTORE)
    HwndWrapper(h).set_focus()
    if ad.wp.GetWindowThreadProcessId(ad.wg.GetForegroundWindow())[1]!=proc.pid:raise RuntimeError('Viewer not foreground; screenshot could be occluded')
    out.parent.mkdir(parents=True,exist_ok=True);HwndWrapper(h).capture_as_image().save(out)
    result=dict(image=str(out),sha256=sha(out.read_bytes()),client=list(client),click=[x,y] if x is not None else None,mode='offline_simulation')
    write(out.with_suffix('.json'),result);return result

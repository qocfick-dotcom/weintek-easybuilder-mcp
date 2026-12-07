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

def compile_project(project,output,auto_open=False):
    p=absolute(project);dst=absolute(output)
    if dst.exists():raise FileExistsError(dst)
    if auto_open:open_project(str(p))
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
    # Allow DWM/Qt to repaint after restoring the viewer before screen capture.
    time.sleep(.6)
    if ad.wp.GetWindowThreadProcessId(ad.wg.GetForegroundWindow())[1]!=proc.pid:raise RuntimeError('Viewer not foreground; screenshot could be occluded')
    out.parent.mkdir(parents=True,exist_ok=True);HwndWrapper(h).capture_as_image().save(out)
    result=dict(image=str(out),sha256=sha(out.read_bytes()),client=list(client),click=[x,y] if x is not None else None,mode='offline_simulation')
    write(out.with_suffix('.json'),result);return result


# ---------------------------------------------------------------- 2026-12-02
# Instance management and simulator tours. EBPro must be the pinned, qualified
# executable; only the exact project path is opened or closed.
def _qualified_exe():
    from .core import doctor
    d = doctor()
    if not d.get('executable') or not d.get('supported_ui_version'):
        raise RuntimeError('Qualified EBPro executable not found')
    return d['executable']


def _owner(project):
    p = absolute(project)
    for w in list_projects():
        if f': {p.name} - ' in w['title'] or w['title'].endswith(f': {p.name}'):
            return w
    return None


def open_project(project, timeout=180):
    p = absolute(project)
    if not p.is_file(): raise FileNotFoundError(p)
    if _owner(p) is None:
        exe = _qualified_exe()
        subprocess.Popen([exe, str(p)], cwd=str(Path(exe).parent), close_fds=True, creationflags=getattr(subprocess, 'DETACHED_PROCESS', 0))
        deadline = time.monotonic() + timeout
        while _owner(p) is None:
            if time.monotonic() > deadline: raise TimeoutError(f'EBPro did not open {p.name}')
            time.sleep(2)
        time.sleep(3)
        opened = True
    else:
        opened = False
    # EBPro shows its window before it accepts commands; retry the path check
    deadline = time.monotonic() + 240
    while True:
        try:
            a, ad, nf = bound(str(p)); break          # verifies exact path through the compile dialog
        except RuntimeError as exc:
            if 'did not open' not in str(exc) or time.monotonic() > deadline: raise
            time.sleep(5)
    return dict(project=str(p), pid=a.pid, opened=opened)


def close_project(project, discard_unsaved=False):
    """Explicit destructive close; never assume the editor has no unsaved edits."""
    if discard_unsaved is not True:
        raise ValueError('Closing terminates the editor and may discard unsaved edits; save/verify first and explicitly set discard_unsaved=True')
    p = absolute(project)
    if _owner(p) is None: return dict(project=str(p), closed=False, reason='not open')
    a, ad, nf = bound(str(p))
    proc = ad.psutil.Process(a.pid); kids = proc.children(recursive=True)
    for k in kids + [proc]:
        try: k.terminate()
        except ad.psutil.NoSuchProcess: pass
    ad.psutil.wait_procs(kids + [proc], timeout=20)
    return dict(project=str(p), closed=True, pid=a.pid)


def _viewer(a, ad):
    for c in ad.psutil.Process(a.pid).children():
        if c.name().lower() == 'cmtviewer.exe':
            if any(w['title'] == 'cMT Viewer ( Simulation )' and w['visible'] for w in ad.top_windows(c.pid)): return c
    return None


def simulator_tour(project, output, steps, start=True, settle=90, stop=False, sheet_columns=3, change_threshold=0.003):
    """steps: [{name, click:[x,y]|null, expect_change: bool (default: click given)}].
    Captures every step, flags clicks that did not change the screen (navigation
    dead ends) and writes a contact sheet."""
    from PIL import Image, ImageDraw
    out = absolute(output)
    if out.exists(): raise FileExistsError(out)
    a, ad, nf = bound(str(project), False)
    if start and _viewer(a, ad) is None:
        others = [p for p in ad.psutil.process_iter(['name', 'ppid']) if (p.info['name'] or '').lower() == 'cmtviewer.exe' and p.info['ppid'] != a.pid]
        if others:
            raise RuntimeError('Another offline simulator is running (pid %s); cMT allows one at a time. Close it or its project first.'
                               % ', '.join(str(p.pid) for p in others))
        simulate(project)
    deadline = time.monotonic() + settle
    while _viewer(a, ad) is None:
        if time.monotonic() > deadline: raise TimeoutError('Simulator did not start')
        time.sleep(1)
    time.sleep(8)
    out.mkdir(parents=True); rows = []; prev = None
    for k, st in enumerate(steps):
        name = st['name']; click = st.get('click')
        if not isinstance(name, str) or not name or any(c in name for c in r'\/:*?"<>|'): raise ValueError('Invalid step name')
        r = simulator_capture(project, str(out / f'{k:02d}-{name}.png'), *(click or (None, None)))
        expect = st.get('expect_change', click is not None)
        cur = Image.open(r['image']).convert('L')
        if prev is None: ratio = 1.0
        else:
            from PIL import ImageChops
            diff = ImageChops.difference(prev, cur).point(lambda v: 255 if v > 24 else 0)
            ratio = sum(diff.histogram()[255:]) / (cur.size[0] * cur.size[1])
        changed = ratio > change_threshold   # clocks and blinking lamps stay below the threshold
        rows.append(dict(step=k, name=name, click=click, image=r['image'], changed=changed, changed_ratio=round(ratio, 4),
                         problem='click did not change the screen' if expect and not changed else None))
        prev = cur
    shots = [Image.open(x['image']).convert('RGB') for x in rows]
    W, H = 512, 300; cols = sheet_columns; n = len(shots)
    sheet = Image.new('RGB', (cols * W, ((n + cols - 1) // cols) * (H + 18)), 'white'); d = ImageDraw.Draw(sheet)
    for k, (im, row) in enumerate(zip(shots, rows)):
        x, y = (k % cols) * W, (k // cols) * (H + 18)
        sheet.paste(im.resize((W, H)), (x, y + 18))
        d.text((x + 4, y + 3), f"{k:02d} {row['name']}" + ('  !! ' + row['problem'] if row['problem'] else ''),
               fill='red' if row['problem'] else 'black')
    sheet.save(out / 'contact-sheet.png')
    if stop:
        v = _viewer(a, ad)
        if v: v.terminate()
    result = dict(project=str(project), output=str(out), steps=rows, contact_sheet=str(out / 'contact-sheet.png'),
                  problems=[r for r in rows if r['problem']], mode='offline_simulation')
    write(out / 'tour.json', result); return result


# ---------------------------------------------------------------- JS objects (editor dialog route)
# The JS source is stored encrypted inside the object record, so SuperEBPro does not write it
# offline. This drives EBPro's own "JS 元件的属性" dialog: double-click the existing object on the
# active canvas, replace the source through the clipboard, set position/size by control id, OK, save.
JS_DIALOG = 'JS 元件的属性'
JS_TAB_SOURCE = (88, 52); JS_TAB_PROFILE = (232, 52); JS_EDITOR = (290, 170)
JS_FIELDS = dict(x=1050, y=1052, width=1045, height=1044)
JS_PICKER = '已选择的元件'


def _js_picker_index(names):
    """Only a unique custom object may be chosen; verify its JS dialog afterwards."""
    # EBPro appends the configured read address as a tab-separated column.
    # Keep the CO name strict and still require a unique match.
    matches = [i for i, name in enumerate(names) if re.fullmatch(r'CO_\d+(?:\t:\t[^\r\n]+)?', name)]
    if len(matches) != 1:
        raise RuntimeError(f'Expected one custom object in overlap picker, got {names!r}')
    return matches[0]


def _close_js_picker(ad, nf, pid):
    pickers = [w for w in ad.top_windows(pid) if w['visible'] and w['title'] == JS_PICKER]
    if len(pickers) > 1:
        raise RuntimeError('Multiple overlap pickers; manual review required')
    for w in pickers:
        nf.click_button(w['hwnd'], pid, 2)
        deadline = time.monotonic() + 5
        while ad.wg.IsWindow(w['hwnd']) and ad.wg.IsWindowVisible(w['hwnd']):
            if time.monotonic() > deadline:
                raise TimeoutError('Overlap picker did not close')
            time.sleep(.1)


def _real_click(x, y):
    import win32api, win32con
    win32api.SetCursorPos((x, y))
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0); win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0)


def _keys(*vk):
    import win32api
    for k in vk: win32api.keybd_event(k, 0, 0, 0)
    time.sleep(.05)
    for k in reversed(vk): win32api.keybd_event(k, 0, 2, 0)


def _js_tab(ad, dialog, point):
    """Select a verified native tab without depending on desktop cursor position."""
    tabs = [r for r in ad.children(dialog, 2, 80) if r['control_id'] == 12320 and r['visible']]
    if len(tabs) != 1: raise RuntimeError('JS properties tab control is not unique')
    l, t, _, _ = ad.wg.GetWindowRect(dialog)
    tab = tabs[0]
    xy = ad.wa.MAKELONG(l + point[0] - tab['rect'][0], t + point[1] - tab['rect'][1])
    for msg, param in ((ad.wc.WM_LBUTTONDOWN, ad.wc.MK_LBUTTON), (ad.wc.WM_LBUTTONUP, 0)):
        ad.wg.PostMessage(tab['hwnd'], msg, param, xy)
    time.sleep(.8)


def _js_source_command(ad, dialog, action):
    """Qualified Qt editor context-menu route (6.10.02.284s, 100% desktop DPI).

    Avoid global keystrokes: Qt can retain focus yet ignore injected Ctrl keys.
    The source is always copied back and compared before accepting the dialog.
    """
    points = {'select_all':164, 'copy':90, 'paste':112}
    if action not in points: raise ValueError('Unsupported JS editor command')
    qts = [r for r in ad.children(dialog, 3, 80) if r['cls'] == 'Qt5QWindowIcon' and r['visible']]
    if len(qts) != 1: raise RuntimeError('Visible JS source Qt pane is not unique')
    q = qts[0]; l,t,_,_ = ad.wg.GetWindowRect(dialog)
    xy = ad.wa.MAKELONG(l + JS_EDITOR[0] - q['rect'][0], t + JS_EDITOR[1] - q['rect'][1])
    if action == 'select_all':
        for msg,param in ((ad.wc.WM_LBUTTONDOWN,ad.wc.MK_LBUTTON),(ad.wc.WM_LBUTTONUP,0)):
            ad.wg.PostMessage(q['hwnd'],msg,param,xy)
        time.sleep(.3)
    for msg,param in ((ad.wc.WM_RBUTTONDOWN,ad.wc.MK_RBUTTON),(ad.wc.WM_RBUTTONUP,0)):
        ad.wg.PostMessage(q['hwnd'],msg,param,xy)
    deadline = time.monotonic()+5
    menus = []
    while not menus and time.monotonic()<deadline:
        time.sleep(.1)
        menus = [w for w in ad.top_windows(q['pid']) if w['visible'] and w['cls']=='Qt5QWindowPopupDropShadowSaveBits']
    if len(menus)!=1: raise RuntimeError('Expected one JS source context menu')
    menu=menus[0]; x0,y0,x1,y1=menu['rect']
    if (x1-x0,y1-y0)!=(192,178): raise RuntimeError('JS context menu differs from qualified geometry')
    for msg,param in ((ad.wc.WM_LBUTTONDOWN,ad.wc.MK_LBUTTON),(ad.wc.WM_LBUTTONUP,0)):
        ad.wg.PostMessage(menu['hwnd'],msg,param,ad.wa.MAKELONG(80,points[action]))
    time.sleep(.25)


def js_object_set(project, window, at, source_path, rect=None, save=True):
    """Replace the source (and optionally position/size) of an existing JS object.
    at: [x, y] logical canvas point inside the object; rect: [x, y, width, height]."""
    if not isinstance(at, list) or len(at) != 2 or any(type(v) is not int or v < 0 for v in at):
        raise ValueError('at must be two nonnegative integer canvas coordinates')
    if rect is not None and (not isinstance(rect, list) or len(rect) != 4
                            or any(type(v) is not int or v < 0 for v in rect) or min(rect[2:]) < 1):
        raise ValueError('rect must be [x, y, width, height] with positive dimensions')
    import win32gui, win32api, win32clipboard as cb
    src = absolute(source_path).read_text(encoding='utf-8')
    if not src.strip(): raise ValueError('Empty JS source')
    if len(src.encode('utf-8')) > 100000:
        raise ValueError('Native JS source exceeds the qualified 100000 UTF-8 byte budget')
    # An interrupted previous attempt can leave the non-editing overlap picker open.
    # Close only this known picker, then perform the full bound-path verification.
    owner = _owner(project)
    if owner:
        ad, nf = modules()
        _close_js_picker(ad, nf, owner['pid'])
    a, ad, nf = bound(str(project))
    activate(str(project), window)
    # canvas lookup that tolerates the trailing space EBPro puts in tab titles
    rows = [r for r in ad.children(a.hwnd, 4, 500) if r['cls'].startswith('AfxFrameOrView') and r['visible']]
    if len(rows) != 1: raise RuntimeError('Active canvas not unique')
    a.canvas = lambda: rows[0]['hwnd']
    selected=copy(a,True)
    records=load_native().split(selected)['records'] if selected else []
    if len(records)==1 and records[0]['class_name']=='CPartObject' and records[0]['subtype']==104:
        # A dedicated page has one unambiguous JS object. The official properties
        # command avoids cursor-coordinate status fields disabled by some templates.
        a.observed_command('属性');time.sleep(2)
    else:
        ad.Desktop(backend='win32').window(handle=a.hwnd).set_focus()
        for msg,param in ((ad.wc.WM_KEYDOWN,1),(ad.wc.WM_KEYUP,0xC0000001)):
            ad.wg.PostMessage(a.canvas(),msg,ad.wc.VK_ESCAPE,param)
        time.sleep(.3)
        win32api.SetCursorPos((0, 0))
        a.calibrate(); a.logical_click(int(at[0]), int(at[1]), double=True); time.sleep(2)
    pickers = [w for w in ad.top_windows(a.pid) if w['visible'] and w['title'] == JS_PICKER]
    if pickers:
        if len(pickers) != 1: raise RuntimeError('Multiple overlap pickers')
        picker = pickers[0]['hwnd']
        items = ad.Desktop(backend='win32').window(handle=picker).child_window(control_id=1343).wrapper_object()
        items.select(_js_picker_index(items.item_texts()))
        nf.click_button(picker, a.pid, 3)
        time.sleep(1)
    found = []
    win32gui.EnumWindows(lambda h, _: found.append(h) if win32gui.IsWindowVisible(h) and win32gui.GetWindowText(h) == JS_DIALOG
                         and ad.wp.GetWindowThreadProcessId(h)[1] == a.pid else None, None)
    if len(found) != 1: raise RuntimeError('No JS object at that point (properties dialog did not open)')
    d = found[0]; l, t, _, _ = win32gui.GetWindowRect(d)
    try:
        cb.OpenClipboard(); cb.EmptyClipboard(); cb.SetClipboardText(src, cb.CF_UNICODETEXT); cb.CloseClipboard()
        ad.Desktop(backend='win32').window(handle=d).set_focus(); time.sleep(.4)
        if ad.wg.GetForegroundWindow() != d: raise RuntimeError('JS dialog not foreground; keyboard input would go elsewhere')
        if rect is not None:
            _js_tab(ad, d, JS_TAB_PROFILE)
            for k, v in zip(('x', 'y', 'width', 'height'), rect): nf.set_field(d, a.pid, JS_FIELDS[k], str(int(v)))
        nf.select_tab(d, a.pid, 1); time.sleep(1)
        l, t, _, _ = win32gui.GetWindowRect(d)
        norm = lambda x: x.replace('\r\n', '\n').rstrip()
        got = None
        for attempt in range(3):
            _js_source_command(ad,d,'select_all'); _js_source_command(ad,d,'paste'); time.sleep(max(2, len(src) / 15000))
            # read the editor back: select all, copy, compare with the intended source
            cb.OpenClipboard(); cb.EmptyClipboard(); cb.CloseClipboard()
            _js_source_command(ad,d,'select_all'); _js_source_command(ad,d,'copy'); time.sleep(1)
            cb.OpenClipboard()
            try: got = cb.GetClipboardData(cb.CF_UNICODETEXT)
            except TypeError: got = None
            cb.CloseClipboard()
            if got is not None and norm(got) == norm(src): break
            cb.OpenClipboard(); cb.EmptyClipboard(); cb.SetClipboardText(src, cb.CF_UNICODETEXT); cb.CloseClipboard()
        else:
            raise RuntimeError(f'JS source readback differs after 3 attempts (got {len(got or "")} chars, want {len(src)})')
        ad.Desktop(backend='win32').window(handle=d).set_focus()
        ad.Desktop(backend='win32').window(handle=d).capture_as_image().save(str(absolute(source_path).with_suffix('.editor.png')))
        nf.click_button(d, a.pid, 1); a.wait_closed(d, 60)
        _close_js_picker(ad, nf, a.pid)
    except Exception:
        if win32gui.IsWindow(d): nf.click_button(d, a.pid, 2)
        raise
    before = sha(absolute(project).read_bytes())
    if save:
        ad.wg.PostMessage(a.hwnd, ad.wc.WM_COMMAND, 57603, 0)
        deadline = time.monotonic() + 60
        while sha(absolute(project).read_bytes()) == before:
            if time.monotonic() > deadline: raise TimeoutError('Project did not save')
            time.sleep(1)
    return dict(project=str(project), window=window, source_chars=len(src), source_sha256=sha(src.encode('utf-8')), rect=rect,
                saved=save, project_sha256=sha(absolute(project).read_bytes()), source_readback_exact=True,
                note='Source verified by copying the editor text back before OK; EBPro stores it encrypted in the project')

"""Bounded local EBPro UIA/Win32 adapter; explicit project identity required.

No UI access occurs at import. No first-process selection or source-script import.
"""
from __future__ import annotations
import argparse
import ctypes
import json
from pathlib import Path
import re
import sys
import time
import atexit
import psutil
import win32api as wa
import win32con as wc
import win32gui as wg
import win32process as wp
import win32event
from pywinauto import Desktop  # Establish DPI awareness before any window coordinates are read.

ROOT=Path(__file__).resolve().parent

def describe(h):
    return dict(hwnd=h,pid=wp.GetWindowThreadProcessId(h)[1],cls=wg.GetClassName(h),
                title=wg.GetWindowText(h),rect=list(wg.GetWindowRect(h)),
                visible=bool(wg.IsWindowVisible(h)),enabled=bool(wg.IsWindowEnabled(h)),
                iconic=bool(wg.IsIconic(h)))

def top_windows(pid=None):
    result=[]
    def add(h,_):
        if pid is None or wp.GetWindowThreadProcessId(h)[1]==pid:
            result.append(describe(h))
    wg.EnumWindows(add,None)
    return result

def children(h, depth=1, limit=300):
    rows=[]
    def walk(parent,level):
        child=wg.GetWindow(parent,wc.GW_CHILD)
        while child:
            if len(rows)>=limit: raise RuntimeError('Child traversal limit exceeded')
            row=describe(child); row['parent']=parent; row['depth']=level
            row['control_id']=wg.GetDlgCtrlID(child); rows.append(row)
            if level<depth: walk(child,level+1)
            child=wg.GetWindow(child,wc.GW_HWNDNEXT)
    walk(h,1)
    return rows

class Adapter:
    def __init__(self,project):
        name=Path(project).name
        pattern=re.compile(r' : '+re.escape(name.removesuffix('.cmtp'))+r'(?:\.cmtp)? - \[')
        candidates=[]
        for w in top_windows():
            if w['cls']!='EasyBuilderPro' or not pattern.search(w['title']): continue
            proc=psutil.Process(w['pid'])
            if proc.name().lower()=='easybuilder pro.exe': candidates.append((w,proc))
        if len(candidates)!=1: raise RuntimeError(f'Expected one project {name}, found {len(candidates)}')
        w,proc=candidates[0]
        self.hwnd,self.pid,self.created=w['hwnd'],w['pid'],proc.create_time()
        self.project_pattern=pattern
        self.project=name
        self.validate()
        self._mutex=win32event.CreateMutex(None,False,f'Local\\SuperEBPro_UI_{self.pid}')
        wait=win32event.WaitForSingleObject(self._mutex,0)
        if wait not in (wc.WAIT_OBJECT_0,wc.WAIT_ABANDONED):
            wa.CloseHandle(self._mutex)
            raise RuntimeError('Another adapter process owns this Pro instance; do not run concurrent UI actions')
        if wait==wc.WAIT_ABANDONED:
            (ROOT/'abandoned_mutex.json').write_text(json.dumps(dict(pid=self.pid,project=self.project,
                 recovery_required=True,note='Inspect pending journal and native dialog before the next action')),encoding='utf-8')
            win32event.ReleaseMutex(self._mutex); wa.CloseHandle(self._mutex)
            raise RuntimeError('Previous UI owner ended unexpectedly; inspect recovery journal before retrying')
        def release():
            try: win32event.ReleaseMutex(self._mutex); wa.CloseHandle(self._mutex)
            except Exception: pass
        atexit.register(release)

    def validate(self,h=None):
        if not wg.IsWindow(self.hwnd) or wp.GetWindowThreadProcessId(self.hwnd)[1]!=self.pid:
            raise RuntimeError('Main window identity changed')
        if psutil.Process(self.pid).create_time()!=self.created:
            raise RuntimeError('Process identity changed')
        if wg.GetClassName(self.hwnd)!='EasyBuilderPro' or not self.project_pattern.search(wg.GetWindowText(self.hwnd)):
            raise RuntimeError('Project changed; explicit rebind required')
        if h is not None and (not wg.IsWindow(h) or wp.GetWindowThreadProcessId(h)[1]!=self.pid):
            raise RuntimeError('Child window belongs to another process')

    def restore(self):
        self.validate()
        wg.ShowWindow(self.hwnd,wc.SW_MAXIMIZE)
        # SetForegroundWindow may be denied by Windows; never inject into an unverified foreground.
        try: wg.SetForegroundWindow(self.hwnd)
        except Exception: pass
        if wp.GetWindowThreadProcessId(wg.GetForegroundWindow())[1]!=self.pid:
            current=wa.GetCurrentThreadId()
            foreground=wp.GetWindowThreadProcessId(wg.GetForegroundWindow())[0]
            target=wp.GetWindowThreadProcessId(self.hwnd)[0]
            attached=[]
            try:
                for tid in dict.fromkeys((foreground,target)):
                    if tid!=current:
                        wp.AttachThreadInput(current,tid,True); attached.append(tid)
                wg.BringWindowToTop(self.hwnd)
                wg.SetForegroundWindow(self.hwnd)
            except Exception:
                pass  # Background native-message operations remain available.
            finally:
                for tid in reversed(attached): wp.AttachThreadInput(current,tid,False)
        time.sleep(.2)
        self.validate()
        if wg.IsIconic(self.hwnd): raise RuntimeError('Main window remained minimized')
        return describe(self.hwnd)

    def dialogs(self):
        self.validate()
        return [r for r in top_windows(self.pid) if r['visible'] and r['cls']=='#32770']

    def snapshot(self):
        self.validate()
        return dict(main=describe(self.hwnd),dialogs=self.dialogs(),children=children(self.hwnd,2))

    def uia(self):
        self.validate()
        from pywinauto import Desktop
        return Desktop(backend='uia').window(handle=self.hwnd).wrapper_object()

    def uia_tree(self,depth=2,limit=200):
        out=[]
        def walk(e,level):
            for ch in e.children():
                if len(out)>=limit: raise RuntimeError('UIA traversal limit exceeded')
                i=ch.element_info
                r=i.rectangle
                out.append(dict(type=i.control_type,name=i.name,cls=i.class_name,
                                id=i.automation_id,hwnd=i.handle,depth=level,
                                rect=[r.left,r.top,r.right,r.bottom],enabled=i.enabled))
                if level<depth: walk(ch,level+1)
        walk(self.uia(),1)
        return out

    def screenshot(self,name):
        self.validate()
        from pywinauto.controls.hwndwrapper import HwndWrapper
        if wg.IsIconic(self.hwnd): raise RuntimeError('Cannot capture minimized main')
        fg=wg.GetForegroundWindow()
        if not fg or wp.GetWindowThreadProcessId(fg)[1]!=self.pid:
            raise RuntimeError('Bound Pro process not foreground; screenshot could be occluded')
        path=ROOT/name
        HwndWrapper(self.hwnd).capture_as_image().save(path)
        return str(path)

    def post_click(self,h,x,y,double=False):
        self.validate(h)
        if not wg.IsWindowVisible(h) or not wg.IsWindowEnabled(h): raise RuntimeError('Target not available')
        l,t,r,b=wg.GetClientRect(h)
        if not (l<=x<r and t<=y<b): raise RuntimeError('Point outside client area')
        lp=wa.MAKELONG(int(x),int(y))
        wg.PostMessage(h,wc.WM_MOUSEMOVE,0,lp)
        wg.PostMessage(h,wc.WM_LBUTTONDOWN,wc.MK_LBUTTON,lp)
        wg.PostMessage(h,wc.WM_LBUTTONUP,0,lp)
        if double:
            wg.PostMessage(h,wc.WM_LBUTTONDBLCLK,wc.MK_LBUTTON,lp)
            wg.PostMessage(h,wc.WM_LBUTTONUP,0,lp)

    def key(self,keys):
        self.validate()
        from pywinauto.keyboard import send_keys
        fg=wg.GetForegroundWindow()
        if not fg or wp.GetWindowThreadProcessId(fg)[1]!=self.pid:
            raise RuntimeError('Keyboard foreground is not bound Pro process')
        send_keys(keys,pause=.03)

    def canvas(self):
        self.validate()
        title=wg.GetWindowText(self.hwnd).rsplit('[',1)[1].rstrip(' ]').strip()
        rows=[r for r in children(self.hwnd,4,500) if r['cls'].startswith('AfxFrameOrView') and r['title'].strip()==title]
        if len(rows)!=1: raise RuntimeError(f'Active canvas not unique: {len(rows)}')
        return rows[0]['hwnd']

    def status(self):
        from pywinauto import Desktop
        rows=[r for r in children(self.hwnd) if r['cls'].startswith('EBRibbonStatusBar')]
        if len(rows)!=1: raise RuntimeError('Status bar not unique')
        es=Desktop(backend='uia').window(handle=rows[0]['hwnd']).descendants(control_type='Text')
        if len(es)>80: raise RuntimeError('Unexpected status bar structure')
        return [e.window_text() for e in es]

    def selection(self):
        for txt in self.status():
            match=re.search(r'\((-?\d+)\s*,\s*(-?\d+)\)\s*[-~]\s*\((-?\d+)\s*,\s*(-?\d+)\)',txt)
            if match: return list(map(int,match.groups()))
        return None

    def calibrate(self):
        attempts=[]
        if hasattr(self,'transform'): del self.transform
        for _ in range(3):
            try:
                result=self._calibrate_once()
                result['rejected_readbacks']=attempts
                return result
            except RuntimeError as error:
                attempts.append(str(error))
        raise RuntimeError(f'Canvas calibration failed after three read-only attempts: {attempts}')

    def _calibrate_once(self):
        import native_fields as nf
        h=self.canvas()
        _,_,width,height=wg.GetClientRect(h)
        if width<700 or height<500: raise RuntimeError(f'Canvas too small for calibration: {width}x{height}')
        def read_xy():
            texts=self.status()
            def value(axis):
                matches=[re.fullmatch(axis+r'\s*=\s*(-?\d+)',t.strip()) for t in texts]
                hits=[int(m[1]) for m in matches if m]
                if len(hits)!=1: raise RuntimeError(f'Missing coordinate {axis}: {texts}')
                return hits[0]
            return [value('X'),value('Y')]
        samples=[]
        previous=read_xy()
        for ordinal,(x,y) in enumerate(((350,150),(450,250),(650,450),(550,350))):
            self.validate(h)
            # Synchronous, bounded mouse movement has no cross-process pointers.
            # It is a read/calibration operation, never a click or edit.
            nf._Win32().send(h,self.pid,wc.WM_MOUSEMOVE,0,wa.MAKELONG(x,y))
            deadline=time.monotonic()+3
            last=None
            while True:
                point=read_xy()
                if point!=previous and point==last: break
                if time.monotonic()>=deadline:
                    if ordinal==0: break  # Warm-up may already be at this point.
                    raise RuntimeError(f'Canvas coordinate readback did not advance: {previous} -> {point}')
                last=point; time.sleep(.025)
            previous=point
            if ordinal: samples.append([x,y,*point])
        p,q,v=samples
        if q[2]==p[2] or q[3]==p[3]: raise RuntimeError(f'Stale canvas coordinates: {samples}')
        sx=(q[0]-p[0])/(q[2]-p[2]); sy=(q[1]-p[1])/(q[3]-p[3])
        if not (.2<=sx<=5 and .2<=sy<=5 and abs(sx-sy)<.02): raise RuntimeError(f'Invalid canvas scale: {samples}')
        sx=sy=round(((sx+sy)/2)*20)/20
        ox=p[0]-p[2]*sx; oy=p[1]-p[3]*sy
        if abs((v[0]-ox)/sx-v[2])>1 or abs((v[1]-oy)/sy-v[3])>1:
            raise RuntimeError('Calibration verification failed')
        self.transform=dict(hwnd=h,origin=[ox,oy],scale=sx,samples=samples,client_rect=list(wg.GetClientRect(h)))
        return self.transform

    def logical_click(self,x,y,double=False):
        if not hasattr(self,'transform'): self.calibrate()
        tr=self.transform
        if tr['hwnd']!=self.canvas(): raise RuntimeError('Active canvas changed; recalibrate')
        if tr.get('client_rect')!=list(wg.GetClientRect(tr['hwnd'])): raise RuntimeError('Canvas size changed; recalibrate')
        self.post_click(tr['hwnd'],round(tr['origin'][0]+x*tr['scale']),round(tr['origin'][1]+y*tr['scale']),double)

    def wait_dialog(self,title,timeout=5):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            hits=[d for d in self.dialogs() if d['title']==title]
            if len(hits)==1: return hits[0]['hwnd']
            if len(hits)>1: raise RuntimeError('Dialog ambiguous')
            time.sleep(.05)
        raise RuntimeError(f'Expected dialog did not open: {title}')

    def wait_closed(self,h,timeout=5):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            if not wg.IsWindow(h) or not wg.IsWindowVisible(h): return
            time.sleep(.05)
        raise RuntimeError('Dialog did not close; outcome unknown')

    def read_context_menu(self):
        import native_fields as nf
        self.validate()
        menus=[r for r in top_windows(self.pid) if r['visible'] and r['cls']=='#32768']
        if len(menus)!=1: raise RuntimeError('Expected one native context menu')
        menu=menus[0]['hwnd']
        hm=nf._Win32().send(menu,self.pid,0x01E1) # MN_GETHMENU, read-only menu handle query.
        u=ctypes.WinDLL('user32',use_last_error=True)
        u.GetMenuStringW.argtypes=[ctypes.c_void_p,ctypes.c_uint,ctypes.c_wchar_p,ctypes.c_int,ctypes.c_uint]
        u.GetMenuStringW.restype=ctypes.c_int
        count=wg.GetMenuItemCount(hm)
        if not 0<count<100: raise RuntimeError('Invalid context menu count')
        items=[]
        for i in range(count):
            buf=ctypes.create_unicode_buffer(512)
            n=u.GetMenuStringW(hm,i,buf,512,wc.MF_BYPOSITION)
            if n>=511: raise RuntimeError('Menu caption truncated')
            items.append(dict(position=i,text=buf.value,command=wg.GetMenuItemID(hm,i),
                              state=wg.GetMenuState(hm,i,wc.MF_BYPOSITION)))
        return dict(hwnd=menu,hmenu=hm,items=items)

    def observed_command(self,name):
        self.validate()
        if name not in {'复制','粘贴','属性','删除'}: raise RuntimeError('Command is outside the learned editing subset')
        data=json.loads((ROOT/'context_commands.json').read_text(encoding='utf-8'))
        if data['version']!=wg.GetWindowText(self.hwnd).split(' : ')[0]: raise RuntimeError('Command map version mismatch')
        matches=[i for i in data['items'] if i['text'].split('\t')[0].replace('&','')==name]
        if len(matches)!=1 or matches[0]['command']<0: raise RuntimeError(f'Native command not learned: {name}')
        if self.dialogs(): raise RuntimeError('Cannot dispatch canvas command while modal open')
        wg.PostMessage(self.hwnd,wc.WM_COMMAND,matches[0]['command'],0)
        return matches[0]

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--project',default='Hmi01.cmtp')
    p.add_argument('action',choices=['inspect','restore','uia','shot'])
    args=p.parse_args(); a=Adapter(args.project)
    if args.action=='restore': data=a.restore()
    elif args.action=='uia': data=a.uia_tree()
    elif args.action=='shot': data=a.screenshot('main.png')
    else: data=a.snapshot()
    (ROOT/(args.action+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(data,ensure_ascii=False,indent=2))

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()

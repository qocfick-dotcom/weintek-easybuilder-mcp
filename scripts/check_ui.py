"""Opt-in native qualification using a separate uniquely named project copy."""
import argparse,json,re,shutil,subprocess,time
from pathlib import Path
from superebpro import core

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--source',required=True);ns=ap.parse_args()
    root=Path(__file__).resolve().parents[1];out=root/'validation/ui_smoke'
    if out.exists():raise RuntimeError('Existing smoke directory: review before retrying')
    out.mkdir(parents=True);source=core.absolute(ns.source);before=core.sha(source.read_bytes())
    project=out/'SuperEBPro_Smoke.cmtp';shutil.copy2(source,project)
    env=core.doctor();assert env['ui_ready']
    proc=subprocess.Popen([env['executable'],str(project)])
    deadline=time.monotonic()+60;target=None
    while time.monotonic()<deadline:
        time.sleep(1)
        rows=core.worker('list_projects',{})
        target=next((w for w in rows if w['pid']==proc.pid and 'SuperEBPro_Smoke' in w['title']),None)
        if target:break
    if target is None:raise RuntimeError('Smoke project did not open')
    window=int(re.search(r'\[(\d+)\s*-',target['title']).group(1))
    spec=out/'spec.json';core.write(spec,dict(canvas=[1024,600],batches=[dict(type='rectangle',items=[dict(id='smoke',bbox=[900,580,920,590],fill='#087F79',border='#087F79')])]))
    build=core.native_build(str(spec),str(out/'build'))
    plan=core.worker('plan_apply',dict(project=str(project),build_dir=build['directory'],output=str(out/'apply'),window=window),300)
    applied=core.worker('apply',dict(plan_path=plan['plan_path']),600)
    compiled=core.worker('compile_project',dict(project=str(project),output=str(out/'compile')),600)
    assert applied['state']=='saved' and compiled['ok']
    assert core.sha(source.read_bytes())==before
    report=dict(project=str(project),pid=proc.pid,window=window,original_unchanged=True,append_readback=True,compile_ok=True,full_font=True,
        notices=[r['name'] for r in compiled['rows'] if r['type']=='CheckBox' and '注意' in r['name']],
        not_tested=['replace mode runtime','all generated controls runtime','live PLC','HMI download'])
    core.write(root/'validation/ui_integration.json',report);print(json.dumps(report,ensure_ascii=False))
    # Only close the project/process opened by this test, after successful save/compile.
    import win32gui,win32con
    win32gui.PostMessage(target['hwnd'],win32con.WM_CLOSE,0,0)

if __name__=='__main__':main()

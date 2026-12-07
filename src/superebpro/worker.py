import contextlib,json,sys,traceback
from . import core

def main():
    sys.stdout.reconfigure(encoding='utf-8');sys.stderr.reconfigure(encoding='utf-8')
    try:
        action=sys.argv[1];args=json.load(sys.stdin)
        with contextlib.redirect_stdout(sys.stderr):
            if action=='build':result=core._build(**args)
            elif action=='style':result=core._style(**args)
            elif action.startswith('direct_'):
                from . import direct
                operation=action.removeprefix('direct_')
                if operation not in ('inspect','roundtrip','plan_color','apply_color'):raise ValueError('Unsupported direct operation')
                result=getattr(direct,operation)(**args)
            elif action in ('project_restyle_plan','project_restyle_apply'):
                from . import project_restyle
                result=getattr(project_restyle,action.removeprefix('project_restyle_'))(**args)
            elif action=='layout_build':
                from . import layout
                result=layout.build(**args)
            elif action in ('tag_lookup','binding_audit'):
                from . import project_builder,restyle_ext
                _,_,doc,_=project_builder._load(args['project'])
                if action=='binding_audit':
                    rows=restyle_ext.binding_audit(doc);result=dict(project=args['project'],mismatches=len(rows),rows=rows[:args.get('limit',500)])
                else:
                    import re
                    pat=re.compile(args['pattern']);rows=[]
                    for t in doc.tags:
                        if not pat.search(t.tag_name):continue
                        try:alt=[];s=restyle_ext.tag_slot(doc,t.tag_name,alt);derived=dict(address=s.address_str,reg_type=s.reg_type,data_width=s.data_width,device=s.device_name,other_patterns=alt)
                        except ValueError as exc:derived=dict(error=str(exc))
                        rows.append(dict(tag=t.tag_name,library_address=t.address_str,reg_type=t.reg_type,packed_type=t.packed_type_32,slot=derived))
                        if len(rows)>=args.get('limit',200):break
                    result=dict(project=args['project'],matches=len(rows),rows=rows)
            elif action in ('project_generate','project_edit','project_scan'):
                from . import project_builder
                operation='inspect' if action=='project_scan' else action.removeprefix('project_')
                result=getattr(project_builder,operation)(**args)
            else:
                from . import ui
                allowed={'list_projects','capture','activate','plan_apply','apply','compile_project','simulate','simulator_capture','open_project','close_project','simulator_tour','js_object_set'}
                if action not in allowed:raise ValueError('Unsupported worker operation')
                if action=='list_projects':result=ui.list_projects()
                else:
                    import win32event,win32api,win32con
                    mutex=win32event.CreateMutex(None,False,'Local\\SuperEBPro_NativeUI')
                    state=win32event.WaitForSingleObject(mutex,0)
                    owned=state in (win32con.WAIT_OBJECT_0,win32con.WAIT_ABANDONED)
                    try:
                        if not owned:raise RuntimeError('Another SuperEBPro UI operation is running; serialize clipboard and project actions')
                        if state==win32con.WAIT_ABANDONED:raise RuntimeError('Previous UI worker ended unexpectedly; inspect journals before retry')
                        result=getattr(ui,action)(**args)
                    finally:
                        if owned:win32event.ReleaseMutex(mutex)
                        win32api.CloseHandle(mutex)
        print(json.dumps(result,ensure_ascii=False))
    except Exception:
        traceback.print_exc(file=sys.stderr);sys.exit(1)

if __name__=='__main__':main()

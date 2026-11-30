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
            elif action in ('project_generate','project_edit','project_scan'):
                from . import project_builder
                operation='inspect' if action=='project_scan' else action.removeprefix('project_')
                result=getattr(project_builder,operation)(**args)
            else:
                from . import ui
                allowed={'list_projects','capture','activate','plan_apply','apply','compile_project','simulate','simulator_capture'}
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

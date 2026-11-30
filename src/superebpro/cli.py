import argparse,json,sys

def main():
    from . import core
    p=argparse.ArgumentParser(description='SuperEBPro native HMI toolkit. All file arguments are explicit absolute paths.')
    sub=p.add_subparsers(dest='command',required=True)
    for name in ('doctor','capabilities','tools','mcp'):sub.add_parser(name)
    call=sub.add_parser('call');call.add_argument('tool');call.add_argument('--args',default='{}');call.add_argument('--args-file')
    ns=p.parse_args()
    try:
        if ns.command=='mcp':
            from .server import main as serve
            serve();return
        if ns.command in ('doctor','capabilities'):result=getattr(core,ns.command)()
        else:
            from . import server
            names=sorted(k for k in vars(server) if k.startswith('ebpro_') and callable(getattr(server,k)))
            if ns.command=='tools':result=names
            else:
                if ns.tool not in names:raise ValueError('Unknown tool name')
                args=core.read(core.absolute(ns.args_file)) if ns.args_file else json.loads(ns.args)
                result=getattr(server,ns.tool)(**args)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except Exception as exc:
        print(json.dumps(dict(error=type(exc).__name__,message=str(exc)),ensure_ascii=False),file=sys.stderr);sys.exit(1)

if __name__=='__main__':main()

"""Register through the installed Codex CLI, preserve unrelated configuration."""
from pathlib import Path
import argparse,datetime,json,os,shutil,subprocess,sys,tomllib

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--codex');ns=ap.parse_args()
    root=Path(__file__).resolve().parents[1];python=root/'.venv/Scripts/python.exe'
    if not python.is_file():raise RuntimeError('Run install.ps1 first')
    codex=ns.codex or shutil.which('codex')
    if not codex:
        local=Path(os.environ['LOCALAPPDATA'])/'OpenAI/Codex/bin'
        choices=sorted(local.glob('*/codex.exe'),key=lambda p:p.stat().st_mtime,reverse=True)
        if choices:codex=str(choices[0])
    if not codex:raise RuntimeError('Codex CLI not found; pass --codex absolute path')
    home=Path(os.environ.get('CODEX_HOME',str(Path.home()/'.codex')));config=home/'config.toml'
    stamp=datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    original_text=config.read_text(encoding='utf-8') if config.exists() else ''
    original=tomllib.loads(original_text) if original_text else {}
    expected={'command':str(python),'args':['-m','superebpro.server']}
    old=original.get('mcp_servers',{}).get('superebpro')
    if old and (old.get('command'),old.get('args'))!=(expected['command'],expected['args']):
        raise RuntimeError('Existing different superebpro entry; inspect before replacing it')
    if config.exists():shutil.copy2(config,config.with_name('config.toml.before_superebpro_'+stamp))
    if not old:
        subprocess.run([codex,'mcp','add','superebpro','--env','PYTHONUTF8=1','--env','PYTHONDONTWRITEBYTECODE=1','--',str(python),'-m','superebpro.server'],check=True)
        registered=tomllib.loads(config.read_text(encoding='utf-8'))['mcp_servers']['superebpro']
        assert registered['command']==str(python)
        # CLI normalizes unrelated default fields. Restore original text exactly,
        # appending only the verified new entry to preserve all user settings.
        section='\n[mcp_servers.superebpro]\ncommand = '+json.dumps(str(python))+'\nargs = ["-m", "superebpro.server"]\nstartup_timeout_sec = 30\ntool_timeout_sec = 600\n\n[mcp_servers.superebpro.env]\nPYTHONUTF8 = "1"\nPYTHONDONTWRITEBYTECODE = "1"\n'
        config.write_text(original_text.rstrip()+'\n'+section,encoding='utf-8')
    current=tomllib.loads(config.read_text(encoding='utf-8'))
    prior_servers=original.get('mcp_servers',{});new_servers=current.get('mcp_servers',{})
    assert all(new_servers.get(k)==v for k,v in prior_servers.items() if k!='superebpro')
    assert {k:v for k,v in current.items() if k!='mcp_servers'}=={k:v for k,v in original.items() if k!='mcp_servers'}
    skill=home/'skills/superebpro-mcp'
    # Keep historical copies outside active skills discovery.
    if skill.exists():shutil.copytree(skill,home/'skill-backups'/('superebpro-mcp_'+stamp))
    shutil.copytree(root/'skills/superebpro-mcp',skill,dirs_exist_ok=True)
    print('Registered MCP: superebpro')
    print('Installed skill:',skill)
    print('Other Codex settings preserved; restart/reload Codex MCP session to discover newly added tools.')

if __name__=='__main__':main()

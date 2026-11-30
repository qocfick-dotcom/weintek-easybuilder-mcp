"""Extract wheel to an unrelated path and run real codecs with no original source imports."""
from pathlib import Path
import json,os,subprocess,sys,tempfile,zipfile
from superebpro import __version__

root=Path(__file__).resolve().parents[1];wheel=root/f'dist/superebpro_mcp-{__version__}-py3-none-any.whl'
with tempfile.TemporaryDirectory(prefix='superebpro-portable-') as tmp:
    dst=Path(tmp)
    with zipfile.ZipFile(wheel) as z:
        for name in z.namelist():
            assert (dst/name).resolve().is_relative_to(dst.resolve())
            assert '__pycache__' not in name and not name.endswith('.pyc')
        z.extractall(dst)
    env=os.environ.copy();env['PYTHONPATH']=str(dst);env['PYTHONUTF8']='1';env['PYTHONDONTWRITEBYTECODE']='1'
    code="from pathlib import Path;from superebpro import core;import json;assert core.ROOT.is_relative_to(Path.cwd());d=core.doctor();assert not d['vendor_integrity_errors'];r=core.native_build(__import__('sys').argv[1],str(Path.cwd()/'generated'));assert len(r['packages'])==7;print(json.dumps(dict(module=str(core.ROOT),vendor_files=d['vendor_files'],generated=len(r['packages']),passed=True)))"
    result=subprocess.run([sys.executable,'-c',code,str(root/'examples/native_page.json')],cwd=dst,env=env,capture_output=True,text=True,encoding='utf-8',check=True)
    report=json.loads(result.stdout)
    direct_code="from pathlib import Path;from superebpro import direct,core,alarm_profile;from emtp_toolkit import EmtpDocument;import json;assert Path(direct.__file__).is_relative_to(Path.cwd());assert len(alarm_profile.sample()[0])==1199;p=Path.cwd()/'blank.cmtp';p.write_bytes(EmtpDocument.new_blank().save());r=direct.inspect(str(p));assert r['full_parser_supported'] and r['container_roundtrip_exact'];direct.roundtrip(str(p),str(Path.cwd()/'blank-copy.cmtp'));print(json.dumps(dict(container=True,template_parser=True)))"
    if __import__('superebpro.core',fromlist=['doctor']).doctor()['direct_backend']['ready']:
        direct_result=subprocess.run([sys.executable,'-c',direct_code],cwd=dst,env=env,capture_output=True,text=True,encoding='utf-8',check=True)
        report['direct_relocated']=json.loads(direct_result.stdout)
    report['scope']='Wheel relocated; dependencies shared with installed venv; EBPro not launched'
    (root/'validation/portability.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False))

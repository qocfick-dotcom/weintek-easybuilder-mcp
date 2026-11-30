"""Build a portable source zip excluding machine state and project data."""
from pathlib import Path
import hashlib,json,zipfile
from superebpro import __version__

root=Path(__file__).resolve().parents[1];dist=root/'dist';dist.mkdir(exist_ok=True)
destination=dist/f'superebpro-mcp-{__version__}-source.zip'
include=['src','scripts','skills','examples','tests','docs']
files=[root/p for p in ('README.md','AGENTS.md','pyproject.toml','install.ps1','requirements.lock.txt','PUBLICATION.md','THIRD_PARTY_NOTICES.md','.gitignore','.gitattributes')]
for folder in include:
    files += [p for p in (root/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts and '.egg-info' not in str(p) and p.suffix!='.pyc']
# Private validation evidence is never included in public releases.
with zipfile.ZipFile(destination,'w',zipfile.ZIP_DEFLATED) as z:
    for p in files:z.write(p,p.relative_to(root))
digest=hashlib.sha256(destination.read_bytes()).hexdigest()
destination.with_suffix('.zip.sha256').write_text(digest+'  '+destination.name+'\n',encoding='ascii')
print(json.dumps(dict(path=str(destination),files=len(files),sha256=digest,bytes=destination.stat().st_size)))

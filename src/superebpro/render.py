"""Batch HTML -> PNG rendering with a local headless Edge/Chrome.

Many small renders (pages, button states) are packed into one tall atlas of
iframes and cut apart afterwards, so a whole layout costs one or two browser
launches instead of one per image.
"""
import html as _html
import os, shutil, subprocess, tempfile
from pathlib import Path

MAX_ATLAS = 12000


def browser():
    env = os.environ.get('SUPEREBPRO_BROWSER')
    cands = [env] if env else []
    cands += [r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe', r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
              r'C:\Program Files\Google\Chrome\Application\chrome.exe', shutil.which('msedge') or '', shutil.which('chrome') or '']
    for c in cands:
        if c and Path(c).is_file(): return c
    raise RuntimeError('No Edge/Chrome found for HTML rendering; set SUPEREBPRO_BROWSER')


def _shoot(html_text, width, height, png):
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / 'atlas.html'; src.write_text(html_text, encoding='utf-8')
        proc = subprocess.run([browser(), '--headless=new', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=1',
                               '--allow-file-access-from-files', '--default-background-color=00000000', f'--window-size={width},{height}', f'--user-data-dir={Path(td) / "profile"}',
                               '--virtual-time-budget=3000', f'--screenshot={png}', src.as_uri()], capture_output=True, timeout=180)
    if not Path(png).is_file(): raise RuntimeError('Browser render failed: ' + proc.stderr.decode(errors='replace')[-400:])


def render_many(jobs, base_dir):
    """jobs: [(html_document, width, height, output_png)]. base_dir resolves relative asset URLs."""
    from PIL import Image
    base = Path(base_dir).resolve().as_uri() + '/'
    out = []; batch = []; height = 0; width = 0

    def flush():
        nonlocal batch, height, width
        if not batch: return
        y = 0; frames = []
        for doc, w, h, png in batch:
            doc = doc.replace('<head>', f'<head><base href="{base}">', 1) if '<head>' in doc else f'<base href="{base}">' + doc
            frames.append(f'<iframe style="position:absolute;left:0;top:{y}px;width:{w}px;height:{h}px;border:0" srcdoc="{_html.escape(doc, quote=True)}"></iframe>')
            y += h
        with tempfile.TemporaryDirectory() as td:
            atlas = Path(td) / 'atlas.png'
            _shoot('<!doctype html><html><body style="margin:0;background:transparent">' + ''.join(frames) + '</body></html>', width, y, atlas)
            im = Image.open(atlas).convert('RGBA'); y = 0
            for doc, w, h, png in batch:
                Path(png).parent.mkdir(parents=True, exist_ok=True)
                part = im.crop((0, y, w, y + h))
                if str(png).endswith('.a.png'): part.save(png)
                else:   # opaque output: flatten onto white (transparent areas would otherwise turn black)
                    flat = Image.new('RGBA', part.size, (255, 255, 255, 255)); flat.alpha_composite(part); flat.convert('RGB').save(png)
                y += h; out.append(str(png))
        batch = []; height = 0; width = 0

    for job in jobs:
        _, w, h, _ = job
        if height + h > MAX_ATLAS: flush()
        batch.append(job); height += h; width = max(width, w)
    flush()
    return out

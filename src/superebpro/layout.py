"""Layout builder: one JSON layout -> review mockups, background images,
image skins and a restyle v2 spec for the same coordinates.

Layout schema (superebpro.layout.v1):
{
  "schema": "superebpro.layout.v1",
  "css": "shared CSS for every page (tokens, fonts, classes)",
  "mockup_only": false,            # true: only review mockups (style variants)
  "pages": [{
     "window": 20, "name": "auto",
     "background": "#F4EFE6",
     "static": [{"rect": [x1,y1,x2,y2], "html": "...", "css": "..."}],   # baked into the page background image
     "under": [0, 4],                # retained natives that stay beneath the background image
     "items": [ restyle v2 items; each may carry "sample": {"html","css"} shown only in the mockup;
                a native style may use "skin": {"kind":"html","states":[{"html","css"}, ...]} ],
     "omit_rest": true,              # omit every unreferenced static original (fails on unreferenced functional ones)
     "base_window": 0
  }],
  "window_attrs": [{"window": 31, "base_window": 0}]
}
Coordinates are EBPro pixels, inclusive rects; fonts in px (spec units = px).
"""
import copy, html as _html, json
from pathlib import Path
from . import project_builder as pb
from .core import absolute, read, write, sha
from .render import render_many

STATIC_PARTS = {21, 22, 42}


def _box(rect, inner, css, cls='e'):
    l, t, r, b = rect
    return f'<div class="{cls}" style="position:absolute;left:{l}px;top:{t}px;width:{r - l + 1}px;height:{b - t + 1}px;{css}">{inner}</div>'


def _doc(css, body_css, parts, w, h):
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>*{{box-sizing:border-box;margin:0;padding:0}}'
            f'body{{width:{w}px;height:{h}px;overflow:hidden;position:relative;{body_css}}}{css}</style></head><body>'
            + ''.join(parts) + '</body></html>')


def _is_static(o):
    if getattr(o, '_raw_payload', None) is not None or getattr(o, 'is_wtk_object', False) or getattr(o, 'use_label_lib', 0): return False
    return type(o).__name__ == 'CDrawObject' or getattr(o, 'part_type', None) in STATIC_PARTS


def build(layout_path, project, output):
    lp = absolute(layout_path); L = read(lp); out = absolute(output)
    pb.keys(L, {'schema', 'css', 'mockup_only', 'pages', 'window_attrs', 'canvas'}, 'layout')
    if L.get('schema') != 'superebpro.layout.v1': raise ValueError('Unsupported layout schema')
    if out.exists(): raise FileExistsError(out)
    _, raw, doc, _ = pb._load(project); W, H = doc.screen_resolution
    css = L.get('css', ''); mock_only = bool(L.get('mockup_only'))
    jobs = []; pages = []; gallery = []; skins_todo = []
    for page in L['pages']:
        pb.keys(page, {'window', 'name', 'background', 'static', 'under', 'items', 'omit_rest', 'base_window', 'note', 'drop_nav', 'move_out', 'clear_overlay_bases'}, 'layout page')
        wid = page['window']; name = page.get('name', str(wid)); w = doc.get_window(wid)
        if w is None: raise ValueError(f'Window {wid} missing')
        bgc = page.get('background', '#FFFFFF'); pb.color(bgc)
        static = [_box(s['rect'], s.get('html', ''), s.get('css', '')) for s in page.get('static', [])]
        mock_parts = list(static); items = []
        refs = set()
        for it in page.get('items', []):
            it = copy.deepcopy(it); sample = it.pop('sample', None)
            if 'native' in it and it.get('source_window', wid) == wid: refs.add(it['native'])
            rect = (it.get('style', {}).get('rect') if 'native' in it else None) or \
                   (it.get('overlay') or it.get('bound') or it.get('clock') or it.get('widget') or {}).get('rect') or it.get('rect')
            if rect is None and 'native' in it:
                rect = list(doc.get_window(it.get('source_window', wid)).all_objects[it['native']].rect)
            if sample is not None and rect is not None:
                mock_parts.append(_box(rect, sample.get('html', ''), sample.get('css', '')))
            elif rect is not None and 'native' in it:
                mock_parts.append(_box(rect, f'#{it["native"]}', 'outline:1px dashed #c33;color:#c33;font:10px Arial'))
            bd = it.get('bound') or {}
            if isinstance(bd.get('skin_html'), list):
                sw_, sh_ = bd['rect'][2] - bd['rect'][0] + 1, bd['rect'][3] - bd['rect'][1] + 1; files = []
                for k, st in enumerate(bd.pop('skin_html')):
                    png = out / 'skins' / f'{name}_ws{len(skins_todo):03d}_{k}.a.png'; files.append(png)
                    jobs.append((_doc(css, 'background:transparent', [_box([0, 0, sw_ - 1, sh_ - 1], st.get('html', ''), st.get('css', ''))], sw_, sh_), sw_, sh_, png))
                skins_todo.append((('bound', bd), files))
            sk = it.get('style', {}).get('skin')
            if isinstance(sk, dict) and sk.get('kind') == 'html':
                sw, sh = rect[2] - rect[0] + 1, rect[3] - rect[1] + 1; files = []
                seq = len(skins_todo)   # unique per skin: several items may share a native index (copies from other windows)
                for k, st in enumerate(sk['states']):
                    png = out / 'skins' / f'{name}_{seq:03d}_{it.get("source_window", wid)}_{it["native"]}_{k}.a.png'; files.append(png)
                    jobs.append((_doc(css, 'background:transparent', [_box([0, 0, sw - 1, sh - 1], st.get('html', ''), st.get('css', ''))], sw, sh), sw, sh, png))
                skins_todo.append((it, files))
            items.append(it)
        under = page.get('under', [])
        mock = out / 'mockup' / f'{wid}_{name}.png'; bgpng = out / 'background' / f'bg_{wid}.png'
        jobs.append((_doc(css, f'background:{bgc}', mock_parts, W, H), W, H, mock))
        gallery.append((wid, name, mock, page.get('note', '')))
        if not mock_only:
            jobs.append((_doc(css, f'background:{bgc}', static, W, H), W, H, bgpng))
            objs = w.all_objects; refs |= set(under) | set(page.get('drop_nav', [])) | set(page.get('move_out', []))
            unref = [i for i in range(len(objs)) if i not in refs]
            if page.get('omit_rest', True):
                bad = [i for i in unref if not _is_static(objs[i])]
                if bad: raise ValueError(f'Window {wid}: functional/opaque objects not placed: {bad}')
                omit = unref
            else:
                omit = []
                if unref: raise ValueError(f'Window {wid}: unreferenced objects {unref} (set omit_rest)')
            pages.append(dict(window=wid, under=under, bg=bgpng, items=items, omit=omit, base=page.get('base_window'),
                              extra={k: page[k] for k in ('drop_nav', 'move_out', 'clear_overlay_bases') if k in page}))
    render_many(jobs, lp.parent)
    for it, files in skins_todo:
        states = [dict(path=str(f), sha256=sha(Path(f).read_bytes())) for f in files]
        if isinstance(it, tuple): it[1]['skin_images'] = states
        else: it['style']['skin'] = dict(kind='images', states=states)
    report = dict(layout=str(lp), project=str(absolute(project)), mockups=[str(g[2]) for g in gallery], pages=len(gallery))
    rows = ''.join(f'<figure><figcaption>{wid} · {_html.escape(nm)} <span>{_html.escape(note)}</span></figcaption>'
                   f'<img src="{Path(m).relative_to(out).as_posix()}"></figure>' for wid, nm, m, note in gallery)
    (out / 'index.html').write_text('<!doctype html><meta charset="utf-8"><title>layout review</title><style>body{margin:24px;'
                                    'background:#dde2e8;font-family:"Microsoft YaHei"}figure{margin:0 0 28px}figcaption{font-weight:700;'
                                    'margin-bottom:6px}figcaption span{font-weight:400;color:#556}img{width:1024px;border:1px solid #aab}</style>'
                                    + rows, encoding='utf-8')
    report['gallery'] = str(out / 'index.html')
    if not mock_only:
        spec_pages = []
        for p in pages:
            img = dict(image=str(p['bg']), rect=[0, 0, W - 1, H - 1], sha256=sha(Path(p['bg']).read_bytes()))
            page_spec = dict(window=p['window'], items=[{'native': i} for i in p['under']] + [img] + p['items'], omit_static=p['omit'])
            if p['base'] is not None: page_spec['base_window'] = p['base']
            page_spec.update(p['extra'])
            spec_pages.append(page_spec)
        spec = dict(schema='superebpro.restyle.v2', source_sha256=sha(raw), units='px', pages=spec_pages)
        if L.get('window_attrs'): spec['window_attrs'] = L['window_attrs']
        write(out / 'restyle_spec.json', spec); report['spec'] = str(out / 'restyle_spec.json')
    write(out / 'layout_report.json', report)
    return report

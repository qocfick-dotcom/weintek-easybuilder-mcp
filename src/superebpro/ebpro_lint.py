"""Preflight checks for EBPro restyle specs: fonts and known rendering quirks.

Findings learned on the qualified 6.10.02.284 build (qualified local validation):
- variable fonts (e.g. Bahnschrift) fail the official compile ("无法生成字体文件");
- opaque objects (tables, alarm/event views) always paint above later objects;
- message displays (type 64) keep their library gradient; flattening is ignored;
- label-library objects cannot change font/color: overlay them with texts=label;
- caption-less keys whose label is a separate text under them hide that text
  once they get an opaque skin;
- word/bit lamps paint a frame 1-2 px outside their rect in state colors.
"""
import os, struct

ALIASES = {'微软雅黑': 'Microsoft YaHei', '宋体': 'SimSun', '黑体': 'SimHei', '新宋体': 'NSimSun', '楷体': 'KaiTi'}
_fonts = None


def _font_table():
    global _fonts
    if _fonts is not None: return _fonts
    _fonts = {}
    if os.name != 'nt': return _fonts
    import winreg
    for hive, key in ((winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts'),
                      (winreg.HKEY_CURRENT_USER, r'SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts')):
        try:
            k = winreg.OpenKey(hive, key)
        except OSError:
            continue
        i = 0
        while True:
            try:
                name, file, _ = winreg.EnumValue(k, i)
            except OSError:
                break
            i += 1
            path = file if os.path.isabs(file) else os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts', file)
            for fam in name.replace('(TrueType)', '').replace('(OpenType)', '').split('&'):
                fam = fam.strip()
                for suffix in (' Bold Italic', ' Bold', ' Italic', ' Light', ' Regular'):
                    if fam.endswith(suffix): fam = fam[:-len(suffix)]
                _fonts.setdefault(fam.lower(), path)
    return _fonts


def _is_variable(path):
    try:
        with open(path, 'rb') as f:
            head = f.read(12)
            offsets = [0]
            if head[:4] == b'ttcf':
                n = struct.unpack('>I', head[8:12])[0]; offsets = list(struct.unpack('>%dI' % n, f.read(4 * n)))
            for off in offsets:
                f.seek(off + 4); num = struct.unpack('>H', f.read(2))[0]; f.seek(off + 12)
                for _ in range(num):
                    if f.read(16)[:4] == b'fvar': return True
    except OSError:
        return False
    return False


def font_check(names):
    out = []
    table = _font_table()
    for n in sorted(set(names)):
        fam = ALIASES.get(n, n); path = table.get(fam.lower())
        if path is None:
            out.append(dict(level='warning', font=n, message='Font not installed in Windows; EBPro will substitute'))
        elif _is_variable(path):
            out.append(dict(level='error', font=n, file=path, message='Variable font: official EBPro compile cannot generate it'))
    return out


def _fonts_in(spec):
    names = []

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == 'font_name' and isinstance(v, str): names.append(v)
                else: walk(v)
        elif isinstance(x, list):
            for v in x: walk(v)
    walk(spec)
    return names


def lint_spec(spec, doc):
    findings = [dict(f, check='font') for f in font_check(_fonts_in(spec))]
    for page in spec.get('pages', []):
        w = doc.get_window(page.get('window'))
        if w is None: continue
        objs = w.all_objects; items = page.get('items', [])
        for item in items:
            if 'native' in item and item.get('source_window', page['window']) == page['window']:
                o = objs[item['native']]; st = item.get('style', {})
                if getattr(o, '_raw_payload', None) is not None and any(k in it for it in items for k in ('image', 'widget')):
                    findings.append(dict(level='info', check='opaque_on_top', window=page['window'], index=item['native'],
                                         message='Opaque object paints above everything on this page regardless of order'))
                if getattr(o, 'part_type', None) == 64 and ({'fill_color', 'flat_colors', 'skin'} & st.keys()):
                    findings.append(dict(level='error', check='message_display_flatten', window=page['window'], index=item['native'],
                                         message='Message display gradient cannot be flattened; use an overlay item'))
                if getattr(o, 'part_type', None) in (25, 26, 27, 33) and not o.text.strip() and ({'flat_colors', 'skin'} & st.keys()) and (st.get('skin') or {}).get('kind') not in ('images', 'html'):
                    l, t, r, b = o.rect
                    under = [j for j, q in enumerate(objs) if getattr(q, 'part_type', 0) == 21 and q.text.strip()
                             and l <= (q.rect[0] + q.rect[2]) // 2 <= r and t <= (q.rect[1] + q.rect[3]) // 2 <= b]
                    if under:
                        findings.append(dict(level='warning', check='hidden_caption', window=page['window'], index=item['native'],
                                             message=f'Key does not display its own caption (setting text does not change that); text #{under[0]} under it will be hidden by the skin. Draw a text widget on top.'))
    return findings

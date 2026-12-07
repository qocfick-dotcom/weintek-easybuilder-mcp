import pytest
pytest.importorskip('emtp_toolkit')
from PIL import Image
from emtp_toolkit import EmtpDocument
from emtp_toolkit.builder import ProjectBuilder
from superebpro import core, layout, render, project_restyle as pr, project_builder as pb

try:
    render.browser(); HAVE = True
except RuntimeError:
    HAVE = False
pytestmark = pytest.mark.skipif(not HAVE, reason='needs Edge/Chrome')


def project(tmp_path):
    d = EmtpDocument.new_blank(); b = ProjectBuilder(d); w = b.window(301, 'Menu', reset=True)
    w.add_bit_switch('LB120', (20, 80, 140, 120), style=1, off_text='A', on_text='A')
    w.add_text('old', (20, 20, 200, 50))
    p = tmp_path / 'p.emtp'; p.write_bytes(d.save()); return p


def write_layout(tmp_path, **extra):
    L = {'schema': 'superebpro.layout.v1', 'css': '.t{font:700 20px Arial;color:#123}',
         'pages': [{'window': 301, 'name': 'menu', 'background': '#F4EFE6', 'base_window': 0, 'under': [0],
                    'static': [{'rect': [10, 10, 300, 40], 'html': '<span class="t">Title</span>'}],
                    'items': [{'native': 1, 'style': {'rect': [400, 100, 559, 179], 'skin': {'kind': 'html', 'states': [
                        {'html': '<div style="position:absolute;inset:0;background:#FFFFFF"></div>'},
                        {'html': '<div style="position:absolute;inset:0;background:#2F3E8F"></div>'}]}},
                        'sample': {'html': 'A', 'css': 'background:#fff'}}]}]}
    L.update(extra); lp = tmp_path / 'layout.json'; core.write(lp, L); return lp


def test_layout_builds_mockup_background_skins_and_valid_spec(tmp_path):
    src = project(tmp_path); lp = write_layout(tmp_path); out = tmp_path / 'build'
    r = layout.build(str(lp), str(src), str(out))
    bg = Image.open(out / 'background' / 'bg_301.png'); assert bg.size == (800, 480) or bg.size[0] > 0
    assert Image.open(next((out / 'skins').glob('menu_*_1_1.a.png'))).convert('RGB').getpixel((10, 10)) == (47, 62, 143)
    spec = core.read(r['spec']); page = spec['pages'][0]
    assert spec['schema'] == 'superebpro.restyle.v2' and page['omit_static'] == [2] and page['base_window'] == 0
    assert page['items'][1]['image'].endswith('bg_301.png')
    plan = tmp_path / 'plan.json'; pr.plan(str(src), r['spec'], str(plan))
    o = tmp_path / 'out.emtp'; pr.apply(str(plan), str(o))
    _, _, d, _ = pb._load(str(o)); assert d.get_window(301).attr_8 == 0


def test_unplaced_functional_object_is_refused(tmp_path):
    src = project(tmp_path); lp = write_layout(tmp_path)
    L = core.read(lp); L['pages'][0]['items'] = []; core.write(lp, L)
    with pytest.raises(ValueError, match='not placed'):
        layout.build(str(lp), str(src), str(tmp_path / 'b'))


def test_mockup_only_writes_no_spec(tmp_path):
    src = project(tmp_path); lp = write_layout(tmp_path, mockup_only=True)
    r = layout.build(str(lp), str(src), str(tmp_path / 'b'))
    assert 'spec' not in r and (tmp_path / 'b' / 'index.html').is_file()


def test_skins_with_same_native_index_do_not_collide(tmp_path):
    d = EmtpDocument.new_blank(); b = ProjectBuilder(d)
    b.window(301, 'A', reset=True).add_function_key((10, 10, 100, 50), target_window=302, label='a')
    b.window(302, 'B', reset=True).add_function_key((10, 10, 100, 50), target_window=301, label='b')
    src = tmp_path / 'p.emtp'; src.write_bytes(d.save())
    face = lambda c: {'html': f'<div style="position:absolute;inset:0;background:{c}"></div>'}
    L = {'schema': 'superebpro.layout.v1', 'pages': [{'window': 301, 'name': 'p', 'under': [0], 'items': [
        {'native': 1, 'style': {'rect': [10, 10, 100, 50], 'skin': {'kind': 'html', 'states': [face('#FF0000'), face('#FF0000')]}}},
        {'native': 1, 'source_window': 302, 'style': {'rect': [10, 60, 100, 100], 'skin': {'kind': 'html', 'states': [face('#0000FF'), face('#0000FF')]}}}]}]}
    lp = tmp_path / 'l.json'; core.write(lp, L)
    r = layout.build(str(lp), str(src), str(tmp_path / 'b'))
    files = [s['path'] for it in core.read(r['spec'])['pages'][0]['items'] if 'style' in it for s in it['style']['skin']['states']]
    assert len(set(files)) == 4
    assert Image.open(files[0]).getpixel((5, 5))[:3] == (255, 0, 0) and Image.open(files[2]).getpixel((5, 5))[:3] == (0, 0, 255)

import copy
from types import SimpleNamespace as NS
import pytest
from emtp_toolkit import EmtpDocument
from emtp_toolkit.builder import ProjectBuilder
from superebpro import core, project_restyle as pr, project_builder as pb, restyle_ext as rx, ebpro_lint


def fixture(tmp_path, items_extra=(), page_extra=None, spec_extra=None, schema='superebpro.restyle.v2'):
    d = EmtpDocument.new_blank(); b = ProjectBuilder(d)
    w = b.window(301, 'Manual', reset=True)
    w.add_bit_switch('LB120', (20, 80, 140, 120), style=1, off_text='HOME', on_text='HOME')
    w.add_numeric_display('LW400', (160, 80, 280, 120))
    w.add_word_lamp('LW410', (300, 80, 420, 120), state_texts=['A', 'B', 'C'])
    w.add_text('Old heading', (20, 20, 400, 50))
    b.window(302, 'Other', reset=True).add_text('x', (10, 10, 100, 40))
    src = tmp_path / 'source.emtp'; src.write_bytes(d.save())
    page = {'window': 301, 'omit_static': [4], 'items': [{'native': 0}, {'native': 1}, {'native': 2}, {'native': 3}] + list(items_extra)}
    if page_extra: page.update(page_extra)
    spec = {'schema': schema, 'source_sha256': core.sha(src.read_bytes()), 'pages': [page]}
    if spec_extra: spec.update(spec_extra)
    sp = tmp_path / 'spec.json'; core.write(sp, spec)
    return src, sp, spec


def run(tmp_path, src, sp):
    plan = tmp_path / 'plan.json'; out = tmp_path / 'out.emtp'
    r = pr.plan(str(src), str(sp), str(plan)); a = pr.apply(str(plan), str(out))
    _, _, doc, _ = pb._load(str(out)); return r, a, doc, out


def test_px_units_convert_fonts(tmp_path):
    src, sp, spec = fixture(tmp_path, [{'widget': {'id': 't', 'type': 'text', 'text': 'Hi', 'rect': [10, 10, 200, 40], 'font_size': 20}}],
                            spec_extra={'units': 'px'})
    spec['pages'][0]['items'][1] = {'native': 1, 'style': {'font_size': 16}}; core.write(sp, spec)
    r, a, doc, out = run(tmp_path, src, sp)
    w = doc.get_window(301)
    assert w.all_objects[1].base.state_labels[0].font_size == 12
    assert w.all_objects[-1].base.state_labels[0].font_size == 15


def test_v1_rejects_v2_keys(tmp_path):
    src, sp, spec = fixture(tmp_path, schema='superebpro.restyle.v1', spec_extra={'units': 'px'})
    with pytest.raises(ValueError, match='v2'):
        pr.plan(str(src), str(sp), str(tmp_path / 'p.json'))


@pytest.mark.parametrize('skin', [
    {'kind': 'flat', 'colors': ['#FFFFFF', '#EEEEFF'], 'border': '#CCCCCC'},
    {'kind': 'toggle', 'colors': ['#FFFFFF', '#E6E8F3'], 'dot_colors': ['#B3A891', '#2F7D4F']}])
def test_skins_keep_functional_bytes(tmp_path, skin):
    src, sp, spec = fixture(tmp_path)
    spec['pages'][0]['items'][1] = {'native': 1, 'style': {'skin': skin}}; core.write(sp, spec)
    r, a, doc, out = run(tmp_path, src, sp)
    assert a['all_retained_functional_bytes_exact']
    _, _, orig, _ = pb._load(str(src))
    o, n = orig.get_window(301).all_objects[1], doc.get_window(301).all_objects[1]
    assert o.slots == n.slots and o.ctrl_flags == n.ctrl_flags and n.base.pic_group_guid != o.base.pic_group_guid


def test_skin_state_count_must_match(tmp_path):
    src, sp, spec = fixture(tmp_path)
    spec['pages'][0]['items'][1] = {'native': 1, 'style': {'skin': {'kind': 'flat', 'colors': ['#FFFFFF']}}}; core.write(sp, spec)
    with pytest.raises(ValueError, match='state count'):
        pr.plan(str(src), str(sp), str(tmp_path / 'p.json'))


def test_overlay_copies_binding_and_texts(tmp_path):
    src, sp, spec = fixture(tmp_path, [{'overlay': {'of': 3, 'rect': [300, 80, 420, 120], 'bg': '#FFFCF6', 'text_color': '#16120E'}}])
    r, a, doc, out = run(tmp_path, src, sp)
    w = doc.get_window(301); ov = w.all_objects[-1]; base = w.all_objects[3]
    assert ov.slots[0] == base.slots[0]
    assert [l.text for l in ov.base.state_labels] == [l.text for l in base.base.state_labels]
    assert r['new_objects'] == 1


def test_bound_from_existing_slot_and_clock(tmp_path):
    src, sp, spec = fixture(tmp_path, [
        {'bound': {'kind': 'word_lamp', 'rect': [20, 140, 200, 180], 'slot_from': [301, 2],
                   'value_map': {'1': {'text': 'OK', 'color': '#2F7D4F', 'bg': '#E3EFE5'}},
                   'default': {'text': '-', 'color': '#B3A891', 'bg': '#F1ECE2'}}},
        {'clock': {'rect': [20, 200, 200, 240], 'parts': 'hm'}}])
    r, a, doc, out = run(tmp_path, src, sp)
    w = doc.get_window(301)
    assert w.all_objects[4].slots[0] == w.all_objects[2].slots[0]
    assert len(w.all_objects) == 8   # 4 retained + lamp + hour, colon, minute
    assert all(c['slot'] is None or c['binding'] for c in pr.read(tmp_path / 'out.emtp.build.json')['new_objects'])


def test_base_window_page_and_extra_window(tmp_path):
    src, sp, spec = fixture(tmp_path, page_extra={'base_window': 0}, spec_extra={'window_attrs': [{'window': 302, 'base_window': 301}]})
    r, a, doc, out = run(tmp_path, src, sp)
    assert doc.get_window(302).attr_8 == 301 and 302 in a['changed_windows']


def test_base_window_must_exist(tmp_path):
    src, sp, spec = fixture(tmp_path, page_extra={'base_window': 777})
    with pytest.raises(ValueError, match='base_window'):
        pr.plan(str(src), str(sp), str(tmp_path / 'p.json'))


def test_variable_font_blocks_plan(tmp_path, monkeypatch):
    monkeypatch.setattr(ebpro_lint, 'font_check', lambda names: [dict(level='error', font='VarFont', message='Variable font')])
    src, sp, spec = fixture(tmp_path)
    with pytest.raises(ValueError, match='Lint errors'):
        pr.plan(str(src), str(sp), str(tmp_path / 'p.json'))
    assert not (tmp_path / 'p.json').exists()


def test_hidden_caption_lint():
    key = NS(part_type=33, text='', rect=(0, 0, 100, 40), _raw_payload=None)
    label = NS(part_type=21, text='返回', rect=(20, 10, 80, 30), _raw_payload=None)
    doc = NS(get_window=lambda w: NS(all_objects=[key, label]))
    spec = {'pages': [{'window': 1, 'items': [{'native': 0, 'style': {'flat_colors': ['#FFFFFF', '#EEEEEE']}}]}]}
    f = ebpro_lint.lint_spec(spec, doc)
    assert any(x['check'] == 'hidden_caption' for x in f)


def _slot(tag, addr, reg=105, width=6):
    return NS(tag_type=2, tag_name=tag, address_str=addr, reg_type=reg, data_width=width, addr_aux=2, device_name='S7')


def test_tag_slot_uses_project_address_pattern():
    tags = [NS(tag_name='A', reg_type=105, address_str='100', packed_type_32=14),
            NS(tag_name='B', reg_type=105, address_str='204', packed_type_32=14)]
    obj = NS(slots=[_slot('A', 'DBDn-100')])
    doc = NS(tags=tags, list_windows=lambda: [NS(all_objects=[obj])])
    s = rx.tag_slot(doc, 'B')
    assert s.address_str == 'DBDn-204' and s.tag_name == 'B' and s.data_width == 6
    with pytest.raises(ValueError, match='not in HMI tag library'):
        rx.tag_slot(doc, 'C')


def test_tag_slot_refuses_without_pattern():
    tags = [NS(tag_name='B', reg_type=111, address_str='204', packed_type_32=0)]
    doc = NS(tags=tags, list_windows=lambda: [])
    with pytest.raises(ValueError, match='No existing object'):
        rx.tag_slot(doc, 'B')


def test_binding_audit_flags_drift():
    tags = [NS(tag_name='A', reg_type=105, address_str='100', packed_type_32=14)]
    good, bad = NS(slots=[_slot('A', 'DBDn-100')]), NS(slots=[_slot('A', '900')])
    doc = NS(tags=tags, list_windows=lambda: [NS(slot_index=20, all_objects=[good, bad])])
    out = rx.binding_audit(doc)
    assert len(out) == 1 and out[0]['index'] == 1 and out[0]['problem'] == 'address differs from library'


def nav_fixture(tmp_path):
    d = EmtpDocument.new_blank(); b = ProjectBuilder(d)
    w = b.window(301, 'A', reset=True)
    w.add_function_key((10, 10, 100, 50), target_window=302, label='go')
    w.add_bit_switch('LB120', (20, 80, 140, 120), style=1, off_text='X', on_text='X')
    b.window(302, 'B', reset=True).add_text('x', (10, 10, 100, 40))
    src = tmp_path / 'n.emtp'; src.write_bytes(d.save()); return src


def test_drop_nav_and_move_out(tmp_path):
    src = nav_fixture(tmp_path)
    spec = {'schema': 'superebpro.restyle.v2', 'source_sha256': core.sha(src.read_bytes()), 'pages': [
        {'window': 301, 'items': [{'native': 0}], 'drop_nav': [1], 'move_out': [2], 'clear_overlay_bases': True},
        {'window': 302, 'items': [{'native': 0}, {'native': 1}, {'native': 2, 'source_window': 301}]}]}
    sp = tmp_path / 's.json'; core.write(sp, spec)
    r, a, doc, out = run(tmp_path, src, sp)
    rep = core.read(str(out) + '.build.json')
    assert rep['dropped_nav'][0]['target_window'] == 302 and rep['moved'] == [{'window': 301, 'index': 2}]
    assert len(doc.get_window(301).all_objects) == 1 and doc.get_window(302).all_objects[2].slots[0].address_str.endswith('120')


def test_drop_nav_refuses_plc_objects_and_unplaced_moves(tmp_path):
    src = nav_fixture(tmp_path)
    for page in ({'window': 301, 'items': [{'native': 0}, {'native': 1}], 'drop_nav': [2]},
                 {'window': 301, 'items': [{'native': 0}, {'native': 1}], 'move_out': [2]}):
        spec = {'schema': 'superebpro.restyle.v2', 'source_sha256': core.sha(src.read_bytes()), 'pages': [page]}
        sp = tmp_path / 's.json'; core.write(sp, spec)
        with pytest.raises(ValueError):
            pr.plan(str(src), str(sp), str(tmp_path / 'p.json'))


def option_fixture(tmp_path):
    from emtp_toolkit import CPartObject
    from emtp_toolkit.objects import CCharDouble
    src, sp, spec = fixture(tmp_path)
    return src


def test_word_set_guard_needs_option_list_and_known_value(tmp_path):
    src, sp, spec = fixture(tmp_path, [{'bound': {'kind': 'word_set', 'rect': [20, 140, 120, 180], 'slot_from': [301, 2], 'value': 1}}])
    with pytest.raises(ValueError, match='option list'):
        pr.plan(str(src), str(sp), str(tmp_path / 'p.json'))
    src, sp, spec = fixture(tmp_path, [{'bound': {'kind': 'word_set', 'rect': [20, 140, 120, 180], 'tag': 'X', 'value': 1}}])
    with pytest.raises(ValueError):
        pr.plan(str(src), str(sp), str(tmp_path / 'p2.json'))


def test_nav_key_needs_existing_target_and_no_address(tmp_path):
    src, sp, spec = fixture(tmp_path, [{'bound': {'kind': 'nav', 'rect': [20, 140, 120, 180], 'target_window': 302, 'text': 'go'}}])
    r, a, doc, out = run(tmp_path, src, sp)
    o = doc.get_window(301).all_objects[-1]
    assert o.type_params['target_window'] == 302 and all(s.address_str in ('', '0') and not s.tag_name for s in o.slots)
    for bad in ({'target_window': 777}, {'target_window': 302, 'slot_from': [301, 2]}):
        src, sp, spec = fixture(tmp_path, [{'bound': dict({'kind': 'nav', 'rect': [20, 140, 120, 180]}, **bad)}])
        with pytest.raises(ValueError):
            pr.plan(str(src), str(sp), str(tmp_path / 'x.json'))

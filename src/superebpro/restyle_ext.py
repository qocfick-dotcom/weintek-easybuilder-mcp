"""Restyle v2 extensions: units, skins, overlays, new bound objects, clocks, base windows.

Everything here is appearance or an explicitly declared new object. Retained
objects still go through project_restyle.assert_functional_equal; new objects
record their binding and are re-checked after the full readback.
"""
import copy
from . import project_builder as pb
from .core import absolute, sha

SKIN_PARTS = {23, 24, 25, 26, 27, 29, 30, 31, 32, 33}
SKIN_KEYS = {'kind', 'colors', 'border', 'radius', 'dot_colors', 'states'}
OVERLAY_KEYS = {'of', 'source_window', 'rect', 'texts', 'font_name', 'font_size', 'text_color', 'align', 'bg', 'divider', 'bold'}
BOUND_KEYS = {'kind', 'rect', 'tag', 'slot_from', 'clone_from', 'texts', 'text_colors', 'bg', 'value_map', 'default', 'value', 'text', 'skin_images', 'target_window',
              'font_name', 'font_size', 'text_color', 'align', 'bold', 'states', 'radius', 'border'}
CLOCK_KEYS = {'rect', 'parts', 'font_name', 'font_size', 'text_color', 'bg', 'label_color'}


class Units:
    def __init__(self, units):
        if units not in ('pt', 'px'): raise ValueError('units must be pt or px')
        self.units = units

    def font(self, v):
        pb.integer(v, 6, 96, 'font size')
        return max(8, round(v * 0.75)) if self.units == 'px' else v


def _register(doc, w, h, states, prefix='SEBP_V2'):
    from emtp_toolkit.skins import register_flat_skin
    return register_flat_skin(doc, w, h, states=states, group_prefix=prefix)


def _size(rect):
    l, t, r, b = rect; return r - l + 1, b - t + 1


def apply_skin(obj, skin, doc):
    """Bind a picture group to a retained object. Only appearance fields change."""
    pb.keys(skin, SKIN_KEYS, 'skin')
    if getattr(obj, 'part_type', None) not in SKIN_PARTS: raise ValueError('Skin not qualified for this subtype')
    if obj.part_type == 64: raise ValueError('Message display library shape cannot be flattened; use an overlay')
    n = obj.base.state_count; w, h = _size(obj.rect); kind = skin.get('kind', 'flat')
    radius = skin.get('radius', 4); pb.integer(radius, 0, 80, 'radius')
    if kind in ('flat', 'dot'):
        colors = skin.get('colors')
        if not isinstance(colors, list) or len(colors) != n: raise ValueError(f'skin colors must match state count {n}')
        for c in colors: pb.color(c)
        border = skin.get('border')
        if border is not None: pb.color(border)
        r = min(w, h) // 2 if kind == 'dot' else radius
        states = [dict(fill_color=c, border_color=border or c, border_width=1, corner_radius=r) for c in colors]
        group = _register(doc, w, h, states)
    elif kind == 'toggle':
        colors, dots = skin.get('colors'), skin.get('dot_colors')
        if n != 2 or not (isinstance(colors, list) and isinstance(dots, list) and len(colors) == len(dots) == 2):
            raise ValueError('toggle skin needs a 2-state object, 2 colors and 2 dot_colors')
        for c in colors + dots: pb.color(c)
        border = skin.get('border') or colors[0]; pb.color(border)
        states = [dict(fill_color=c, border_color=border if k == 0 else d, border_width=1, corner_radius=radius,
                       dot_color=d, dot_side='left', dot_radius=6, dot_margin=16) for k, (c, d) in enumerate(zip(colors, dots))]
        group = _register(doc, w, h, states)
    elif kind == 'images':
        imgs = skin.get('states')
        if not isinstance(imgs, list) or len(imgs) != n: raise ValueError(f'image skin needs {n} state images')
        data = []
        for s in imgs:
            pb.keys(s, {'path', 'sha256'}, 'skin image'); raw = absolute(s['path']).read_bytes()
            if sha(raw) != s['sha256']: raise ValueError('Skin image changed')
            data.append(raw)
        group = doc.import_picture_group(data, group_name='SEBP_V2_IMG_' + sha(b''.join(data))[:16])
    else:
        raise ValueError('Unknown skin kind')
    obj.bind_picture_group(group.group_guid, state_count=n)


# ----------------------------------------------------------------- tag slots
def tag_slot(doc, tag, alternatives=None):
    """Build an address slot for a tag-library entry, using the address pattern
    that existing objects in this project already use for the same register
    code, packed type and width. Refuses when no consistent pattern exists."""
    lib = {t.tag_name: t for t in doc.tags}
    if tag not in lib: raise ValueError(f'Tag not in HMI tag library: {tag}')
    t = lib[tag]; patterns = {}
    for w in doc.list_windows():
        for o in w.all_objects:
            for s in getattr(o, 'slots', None) or []:
                ref = lib.get(s.tag_name) if s.tag_type == 2 else None
                if ref is None or ref.reg_type != t.reg_type or ref.packed_type_32 != t.packed_type_32: continue
                if s.address_str.endswith(ref.address_str) and s.reg_type == ref.reg_type:
                    key = (s.address_str[:-len(ref.address_str)], s.data_width, s.addr_aux, s.device_name)
                    patterns.setdefault(key, [s, 0])[1] += 1
    if not patterns: raise ValueError(f'No existing object uses a register like {tag}; bind it once in EBPro first')
    # the pattern the project uses most often for this register/type
    key = max(patterns, key=lambda k: patterns[k][1])
    s = copy.deepcopy(patterns[key][0]); s.tag_name = t.tag_name; s.address_str = key[0] + t.address_str
    if alternatives is not None:
        alternatives.extend(dict(prefix=k[0], data_width=k[1], uses=v[1]) for k, v in patterns.items() if k != key)
    return s


def binding_audit(doc):
    """Objects whose stored address no longer matches the tag library."""
    lib = {t.tag_name: t for t in doc.tags}; out = []
    for w in doc.list_windows():
        for i, o in enumerate(w.all_objects):
            for k, s in enumerate(getattr(o, 'slots', None) or []):
                if s.tag_type != 2 or not s.tag_name: continue
                t = lib.get(s.tag_name)
                if t is None:
                    if s.device_name in ('', 'Local HMI') or not s.device_name: continue   # HMI system tags
                    out.append(dict(window=w.slot_index, index=i, slot=k, tag=s.tag_name, problem='tag missing from library'))
                elif not s.address_str.endswith(t.address_str) and s.address_str != t.tag_name:
                    out.append(dict(window=w.slot_index, index=i, slot=k, tag=s.tag_name, object_address=s.address_str,
                                    library_address=t.address_str, problem='address differs from library'))
    return out


# ------------------------------------------------------------- new objects
def _lamp_frame(obj, color):
    """Word/bit lamps draw a frame 1-2 px outside their rect in state colors."""
    obj.base.state_colors = [(pb.color(color), pb.color(color))] * len(obj.base.state_colors)


def make_overlay(item, doc, original, wid, U):
    from emtp_toolkit import CPartObject
    pb.keys(item, OVERLAY_KEYS, 'overlay')
    src_w = item.get('source_window', wid); src = original.get_window(src_w)
    pb.integer(item.get('of'), 0, len(src.all_objects) - 1, 'overlay of')
    o = src.all_objects[item['of']]
    if not getattr(o, 'slots', None): raise ValueError('Overlay source has no binding')
    mode = item.get('texts', 'own')
    if mode == 'label':
        if not o.use_label_lib: raise ValueError('texts=label needs a label-library source')
        texts = list(doc.find_label(o.label_lib_name).texts[0])
    elif mode == 'own':
        texts = [l.text for l in o.base.state_labels]
    else:
        raise ValueError('texts must be own or label')
    texts = [t if t.strip() else ' ' for t in texts]
    rect = item.get('rect', list(o.rect)); pb.rect(rect, *doc.screen_resolution)
    bg = item.get('bg', '#FFFFFF'); color = item.get('text_color', '#000000')
    ov = CPartObject.make_word_lamp('LW100', tuple(rect), state_texts=texts, font_name=item.get('font_name', '微软雅黑'),
                                    font_size=U.font(item.get('font_size', 14)), state_text_colors=[pb.color(color)] * len(texts),
                                    align=item.get('align', 0), bold=bool(item.get('bold', False)))
    ov.slots[0] = copy.deepcopy(o.slots[0])
    divider = item.get('divider')
    w, h = _size(rect)
    group = _register(doc, w, h, [dict(fill_color=bg, border_color=bg, border_width=1, corner_radius=0,
                                       bottom_shadow_color=divider)] * len(texts))
    ov.bind_picture_group(group.group_guid, state_count=len(texts)); _lamp_frame(ov, bg)
    return ov, dict(kind='overlay', source=[src_w, item['of']], binding=o.slots[0].tag_name or o.slots[0].address_str, states=len(texts))


def _image_group(doc, imgs, n):
    if not isinstance(imgs, list) or len(imgs) != n: raise ValueError(f'skin_images needs {n} states')
    data = []
    for s_ in imgs:
        pb.keys(s_, {'path', 'sha256'}, 'skin image'); raw = absolute(s_['path']).read_bytes()
        if sha(raw) != s_['sha256']: raise ValueError('Skin image changed')
        data.append(raw)
    return doc.import_picture_group(data, group_name='SEBP_V2_IMG_' + sha(b''.join(data))[:16])


def make_bound(item, doc, original, U):
    from emtp_toolkit import CPartObject
    pb.keys(item, BOUND_KEYS, 'bound'); kind = item.get('kind')
    rect = item.get('rect'); pb.rect(rect, *doc.screen_resolution)
    if kind == 'nav':
        # pure page switch: no PLC/HMI address, target must exist
        if 'tag' in item or 'slot_from' in item: raise ValueError('nav takes no address')
        tw = item.get('target_window')
        if not isinstance(tw, int) or doc.get_window(tw) is None: raise ValueError('nav target_window must be an existing window')
        o = CPartObject.make_function_key(tuple(rect), target_window=tw, label=item.get('text', ' ') or ' ', font_name=item.get('font_name', '微软雅黑'),
                                          font_size=U.font(item.get('font_size', 14)), text_color=pb.color(item.get('text_color', '#000000')))
        w_, h_ = _size(rect)
        g = _image_group(doc, item['skin_images'], 2) if item.get('skin_images') else             _register(doc, w_, h_, [dict(fill_color=item.get('bg', '#FFFFFF'), border_color=item.get('bg', '#FFFFFF'), border_width=1, corner_radius=4)] * 2)
        o.bind_picture_group(g.group_guid, state_count=2)
        return o, dict(kind='bound:nav', binding=None, target_window=tw)
    if ('tag' in item) == ('slot_from' in item): raise ValueError('bound needs exactly one of tag / slot_from')
    if 'tag' in item:
        slot = tag_slot(doc, item['tag'])
    else:
        sw, si = item['slot_from']; src = original.get_window(sw)
        if src is None: raise ValueError('slot_from window missing')
        pb.integer(si, 0, len(src.all_objects) - 1, 'slot_from index')
        s0 = getattr(src.all_objects[si], 'slots', None)
        if not s0: raise ValueError('slot_from object has no binding')
        slot = copy.deepcopy(s0[0])
    font = item.get('font_name', '微软雅黑'); size = U.font(item.get('font_size', 14))
    bg = item.get('bg', '#FFFFFF'); w, h = _size(rect); radius = item.get('radius', 4)
    if kind == 'word_lamp':
        vm = item.get('value_map'); default = item.get('default')
        if not isinstance(vm, dict) or not isinstance(default, dict): raise ValueError('word_lamp needs value_map and default')
        n = max(int(k) for k in vm) + 1 if vm else 1
        if n > 256: raise ValueError('word_lamp value range too large')
        st = [vm.get(str(i), default) for i in range(n)]
        for s in st: pb.keys(s, {'text', 'color', 'bg'}, 'word_lamp state')
        o = CPartObject.make_word_lamp('LW100', tuple(rect), state_texts=[s['text'] for s in st], font_name=font, font_size=size,
                                       state_text_colors=[pb.color(s['color']) for s in st], align=item.get('align', 1),
                                       bold=bool(item.get('bold', False)))
        o.slots[0] = slot
        g = _image_group(doc, item['skin_images'], n) if item.get('skin_images') else             _register(doc, w, h, [dict(fill_color=s['bg'], border_color=s['bg'], border_width=1, corner_radius=radius) for s in st])
        o.bind_picture_group(g.group_guid, state_count=n); _lamp_frame(o, st[0]['bg'])
    elif kind == 'bit_lamp':
        st = item.get('states')
        if not isinstance(st, list) or len(st) != 2: raise ValueError('bit_lamp needs 2 states')
        for s in st: pb.keys(s, {'text', 'color', 'bg'}, 'bit_lamp state')
        o = CPartObject.make_bit_lamp('LB100', tuple(rect), off_text=st[0]['text'], on_text=st[1]['text'], font_name=font,
                                      font_size=size, state_text_colors=[pb.color(s['color']) for s in st], bold=bool(item.get('bold', False)))
        if slot.reg_type not in (111, 246) and not slot.device_name.startswith('Local'):
            raise ValueError('bit_lamp needs a bit tag')
        o.slots[0] = slot
        g = _image_group(doc, item['skin_images'], 2) if item.get('skin_images') else             _register(doc, w, h, [dict(fill_color=s['bg'], border_color=s['bg'], border_width=1, corner_radius=radius) for s in st])
        o.bind_picture_group(g.group_guid, state_count=2); _lamp_frame(o, st[0]['bg'])
    elif kind == 'numeric_display':
        cw, ci = item.get('clone_from', [None, None]); src = original.get_window(cw) if cw is not None else None
        if src is None: raise ValueError('numeric_display needs clone_from [window, index] of a display with the same data type')
        ref = src.all_objects[ci]
        if getattr(ref, 'part_type', None) != 30 or getattr(ref, '_raw_payload', None) is not None:
            raise ValueError('clone_from must be a parsed numeric display')
        if ref.slots[0].reg_type != slot.reg_type: raise ValueError('clone_from data type differs from tag')
        o = copy.deepcopy(ref); o.rect = tuple(rect)
        lab = o.base.state_labels[0]; lab.font_name = font; lab.font_size = size; lab.text_color = pb.color(item.get('text_color', '#000000'))
        if 'align' in item: raise ValueError('numeric display alignment is part of its format; not editable')
        o._recompute_label_positions(); o.slots[0] = slot
        g = _register(doc, w, h, [dict(fill_color=bg, border_color=item.get('border', bg), border_width=1, corner_radius=radius)])
        o.bind_picture_group(g.group_guid, state_count=1)
    elif kind == 'word_set':
        # New PLC write. Guard: the address must come from an existing option list of
        # the project (slot_from) and the value must be one of that list's own values,
        # so the button can only do what the existing control already does.
        if 'slot_from' not in item: raise ValueError('word_set must copy its address from an existing option list (slot_from)')
        sw, si = item['slot_from']; ref = original.get_window(sw).all_objects[si]
        if getattr(ref, 'part_type', None) != 64 or not getattr(ref, 'option_items', None):
            raise ValueError('word_set source must be an option list')
        allowed = [float(x.data) for x in ref.option_items]
        v = item.get('value')
        if not isinstance(v, (int, float)) or float(v) not in allowed: raise ValueError(f'word_set value must be one of the option list values {allowed}')
        o = CPartObject.make_word_set('LW100', tuple(rect), value=float(v), mode=1, label=item.get('text', ' ') or ' ', font_name=font, font_size=size,
                                      text_color=pb.color(item.get('text_color', '#000000')), align=item.get('align', 1), bold=bool(item.get('bold', False)))
        o.slots[0] = slot
        imgs = item.get('skin_images')
        if imgs:
            if len(imgs) != 2: raise ValueError('word_set skin_images needs 2 states')
            data = []
            for s_ in imgs:
                pb.keys(s_, {'path', 'sha256'}, 'skin image'); raw = absolute(s_['path']).read_bytes()
                if sha(raw) != s_['sha256']: raise ValueError('Skin image changed')
                data.append(raw)
            g = doc.import_picture_group(data, group_name='SEBP_V2_WS_' + sha(b''.join(data))[:16])
        else:
            g = _register(doc, w, h, [dict(fill_color=bg, border_color=item.get('border', bg), border_width=1, corner_radius=radius)] * 2)
        o.bind_picture_group(g.group_guid, state_count=2)
        return o, dict(kind='bound:word_set', binding=slot.tag_name or slot.address_str, address=slot.address_str, reg_type=slot.reg_type, value=float(v), writes_plc=True)
    else:
        raise ValueError('bound kind must be word_lamp, bit_lamp, numeric_display, word_set or nav')
    return o, dict(kind='bound:' + kind, binding=slot.tag_name or slot.address_str, address=slot.address_str, reg_type=slot.reg_type)


def make_clock(item, doc, U):
    from emtp_toolkit import CPartObject, SYS_ADDR_RTC_HOUR, SYS_ADDR_RTC_MIN, SYS_ADDR_RTC_YEAR, SYS_ADDR_RTC_MONTH, SYS_ADDR_RTC_DAY
    pb.keys(item, CLOCK_KEYS, 'clock'); l, t, r, b = item['rect']; pb.rect(item['rect'], *doc.screen_resolution)
    font = item.get('font_name', 'Arial'); size = U.font(item.get('font_size', 24)); col = pb.color(item.get('text_color', '#000000'))
    bg = pb.color(item.get('bg', '#FFFFFF')); lc = pb.color(item.get('label_color', item.get('text_color', '#000000')))
    parts = item.get('parts', 'hm'); objs = []
    if parts == 'hm':
        cw = (r - l) // 9; hw = (r - l - cw) // 2
        objs.append(CPartObject.make_numeric_display(SYS_ADDR_RTC_HOUR, (l, t, l + hw, b), int_digits=2, font_name=font, font_size=size,
                                                     text_color=col, bg_color=bg, flat=True, align=2))
        objs.append(CPartObject.make_text(':', (l + hw, t, l + hw + cw, b), font_name=font, font_size=size, text_color=col, align=1))
        m = CPartObject.make_word_lamp(SYS_ADDR_RTC_MIN, (l + hw + cw, t, r, b), state_texts=[f'{i:02d}' for i in range(60)],
                                       font_name=font, font_size=size, state_text_colors=[col] * 60, align=0)
        w_, h_ = _size((l + hw + cw, t, r, b))
        g = _register(doc, w_, h_, [dict(fill_color='#%06X' % int.from_bytes(bg.to_bytes(3, 'little'), 'big'),
                                          border_color='#%06X' % int.from_bytes(bg.to_bytes(3, 'little'), 'big'), border_width=1, corner_radius=0)] * 60)
        m.bind_picture_group(g.group_guid, state_count=60); m.base.state_colors = [(bg, bg)] * len(m.base.state_colors)
        objs.append(m)
    elif parts == 'date':
        span = (r - l) // 8
        for k, (addr, d, lab) in enumerate([(SYS_ADDR_RTC_YEAR, 4, '年'), (SYS_ADDR_RTC_MONTH, 2, '月'), (SYS_ADDR_RTC_DAY, 2, '日')]):
            x = l + [0, 3, 5][k] * span; wd = [2, 1, 1][k] * span
            objs.append(CPartObject.make_numeric_display(addr, (x, t, x + wd, b), int_digits=d, font_name=font, font_size=size,
                                                         text_color=col, bg_color=bg, flat=True, align=0))
            objs.append(CPartObject.make_text(lab, (x + wd, t, x + wd + span - 1, b), font_name='微软雅黑', font_size=size, text_color=lc, align=0))
    else:
        raise ValueError('clock parts must be hm or date')
    return objs, dict(kind='clock:' + parts, binding='HMI RTC system registers')


def set_base_window(doc, wid, base):
    w = doc.get_window(wid)
    if w is None: raise ValueError('base_window target missing')
    if base != 0:
        if doc.get_window(base) is None: raise ValueError('base_window must be 0 or an existing window')
    before = w.attr_8; w.attr_8 = base
    return dict(window=wid, base_window_before=before, base_window_after=base)


def is_nav_only(o):
    """Function key whose only action is switching windows: no PLC/HMI address in any slot."""
    if getattr(o, 'part_type', None) != 33 or getattr(o, '_raw_payload', None) is not None: return False
    if not isinstance(getattr(o, 'type_params', None), dict) or o.type_params.get('target_window') in (None, 0): return False
    return all(s.address_str in ('', '0') and not s.tag_name for s in o.slots)


def clear_overlay_bases(doc, wid):
    w = doc.get_window(wid); before = [w.attr_10, w.attr_12, w.attr_14, w.attr_16]
    w.attr_10 = w.attr_12 = w.attr_14 = w.attr_16 = 0
    return dict(window=wid, overlay_bases_before=before, overlay_bases_after=[0, 0, 0, 0])

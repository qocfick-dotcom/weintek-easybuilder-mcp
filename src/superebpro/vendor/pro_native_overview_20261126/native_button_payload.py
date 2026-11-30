"""Offline candidates derived from the native LW100/write-42 button.

encode(items, token) -> (bytes, manifest). Each item supplies address, x, y,
width, height, text, value; optional font_name/pro_size/color default to the
captured 仿宋/16/#000000. Target 微软雅黑/11 is also allowed. Both native states
receive the same text/style. Address length, value changes, resized frames and
new text/style remain candidates until Pro runtime verification. Existing
shape flags, action configuration, trigger phase and opaque suffix are retained.
No clipboard, UI, project, controller or file-writing operations are used.
"""
import json
import math
import struct

from native_numeric_payload import ROOT, DECL, REF, require, sha
from native_text_metrics import measure_text
from native_wordlamp_variant_payload import _cstring, _read_string, _rgb

SOURCE_ROOT = ROOT.parent / 'pro_native_probe_20261126'
SOURCE_NAME = 'button_lw100_42.bin'
CAPTURES = {
    SOURCE_NAME: 'dbfaf9874b4158f2c016bea4e387695b8a59aa012303f005b76ee910157b88fb',
    'button_ui_moved.bin': 'dbb89cddc795250001d1cf5ac1269b16533d60b1eb9bce3260eaeed8b2da2ab4',
}
STATE_COUNT = 2
SUFFIX_LEN = 5043
FONT_SIZES = {('仿宋', 16), ('微软雅黑', 11)}


def _body_layout(data, start=0):
    require(0 <= start and start+110 <= len(data), 'Truncated button prefix')
    address, address_end = _read_string(data, start+106)
    require(len(address) in (3, 4) and all('0' <= c <= '9' for c in address),
            'Only three/four ASCII address digits are supported')
    constant_offset = address_end+171
    bbox_offset = address_end+268
    text_start = address_end+331
    require(text_start <= len(data), 'Truncated button configuration')
    cursor = text_start
    for _ in range(STATE_COUNT):
        _, font_start = _read_string(data, cursor)
        _, font_end = _read_string(data, font_start)
        cursor = font_end+16
        require(cursor <= len(data), 'Truncated button font tail')
    end = cursor+SUFFIX_LEN
    require(end <= len(data), 'Truncated opaque button suffix')
    return dict(address=address, address_end=address_end, constant_offset=constant_offset,
                bbox_offset=bbox_offset, text_start=text_start, suffix_start=cursor, end=end)


def parse_body(body):
    require(len(body) > 0 and body[0] == 0x1a, 'Expected native button subtype 0x1A')
    layout = _body_layout(body)
    require(layout['end'] == len(body), 'Unparsed button body bytes')
    value = struct.unpack_from('<d', body, layout['constant_offset'])[0]
    require(math.isfinite(value), 'Nonfinite button constant')
    bbox = list(struct.unpack_from('<4i', body, layout['bbox_offset']))
    states, cursor = [], layout['text_start']
    for index in range(STATE_COUNT):
        text, font_start = _read_string(body, cursor)
        font, font_end = _read_string(body, font_start)
        require((font, body[font_end]) in FONT_SIZES, 'Unsupported button font/size')
        states.append(dict(state=index, text=text, font=font, pro_size=body[font_end],
            text_body_offset=cursor, font_end_body_offset=font_end,
            anchor_body_offset=font_end+1, rgb_body_offset=font_end+9,
            anchor=list(struct.unpack_from('<2i', body, font_end+1)),
            color='#'+body[font_end+9:font_end+12].hex().upper(),
            preserved_font_tail_hex=body[font_end+12:font_end+16].hex()))
        cursor = font_end+16
    return dict(address=layout['address'], address_end_body_offset=layout['address_end'],
        value=value, constant_body_offset=layout['constant_offset'],
        bbox=bbox, bbox_body_offset=layout['bbox_offset'], text_body_offset=layout['text_start'],
        states=states, body_bytes=len(body), unchanged_suffix_start=cursor,
        unchanged_suffix_sha256=sha(body[cursor:]))


def load_capture(name=SOURCE_NAME):
    require(name in CAPTURES, 'Unknown button capture')
    path = SOURCE_ROOT/name
    data = path.read_bytes()
    meta = json.loads(path.with_suffix('.bin.json').read_text(encoding='utf-8-sig'))
    require(len(data) == meta['bytes'] == 5682 and sha(data) == meta['sha256'] == CAPTURES[name],
            'Button capture changed')
    require(data[103:120] == DECL and struct.unpack_from('<H', data, 101)[0] == 1,
            'Expected one captured CPartObject')
    parsed = parse_body(data[120:])
    require(parsed['address'] == '100' and parsed['value'] == 42.0
            and parsed['unchanged_suffix_start'] == 519, 'Unexpected button action/layout')
    require(list(struct.unpack_from('<4i', data, 24)) == parsed['bbox'], 'Header/body bbox differ')
    require(parsed['bbox'][2]-parsed['bbox'][0]+1 == 143
            and parsed['bbox'][3]-parsed['bbox'][1]+1 == 64, 'Source button size changed')
    for state in parsed['states']:
        require(state['text'] == '写入42' and state['font'] == '仿宋'
                and state['pro_size'] == 16 and state['color'] == '#000000'
                and state['anchor'] == [parsed['bbox'][0]+38, parsed['bbox'][1]+21],
                'Unexpected source button label')
    require(data[677:5285] == struct.pack('<iiB', 607, 250, 0)*512,
            'Captured auxiliary array changed')
    return data


def _assert_preserved(body, parsed, original, base):
    # Normalize the changed address length before comparing the fixed prefix.
    prefix = (body[:106] + original[106:base['address_end_body_offset']]
              + body[parsed['address_end_body_offset']:parsed['text_body_offset']])
    require(len(prefix) == base['text_body_offset'], 'Button prefix normalization failed')
    allowed = set(range(base['constant_body_offset'], base['constant_body_offset']+8))
    allowed.update(range(base['bbox_body_offset'], base['bbox_body_offset']+16))
    require(all(a == b or i in allowed for i, (a, b) in
                enumerate(zip(original[:base['text_body_offset']], prefix))),
            'Unknown button configuration changed')
    for state, old in zip(parsed['states'], base['states']):
        end, old_end = state['font_end_body_offset'], old['font_end_body_offset']
        require(body[end+12:end+16] == original[old_end+12:old_end+16],
                'Unknown state font tail changed')
    require(body[parsed['unchanged_suffix_start']:] == original[base['unchanged_suffix_start']:],
            'Opaque button suffix or auxiliary coordinates changed')


def _center(bbox, metric):
    width, height = bbox[2]-bbox[0]+1, bbox[3]-bbox[1]+1
    tw, th = metric['bbox_size']['width'], metric['bbox_size']['height']
    require(tw <= width and th <= height, 'Button caption does not fit')
    return [bbox[0]+(width-tw+1)//2, bbox[1]+(height-th+1)//2]


def encode(items, token):
    require(isinstance(items, (list, tuple)) and 1 <= len(items) <= 32,
            'Use 1..32 button items')
    require(type(token) is int and 0 <= token <= 0xffffffff, 'Invalid copy token')
    source = load_capture()
    original = source[120:]
    base = parse_body(original)
    cache = {}

    def metric(font, size, text):
        key = (font, size, text)
        if key not in cache:
            cache[key] = measure_text(font, size, text)
        result = cache[key]
        require(result['exact_font_name_match'], 'GDI resolved a different button font')
        return result

    for state in base['states']:
        require(_center(base['bbox'], metric(state['font'], state['pro_size'], state['text']))
                == state['anchor'], 'GDI model cannot reconstruct source button anchors')
    bodies, manifest = [], []
    for item in items:
        require(isinstance(item, dict), 'Each button item must be a dictionary')
        address, text, value = item['address'], item['text'], item['value']
        require(isinstance(address, str) and len(address) in (3, 4)
                and all('0' <= c <= '9' for c in address), 'Use three/four ASCII address digits')
        require(type(value) in (int, float) and math.isfinite(value)
                and 0 <= value <= 32767 and float(value).is_integer(),
                'Candidate constants must be whole numbers in 0..32767')
        x, y, width, height = [item[k] for k in ('x', 'y', 'width', 'height')]
        require(all(type(v) is int for v in (x, y, width, height))
                and x >= 0 and y >= 0 and width >= 2 and height >= 2
                and x+width <= 1024 and y+height <= 600, 'Button outside canvas')
        font, size = item.get('font_name', '仿宋'), item.get('pro_size', 16)
        require(type(size) is int and (font, size) in FONT_SIZES, 'Unsupported button font/size')
        text_record, font_record = _cstring(text), _cstring(font)
        rgb = _rgb(item.get('color', '#000000'))
        color = '#'+rgb.hex().upper()
        measured = metric(font, size, text)
        bbox = [x, y, x+width-1, y+height-1]
        anchor = _center(bbox, measured)
        address_record = _cstring(address)
        address_end = 106+len(address_record)
        constant_offset, bbox_offset, text_start = address_end+171, address_end+268, address_end+331
        prefix = bytearray(original[:106]+address_record
                           + original[base['address_end_body_offset']:base['text_body_offset']])
        require(len(prefix) == text_start, 'Changed-address prefix size mismatch')
        struct.pack_into('<d', prefix, constant_offset, float(value))
        struct.pack_into('<4i', prefix, bbox_offset, *bbox)
        records = []
        for old in base['states']:
            end = old['font_end_body_offset']
            records.append(text_record+font_record+bytes([size])+struct.pack('<2i', *anchor)
                           +rgb+original[end+12:end+16])
        body = bytes(prefix)+b''.join(records)+original[base['unchanged_suffix_start']:]
        parsed = parse_body(body)
        _assert_preserved(body, parsed, original, base)
        require(parsed['address'] == address and parsed['value'] == float(value)
                and parsed['bbox'] == bbox, 'Button action/geometry readback failed')
        for state in parsed['states']:
            require(state['text'] == text and state['font'] == font and state['pro_size'] == size
                    and state['color'] == color and state['anchor'] == anchor, 'Button label readback failed')
        entry = dict(item)
        entry.update(kind='button', address=address, value=float(value), bbox=bbox,
                     body_bytes=len(body), states=parsed['states'], font_name=font,
                     pro_size=size, color=color, device='Local HMI', write_address='LW'+address,
                     constant_body_offset=constant_offset, bbox_body_offset=bbox_offset,
                     unchanged_suffix_start=parsed['unchanged_suffix_start'], metrics=measured,
                     source_file=str(SOURCE_ROOT/SOURCE_NAME), source_sha256=CAPTURES[SOURCE_NAME],
                     validation_status='candidate_pending_pro_runtime',
                     trigger_phase='unknown_preserved_from_source',
                     native_style_and_action_configuration='preserved_except_candidate_constant',
                     candidate_features=['address_length_and_target', 'float64_constant',
                                         'frame_size', 'two_state_caption_font_color_and_center_anchors'])
        bodies.append(body)
        manifest.append(entry)
    union = [min(o['bbox'][0] for o in manifest), min(o['bbox'][1] for o in manifest),
             max(o['bbox'][2] for o in manifest), max(o['bbox'][3] for o in manifest)]
    header = bytearray(source[:103])
    struct.pack_into('<I', header, 2, token)
    struct.pack_into('<H', header, 101, len(items))
    struct.pack_into('<4i', header, 24, *union)
    allowed_header = set(range(2, 6)) | set(range(24, 40)) | {101, 102}
    require(all(a == b or i in allowed_header for i, (a, b) in enumerate(zip(source[:103], header))),
            'Unknown button container header changed')
    out = bytearray(header)
    for i, body in enumerate(bodies):
        out.extend(DECL if i == 0 else REF)
        out.extend(body)
    cursor = 103
    for i, entry in enumerate(manifest):
        marker = DECL if i == 0 else REF
        require(out[cursor:cursor+len(marker)] == marker, 'Invalid button class reference')
        start = cursor+len(marker)
        end = _body_layout(out, start)['end']
        body = bytes(out[start:end])
        parsed = parse_body(body)
        _assert_preserved(body, parsed, original, base)
        require(parsed['address'] == entry['address'] and parsed['value'] == entry['value']
                and parsed['bbox'] == entry['bbox'] and parsed['states'] == entry['states']
                and len(body) == entry['body_bytes'], 'Variable-length button batch readback failed')
        cursor = end
    require(cursor == len(out), 'Unparsed button batch bytes')
    require(struct.unpack_from('<H', out, 101)[0] == len(items)
            and list(struct.unpack_from('<4i', out, 24)) == union, 'Button header readback failed')
    return bytes(out), manifest


def verify_captured_round_trips():
    checks = []
    for name in CAPTURES:
        data = load_capture(name)
        parsed = parse_body(data[120:])
        bb, state = parsed['bbox'], parsed['states'][0]
        item = dict(address=parsed['address'], value=parsed['value'], x=bb[0], y=bb[1],
                    width=bb[2]-bb[0]+1, height=bb[3]-bb[1]+1, text=state['text'],
                    font_name=state['font'], pro_size=state['pro_size'], color=state['color'])
        rebuilt, _ = encode([item], struct.unpack_from('<I', data, 2)[0])
        require(rebuilt == data, 'Button capture exact reconstruction failed: '+name)
        checks.append(dict(sample=name, exact_byte_match=True))
    return checks

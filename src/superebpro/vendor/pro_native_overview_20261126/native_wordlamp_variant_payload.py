"""Restricted, offline four-state WordLamp variants derived from capture 18.

encode(items, token) returns (payload_bytes, JSON-serializable_manifest).
Each item supplies address (four ASCII digits), x, y, width, height,
captions (exactly four strings), colors (exactly four #RRGGBB strings), and
optionally font_name='微软雅黑', pro_size=9, text_align='center' or 'left'.

Only the captured regular font and size are enabled. Centering uses the
empirical GDI bbox model and matches all four original anchors exactly.
Left alignment changes only anchor X to x+1; it does not decode or change
the native alignment flags. New captions, frame sizes and left alignment
are candidates requiring Pro runtime verification. No file writes, UI,
clipboard, project, network or controller operations are performed here.
"""
import struct

from native_numeric_payload import DECL, REF, require, sha
from native_text_metrics import measure_text
from native_wordlamp_payload import (
    SOURCE_NAME, SOURCE_SHA, load_source as _load_captured_source,
)

PREFIX_LEN = 416
SOURCE_SUFFIX_START = 570
SUFFIX_LEN = 5997 - SOURCE_SUFFIX_START
STATE_COUNT = 4
FONT_NAME = '微软雅黑'
PRO_SIZE = 9


def _cstring(value):
    require(isinstance(value, str) and 1 <= len(value) <= 120,
            'Use 1..120 characters per short Unicode CString')
    require(all(32 <= ord(c) <= 0xffff and not 0xd800 <= ord(c) <= 0xdfff
                and c.isprintable() for c in value),
            'Only printable, single-line BMP text is supported')
    return b'\xff\xfe\xff' + bytes([len(value)]) + value.encode('utf-16le')


def _read_string(data, offset):
    require(0 <= offset and offset + 4 <= len(data), 'Truncated CString header')
    require(data[offset:offset+3] == b'\xff\xfe\xff', 'Expected short Unicode CString')
    count = data[offset+3]
    require(1 <= count <= 120, 'Unsupported CString length')
    end = offset + 4 + count * 2
    require(end <= len(data), 'Truncated CString text')
    value = data[offset+4:end].decode('utf-16le')
    require(_cstring(value) == data[offset:end], 'Unsupported CString encoding')
    return value, end


def _rgb(value):
    require(isinstance(value, str) and len(value) == 7 and value[0] == '#'
            and all(c in '0123456789abcdefABCDEF' for c in value[1:]),
            'Expected #RRGGBB color')
    return bytes.fromhex(value[1:])


def _record_end(data, start):
    """Delimit a variable-length body without using a manifest byte count."""
    require(start >= 0 and start + PREFIX_LEN <= len(data), 'Truncated WordLamp prefix')
    cursor = start + PREFIX_LEN
    for _ in range(STATE_COUNT):
        _, font_start = _read_string(data, cursor)
        _, font_end = _read_string(data, font_start)
        cursor = font_end + 16
        require(cursor <= len(data), 'Truncated state font tail')
    end = cursor + SUFFIX_LEN
    require(end <= len(data), 'Truncated WordLamp suffix')
    return end


def parse_body(body):
    """Parse only this captured four-state layout, with dynamic label lengths."""
    require(len(body) >= PREFIX_LEN and body[0] == 0x18, 'Expected WordLamp subtype 0x18')
    address, address_end = _read_string(body, 106)
    require(address_end == 118 and len(address) == 4
            and all('0' <= c <= '9' for c in address), 'Expected four ASCII address digits')
    require(_record_end(body, 0) == len(body), 'Unparsed WordLamp body bytes')
    bbox = list(struct.unpack_from('<4i', body, 353))
    cursor, states = PREFIX_LEN, []
    for state_no in range(STATE_COUNT):
        caption, font_start = _read_string(body, cursor)
        font, font_end = _read_string(body, font_start)
        require(font == FONT_NAME and body[font_end] == PRO_SIZE,
                'Only captured regular 微软雅黑 size 9 is enabled')
        states.append(dict(
            state=state_no, text=caption, font=font, pro_size=body[font_end],
            text_body_offset=cursor, font_end_body_offset=font_end,
            anchor_body_offset=font_end+1, rgb_body_offset=font_end+9,
            anchor=list(struct.unpack_from('<2i', body, font_end+1)),
            color='#'+body[font_end+9:font_end+12].hex().upper(),
            preserved_font_tail_hex=body[font_end+12:font_end+16].hex(),
        ))
        cursor = font_end + 16
    return dict(address=address, bbox=bbox, states=states,
                body_bytes=len(body), unchanged_suffix_start=cursor,
                unchanged_suffix_sha256=sha(body[cursor:]))


def _geometry(item):
    values = [item[k] for k in ('x', 'y', 'width', 'height')]
    require(all(type(v) is int for v in values), 'Geometry must use integer pixels')
    x, y, width, height = values
    require(width >= 2 and height >= 2 and x >= 0 and y >= 0
            and x+width <= 1024 and y+height <= 600, 'WordLamp outside canvas')
    return [x, y, x+width-1, y+height-1]


def _anchor(bbox, metric, alignment):
    width, height = bbox[2]-bbox[0]+1, bbox[3]-bbox[1]+1
    tw, th = metric['bbox_size']['width'], metric['bbox_size']['height']
    require(tw <= width and th <= height, 'State caption does not fit the frame')
    # Positive integer ceiling, reproducing the captured odd vertical margin.
    dy = (height-th+1)//2
    if alignment == 'center':
        dx = (width-tw+1)//2
    else:
        require(alignment == 'left' and tw+1 <= width,
                'Left-anchor candidate requires one pixel of horizontal inset')
        dx = 1
    return [bbox[0]+dx, bbox[1]+dy]


def _assert_preserved(body, parsed, original, base):
    allowed_prefix = set(range(110, 118)) | set(range(353, 369))
    require(all(a == b or i in allowed_prefix for i, (a, b) in
                enumerate(zip(original[:PREFIX_LEN], body[:PREFIX_LEN]))),
            'Unexpected WordLamp fixed-prefix mutation')
    for state, old_state in zip(parsed['states'], base['states']):
        end, old_end = state['font_end_body_offset'], old_state['font_end_body_offset']
        require(body[end+12:end+16] == original[old_end+12:old_end+16],
                'Unknown four-byte state font tail changed')
    require(body[parsed['unchanged_suffix_start']:] == original[SOURCE_SUFFIX_START:],
            'Unknown suffix or 512 auxiliary coordinate entries changed')


def encode(items, token):
    """Build candidates; unknown native fields and the four-state count stay fixed."""
    require(isinstance(items, (list, tuple)) and 1 <= len(items) <= 32,
            'Use 1..32 WordLamp items')
    require(type(token) is int and 0 <= token <= 0xffffffff, 'Invalid copy token')
    source = _load_captured_source()
    original = source[120:]
    base = parse_body(original)
    require(base['unchanged_suffix_start'] == SOURCE_SUFFIX_START, 'Source record boundary changed')
    suffix = original[SOURCE_SUFFIX_START:]
    metric_cache = {}

    def measured(text):
        if text not in metric_cache:
            metric_cache[text] = measure_text(FONT_NAME, PRO_SIZE, text)
        metric = metric_cache[text]
        require(metric['exact_font_name_match'] and metric['actual_weight'] == 400,
                'GDI did not resolve the captured regular font')
        return metric

    # Refuse construction if this host cannot reproduce the four source anchors.
    for state in base['states']:
        require(_anchor(base['bbox'], measured(state['text']), 'center') == state['anchor'],
                'GDI center model differs from captured WordLamp anchors')

    bodies, manifest = [], []
    for item in items:
        require(isinstance(item, dict), 'Each item must be a dictionary')
        address = item['address']
        require(isinstance(address, str) and len(address) == 4
                and all('0' <= c <= '9' for c in address), 'Four ASCII address digits required')
        require(item.get('font_name', FONT_NAME) == FONT_NAME
                and type(item.get('pro_size', PRO_SIZE)) is int
                and item.get('pro_size', PRO_SIZE) == PRO_SIZE,
                'Only regular 微软雅黑 size 9 is enabled')
        alignment = item.get('text_align', 'center')
        require(alignment in ('center', 'left'), 'Unsupported text alignment')
        captions, colors = item['captions'], item['colors']
        require(isinstance(captions, (list, tuple)) and len(captions) == STATE_COUNT
                and isinstance(colors, (list, tuple)) and len(colors) == STATE_COUNT,
                'Exactly four captions and four colors are required; state count is not editable')
        bbox = _geometry(item)
        prefix = bytearray(original[:PREFIX_LEN])
        prefix[110:118] = address.encode('utf-16le')
        struct.pack_into('<4i', prefix, 353, *bbox)
        records, anchors, canonical_colors, metrics = [], [], [], []
        for i in range(STATE_COUNT):
            caption_record = _cstring(captions[i])
            rgb = _rgb(colors[i])
            metric = measured(captions[i])
            anchor = _anchor(bbox, metric, alignment)
            old_end = base['states'][i]['font_end_body_offset']
            records.append(caption_record + _cstring(FONT_NAME) + bytes([PRO_SIZE])
                           + struct.pack('<2i', *anchor) + rgb
                           + original[old_end+12:old_end+16])
            anchors.append(anchor)
            canonical_colors.append('#'+rgb.hex().upper())
            metrics.append(metric)
        body = bytes(prefix) + b''.join(records) + suffix
        parsed = parse_body(body)
        _assert_preserved(body, parsed, original, base)
        require(parsed['address'] == address and parsed['bbox'] == bbox, 'Variant geometry readback failed')
        require([s['text'] for s in parsed['states']] == list(captions)
                and [s['color'] for s in parsed['states']] == canonical_colors
                and [s['anchor'] for s in parsed['states']] == anchors,
                'Variant state readback failed')
        entry = dict(item)
        entry.update(bbox=bbox, captions=list(captions), colors=canonical_colors,
                     font_name=FONT_NAME, pro_size=PRO_SIZE, text_align=alignment,
                     states=parsed['states'], body_bytes=len(body), metrics=metrics,
                     kind='wordlamp', variant_candidate=True, device='Local HMI', read_address='LW'+address,
                     unchanged_suffix_start=parsed['unchanged_suffix_start'],
                     source_file=SOURCE_NAME, source_sha256=SOURCE_SHA,
                     validation_status='candidate_pending_pro_runtime',
                     native_state_count=STATE_COUNT,
                     alignment_policy=('GDI_ceil_center_candidate' if alignment == 'center'
                                       else 'left_x_plus_one_anchor_only_candidate'),
                     unknown_fields_policy='prefix_outside_address_bbox_and_all_state_tails_and_suffix_preserved')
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
            'Unexpected header mutation')
    out = bytearray(header)
    for i, body in enumerate(bodies):
        out.extend(DECL if i == 0 else REF)
        out.extend(body)

    cursor = 103
    for i, entry in enumerate(manifest):
        marker = DECL if i == 0 else REF
        require(out[cursor:cursor+len(marker)] == marker, 'Invalid WordLamp class reference')
        start = cursor + len(marker)
        end = _record_end(out, start)
        body = bytes(out[start:end])
        parsed = parse_body(body)
        _assert_preserved(body, parsed, original, base)
        require(parsed['address'] == entry['address'] and parsed['bbox'] == entry['bbox']
                and parsed['states'] == entry['states'] and len(body) == entry['body_bytes'],
                'Variable-length batch readback mismatch')
        cursor = end
    require(cursor == len(out), 'Unparsed trailing batch bytes')
    require(struct.unpack_from('<H', out, 101)[0] == len(manifest)
            and list(struct.unpack_from('<4i', out, 24)) == union, 'Batch header readback failed')
    return bytes(out), manifest


def verify_source_round_trip():
    source = _load_captured_source()
    base = parse_body(source[120:])
    item = dict(address=base['address'], x=base['bbox'][0], y=base['bbox'][1],
                width=110, height=24, captions=[s['text'] for s in base['states']],
                colors=[s['color'] for s in base['states']], text_align='center')
    result, _ = encode([item], struct.unpack_from('<I', source, 2)[0])
    require(result == source, 'Source WordLamp exact reconstruction failed')
    return dict(sample=SOURCE_NAME, exact_byte_match=True,
                center_model_matches_all_four_source_anchors=True)

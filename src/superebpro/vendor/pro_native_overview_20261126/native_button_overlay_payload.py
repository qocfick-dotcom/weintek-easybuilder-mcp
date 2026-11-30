"""Candidate transparent touch areas using a minimal resource-field probe.

Single-space captions suppress visible text. Only the first 16 bytes of the
dynamic suffix are zeroed, matching the no-graphics WordLamp specimen.
The field's meaning and transparent rendering remain runtime hypotheses.
"""
import native_button_payload as button
from native_wordlamp_payload import load_source as load_no_graphics_sample

RESOURCE_CANDIDATE=bytes.fromhex('1f53e63871c45703be6b16f3553aad8c')

def encode(items,token):
    button.require(all(item['text']==' ' for item in items),'Touch areas require a single-space caption')
    payload,manifest=button.encode(items,token)
    result=bytearray(payload)
    no_graphics=load_no_graphics_sample()[120:]
    button.require(no_graphics[570:586]==bytes(16),'No-graphics reference changed')
    cursor=103
    for i,item in enumerate(manifest):
        marker=button.DECL if i==0 else button.REF
        button.require(result[cursor:cursor+len(marker)]==marker,'Touch-area class reference mismatch')
        start=cursor+len(marker)
        end=start+item['body_bytes']
        original=bytes(result[start:end])
        parsed=button.parse_body(original)
        offset=parsed['unchanged_suffix_start']
        button.require(original[offset:offset+16]==RESOURCE_CANDIDATE,'Unexpected graphics-resource candidate')
        body=bytearray(original)
        body[offset:offset+16]=bytes(16)
        button.require(body[:offset]==original[:offset] and body[offset+16:]==original[offset+16:],
                       'Touch-area probe modified additional fields')
        after=button.parse_body(body)
        button.require(after['address']==parsed['address'] and after['value']==parsed['value']
                       and after['bbox']==parsed['bbox'] and after['states']==parsed['states'],
                       'Touch-area probe changed action, geometry or text')
        result[start:end]=body
        item.update(kind='button_overlay',transparent_candidate=True,
            resource_candidate_body_offset=offset,resource_candidate_before=RESOURCE_CANDIDATE.hex(),
            resource_candidate_after=bytes(16).hex(),
            overlay_validation_status='candidate_pending_transparency_and_click_test',
            preserved_suffix_after_probe_bytes=len(body)-offset-16)
        cursor=end
    button.require(cursor==len(result),'Unparsed touch-area package bytes')
    return bytes(result),manifest

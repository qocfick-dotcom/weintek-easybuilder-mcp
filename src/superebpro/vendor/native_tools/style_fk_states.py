"""Restyle native two-state FK labels while retaining both caption strings.

Known FK state records are caption CString, font CString, 16-byte font tail.
Only font family, size, label XY, RGB and the following 16-byte graphic reference
are mutable. Prefix actions/security and suffix bytes remain exact; captions and
the four unknown font-tail bytes are byte-identical.
"""
import struct
import sys
from pathlib import Path
import json
import native_page as n
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pro_native_overview_20261126'))
from native_text_metrics import measure_text


def cs(value):
    assert len(value)<255 and all(ord(c)<=0xffff for c in value)
    return b'\xff\xfe\xff'+bytes([len(value)])+value.encode('utf-16le')


def parse_states(body,start):
    states=[];at=start
    for _ in range(2):
        caption,font_start=n.cstring(body,at);font,end=n.cstring(body,font_start)
        tail=body[end:end+16];assert len(tail)==16
        states.append(dict(caption=caption,caption_record=body[at:font_start],font=font,
                           font_record=body[font_start:end],tail=tail))
        at=end+16
    return states,at


def restyle(body,bbox,bbox_offset,font='微软雅黑',preferred=18,minimum=7,color='#233747',clear_graphics=True):
    assert body[0]==0x21 and font in ('微软雅黑','微软雅黑 Bold')
    start=bbox_offset+63;states,suffix=parse_states(body,start)
    assert any(s['caption'].strip() for s in states),'Indirect/empty graphic labels remain unchanged'
    assert all(all(32<=ord(c)<=0xffff and not 0xd800<=ord(c)<=0xdfff for c in s['caption']) for s in states)
    x,y,r,b=bbox;w,h=r-x+1,b-y+1
    for size in range(preferred,minimum-1,-1):
        measured=[]
        for state in states:
            if not state['caption']:
                measured.append((0,0));continue
            m=measure_text(font,size,state['caption']);assert m['exact_font_name_match']
            measured.append((m['bbox_size']['width'],m['bbox_size']['height']))
        if all(tw<=w-6 and th<=h-4 for tw,th in measured):break
    else:raise ValueError('Native FK captions do not fit available key frame')
    records=[];changes=[]
    for state,(tw,th) in zip(states,measured):
        tail=bytearray(state['tail']);tail[0]=size
        if state['caption']:struct.pack_into('<2i',tail,1,x+(w-tw)//2,y+(h-th)//2)
        tail[9:12]=bytes.fromhex(color[1:])
        assert tail[12:16]==state['tail'][12:16]
        records.append(state['caption_record']+cs(font)+bytes(tail))
        changes.append(dict(caption=state['caption'],before_font=state['font'],after_font=font,
            before_tail_hex=state['tail'].hex(),after_tail_hex=bytes(tail).hex()))
    graphics=bytes(16) if clear_graphics else body[suffix:suffix+16]
    result=body[:start]+b''.join(records)+graphics+body[suffix+16:]
    after,after_suffix=parse_states(result,start)
    assert result[:start]==body[:start] and result[after_suffix+16:]==body[suffix+16:]
    assert [s['caption_record'] for s in after]==[s['caption_record'] for s in states]
    assert all(a['tail'][12:]==b['tail'][12:] for a,b in zip(states,after))
    reconstructed=body[:start]+b''.join(s['caption_record']+s['font_record']+s['tail'] for s in states)+body[suffix:]
    assert reconstructed==body
    return result,dict(operation='fk_native_state_typography',caption_start=start,
        source_body_sha256=n.sha(body),result_body_sha256=n.sha(result),
        prefix_sha256=n.sha(body[:start]),suffix_sha256=n.sha(body[suffix+16:]),
        prefix_actions_security_exact=True,suffix_exact=True,both_caption_records_exact=True,
        state_unknown_tail_bytes_exact=True,exact_inverse_reconstruction=True,
        original_graphics_offset=suffix,result_graphics_offset=after_suffix,
        original_graphics_hex=body[suffix:suffix+16].hex(),graphics_cleared=clear_graphics,
        font=font,pro_size=size,color=color,states=changes)


def restyle_tx(body,bbox,bbox_offset,font='微软雅黑',preferred=14,minimum=7,color='#233747',ignore_trailing_blank_lines=False):
    """Keep original TX caption and conditional-display prefix, including CR/LF."""
    assert body[0]==0x15 and font in ('微软雅黑','微软雅黑 Bold')
    start=bbox_offset+63;caption,font_start=n.cstring(body,start);old_font,end=n.cstring(body,font_start)
    tail=body[end:];assert len(tail)>=16
    caption_record=body[start:font_start]
    lines=caption.replace('\r\n','\n').replace('\r','\n').split('\n')
    if ignore_trailing_blank_lines:
        while len(lines)>1 and lines[-1]=='':lines.pop()
    assert caption and all('\0' not in line and '\t' not in line for line in lines)
    x,y,r,b=bbox;w,h=r-x+1,b-y+1
    for size in range(preferred,minimum-1,-1):
        metrics=[measure_text(font,size,line or ' ') for line in lines]
        assert all(m['exact_font_name_match'] for m in metrics)
        tw=max(m['bbox_size']['width'] for m in metrics)
        th=sum(m['gdi_metrics']['height'] for m in metrics)+2
        if tw<=w and th<=h:break
    else:raise ValueError('Native TX caption does not fit retained frame')
    new_tail=bytearray(tail);new_tail[0]=size;new_tail[9:12]=bytes.fromhex(color[1:])
    # Preserve original already-translated anchor, wrapping and all later flags.
    assert new_tail[1:9]==tail[1:9] and new_tail[12:]==tail[12:]
    result=body[:start]+caption_record+cs(font)+new_tail
    new_caption,new_font_start=n.cstring(result,start);new_font,new_end=n.cstring(result,new_font_start)
    assert new_caption==caption and result[start:new_font_start]==caption_record
    assert result[:start]==body[:start] and result[new_end+12:]==body[end+12:]
    return bytes(result),dict(operation='tx_native_typography',caption=caption,
        prefix_conditional_display_exact=True,caption_record_exact=True,anchor_and_wrapping_exact=True,
        prefix_sha256=n.sha(body[:start]),suffix_sha256=n.sha(body[end+12:]),
        source_body_sha256=n.sha(body),result_body_sha256=n.sha(result),
        before_font=old_font,after_font=font,before_size=tail[0],after_size=size,
        before_tail_hex=tail[:12].hex(),after_tail_hex=bytes(new_tail[:12]).hex(),
        source_font_start=font_start,source_font_end=end,result_font_end=new_end)


def run_page(number):
    root=Path(__file__).resolve().parents[1]
    inventory=n.jload(root/f'inventory/{number}.json');by_id={o['id']:o for o in inventory['objects']}
    baseline=root/f'generated/{number:03}_dynamic.bin';data=baseline.read_bytes();meta=n.jload(baseline.with_suffix('.bin.json'))
    assert n.sha(data)==meta['sha256']
    plan_path=root/f'plans/window_{number}.json';plan=n.jload(plan_path) if plan_path.exists() else {}
    requested={o['id']:o for o in plan.get('dynamic_layout',[])}
    parsed=n.split(data);records=[];audits=[];new_objects=[]
    for record,item in zip(parsed['records'],meta['objects']):
        original=by_id[item['id']];body=record['body'];result=body;settings=requested.get(item['id'],{})
        audit=dict(id=item['id'],operation='unchanged',baseline_body_sha256=n.sha(body))
        try:
            if original['type']=='FK':
                style=settings.get('fk_style',{});result,proof=restyle(body,item['bbox'],original['bbox_body_offset'],
                    font=style.get('font_name','微软雅黑'),preferred=style.get('pro_size',14),
                    color=style.get('color','#233747'),clear_graphics=style.get('clear_graphic_refs',True))
                audit.update(proof)
            elif original['type']=='TX' and settings.get('tx_style'):
                style=settings['tx_style'];result,proof=restyle_tx(body,item['bbox'],original['bbox_body_offset'],
                    font=style.get('font_name','微软雅黑'),preferred=style.get('pro_size',14),color=style.get('color','#233747'))
                audit.update(proof)
        except (AssertionError,ValueError,UnicodeError,IndexError) as error:
            result=body;audit.update(operation='unchanged',retention_reason=str(error) or 'Unsupported native state label structure')
        assert list(struct.unpack_from('<4'+original['coordinate_type'],result,original['bbox_body_offset']))==item['bbox']
        audit['styled_body_sha256']=n.sha(result);audits.append(audit)
        records.append(bytes.fromhex(record['marker_hex'])+result)
        new_objects.append(dict(item,baseline_body_sha256=n.sha(body),result_body_sha256=n.sha(result),style_operation=audit['operation']))
    output=data[:parsed['header_bytes']]+b''.join(records);assert n.split(output)['count']==parsed['count']
    path=root/f'generated/{number:03}_dynamic_styled.bin';path.write_bytes(output)
    audit_name=f'{number:03}_native_style_audit.json'
    n.jwrite(path.with_suffix('.bin.json'),dict(meta,bytes=len(output),sha256=n.sha(output),objects=new_objects,
        validation_status='native_label_states_preserved_style_runtime_pending',style_audit=audit_name,baseline_sha256=n.sha(data),
        style_plan_sha256=n.sha(plan_path.read_bytes()) if plan_path.exists() else None))
    report=dict(window=number,objects=audits,caption_states_preserved=True,
                styled=sum(a['operation']!='unchanged' for a in audits),
                unchanged=sum(a['operation']=='unchanged' for a in audits),
                application_verified=False)
    n.jwrite(root/'generated'/audit_name,report)
    return dict(window=number,file=str(path),styled=report['styled'],unchanged=report['unchanged'])


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('page',type=int);args=p.parse_args()
    print(json.dumps(run_page(args.page),ensure_ascii=False))

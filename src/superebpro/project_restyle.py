"""Existing-page visual composition; never changes control actions or addresses.

This route is separate from the restricted project generator. Every original
functional/opaque object must be retained. Only explicit static decoration may
be omitted. Restoring permitted appearance fields must reproduce each native
object byte-for-byte, before and after the complete project roundtrip.
"""
import copy
from . import project_builder as pb
from .core import absolute, read, write, sha

BASE_VISUAL = {'rect','state_labels','state_colors','patterns','fill_lock_flags',
               'line_attrs','pic_group_guid','pic_flags','label_lib_pts','label_lib_fsizes'}
PART_VISUAL = {'common_shape_guid','pic_scale_vec','fsize_overrides','align_overrides'}
STYLE = {'rect','font_name','font_size','text_color','align','fill_color','border_color',
         'flat_colors','text','skin'}
PARSED = {21,22,23,24,25,26,27,29,30,31,32,33,42,64}
STATIC = {21,22,42}

def _existing_page(doc, wid):
    pb.integer(wid,10,doc.sec1.win_slots-1,'existing business window')
    if 50 <= wid < 100: raise ValueError('System/keypad range is protected')
    w=doc.get_window(wid)
    if w is None or (w.width,w.height)!=doc.screen_resolution:
        raise ValueError('Only existing full-size business pages are supported')
    if len([l for l in w.layers if l.objects])!=1:
        raise ValueError('Multiple populated layers need a separate qualified route')
    return w

def _visual_clone(source, style, doc, units=None):
    from emtp_toolkit.objects import CPartObject, CDrawObject
    from . import restyle_ext
    if units is not None and 'font_size' in style:
        style=dict(style);style['font_size']=units.font(style['font_size'])
    pb.keys(style,STYLE,'native appearance')
    obj=copy.deepcopy(source)
    if not style:return obj
    if getattr(obj,'_raw_payload',None) is not None or getattr(obj,'is_wtk_object',False):
        raise ValueError('Opaque objects must be retained exactly')
    if isinstance(obj,CPartObject) and obj.part_type not in PARSED:
        raise ValueError('Unqualified native subtype')
    if not isinstance(obj,(CPartObject,CDrawObject)):raise ValueError('Unknown native class')
    numeric=isinstance(obj,CPartObject) and obj.part_type in (29,30)
    if numeric and 'align' in style:raise ValueError('Numeric display-format/alignment flags must remain original')
    if 'rect' in style:pb.rect(style['rect'],*doc.screen_resolution);obj.rect=tuple(style['rect'])
    if {'font_name','font_size','text_color','align','text'}&style.keys():
        if not isinstance(obj,CPartObject):raise ValueError('Labels require native part')
        if obj.use_label_lib:raise ValueError('Label-library editing is not supported')
        if 'text' in style:
            if obj.part_type not in (21,33):raise ValueError('Only static/navigation captions may change')
            pb.text(style['text'])
        # Numeric input's auxiliary labels include device/address configuration,
        # not renderable states. Only label zero is an appearance label.
        for label in (obj.base.state_labels[:1] if numeric else obj.base.state_labels):
            if 'text' in style:label.text=style['text']
            if 'font_name' in style:pb.text(style['font_name']);label.font_name=style['font_name']
            if 'font_size' in style:pb.integer(style['font_size'],8,72,'font size');label.font_size=style['font_size']
            if 'text_color' in style:label.text_color=pb.color(style['text_color'])
            if 'align' in style:pb.integer(style['align'],0,3,'alignment');label.align=style['align']
        obj._recompute_label_positions()
    if numeric:
        obj.base.state_labels[1:]=copy.deepcopy(source.base.state_labels[1:])
    if {'fill_color','border_color'}&style.keys():
        obj.base.state_colors=[(pb.color(style['fill_color']) if 'fill_color' in style else a,
                                pb.color(style['border_color']) if 'border_color' in style else b)
                               for a,b in obj.base.state_colors]
    if 'flat_colors' in style:
        from emtp_toolkit.skins import register_flat_skin
        if not isinstance(obj,CPartObject) or obj.part_type not in (23,25,26,27,29,30,31,32,33):
            raise ValueError('Flat skin not qualified for this subtype')
        colors=style['flat_colors'];count=obj.base.state_count
        if not isinstance(colors,list) or len(colors)!=count or not 1<=count<=4:
            raise ValueError('Flat colors must match original state count (1 through 4)')
        for c in colors:pb.color(c)
        l,t,r,b=obj.rect
        group=register_flat_skin(doc,r-l+1,b-t+1,states=[dict(fill_color=c,border_color=style.get('border_color',c),border_width=1,corner_radius=4) for c in colors],group_prefix='SEBP_RESTYLE')
        obj.bind_picture_group(group.group_guid,state_count=count)
    if 'skin' in style:
        if 'flat_colors' in style:raise ValueError('Use either flat_colors or skin')
        restyle_ext.apply_skin(obj,style['skin'],doc)
    assert_functional_equal(source,obj,doc)
    return obj

def assert_functional_equal(source, result, doc):
    if getattr(source,'part_type',None) in (29,30):
        if source.base.state_labels[1:]!=result.base.state_labels[1:]:
            raise ValueError('Numeric auxiliary configuration changed')
        if source.base.state_labels[0].align!=result.base.state_labels[0].align:
            raise ValueError('Numeric display-format flags changed')
    restored=copy.deepcopy(result)
    for key in BASE_VISUAL:setattr(restored.base,key,copy.deepcopy(getattr(source.base,key)))
    for key in PART_VISUAL:
        if hasattr(source,key):setattr(restored,key,copy.deepcopy(getattr(source,key)))
    if pb._object_hash(restored,doc)!=pb._object_hash(source,doc):
        raise ValueError('Non-appearance native bytes changed')

def _prepare(project,spec_path):
    src,raw,doc,meta=pb._load(project);sp=absolute(spec_path);specraw=sp.read_bytes();spec=read(sp)
    from . import restyle_ext, ebpro_lint
    pb.keys(spec,{'schema','source_sha256','pages','units','window_attrs'},'restyle spec')
    v2=spec.get('schema')=='superebpro.restyle.v2'
    if not v2 and ({'units','window_attrs'}&spec.keys()):raise ValueError('units/window_attrs need schema superebpro.restyle.v2')
    U=restyle_ext.Units(spec.get('units','pt'))
    if spec.get('schema') not in ('superebpro.restyle.v1','superebpro.restyle.v2') or spec.get('source_sha256')!=sha(raw):
        raise ValueError('Restyle specification is not bound to this source')
    pages=spec.get('pages')
    if not isinstance(pages,list) or not 1<=len(pages)<=100:raise ValueError('Explicit page list required')
    if len({p.get('window') for p in pages})!=len(pages):raise ValueError('Duplicate page')
    before=pb._snapshot(doc);original=copy.deepcopy(doc);audit=[];proofs=[];assets=[];created=[];attr_log=[];dropped=[];move_req=[]
    from emtp_toolkit.builder import ProjectBuilder,WindowBuilder
    from emtp_toolkit.objects import CPartObject,CDrawObject
    builder=ProjectBuilder(doc)
    for page in pages:
        pb.keys(page,{'window','items','omit_static','base_window','drop_nav','move_out','clear_overlay_bases'},'page')
        if ({'drop_nav','move_out','clear_overlay_bases'}&page.keys()) and not v2:raise ValueError('drop_nav/move_out/clear_overlay_bases need schema superebpro.restyle.v2')
        if page.get('clear_overlay_bases'):attr_log.append(restyle_ext.clear_overlay_bases(doc,page['window']))
        if 'base_window' in page:
            if not v2:raise ValueError('base_window needs schema superebpro.restyle.v2')
            attr_log.append(restyle_ext.set_base_window(doc,page['window'],page['base_window']))
        wid=page['window'];w=_existing_page(doc,wid);sw=original.get_window(wid)
        items=page.get('items');omits=page.get('omit_static',[])
        if not isinstance(items,list) or len(items)>600:raise ValueError('Invalid item list')
        if len(set(omits))!=len(omits):raise ValueError('Duplicate static omission')
        for i in omits:
            pb.integer(i,0,len(sw.all_objects)-1,'static omission');o=sw.all_objects[i]
            if getattr(o,'_raw_payload',None) is not None or getattr(o,'is_wtk_object',False):raise ValueError('Cannot omit opaque object')
            if not isinstance(o,CDrawObject) and getattr(o,'part_type',None) not in STATIC:raise ValueError('Cannot omit functional object')
        covered=[];layer=next(l for l in w.layers if l.objects);layer.objects=[];wb=WindowBuilder(builder,w)
        for item in items:
            if 'native' in item:
                pb.keys(item,{'native','source_window','style','copy'},'native item')
                if item.get('copy') and not v2:raise ValueError('copy needs schema superebpro.restyle.v2')
                source_w=item.get('source_window',wid);source=original.get_window(source_w)
                if source is None:raise ValueError('Missing native source')
                i=item['native'];pb.integer(i,0,len(source.all_objects)-1,'native index');o=source.all_objects[i]
                n=_visual_clone(o,item.get('style',{}),doc,U if v2 else None);layer.objects.append(n)
                if source_w==wid and not item.get('copy'):covered.append(i)
                if getattr(o,'_raw_payload',None) is not None and pb._object_hash(o,doc)!=pb._object_hash(n,doc):raise ValueError('Opaque source changed')
                proofs.append((wid,len(layer.objects)-1,source_w,i))
                audit.append(dict(window=wid,index=len(layer.objects)-1,source_window=source_w,source_index=i,source_hash=pb._object_hash(o,original),appearance=item.get('style',{}),functional_bytes_preserved=True))
            elif 'widget' in item:
                pb.keys(item,{'widget'},'static item');v=item['widget']
                if v.get('type') not in ('rectangle','text'):raise ValueError('Only new static widgets are permitted')
                if v2 and 'font_size' in v:v=dict(v);v['font_size']=U.font(v['font_size'])
                pb._widget(v,*doc.screen_resolution,set(doc.windows),doc);pb._build_widget(wb,v)
            elif 'image' in item:
                pb.keys(item,{'image','rect','sha256'},'image item');p=absolute(item['image']);data=p.read_bytes()
                if sha(data)!=item['sha256']:raise ValueError('Image input changed')
                pb.rect(item['rect'],*doc.screen_resolution)
                group=builder.import_picture_group('SEBP_IMAGE_'+sha(data)[:16],str(p));wb.add_picture(tuple(item['rect']),group)
                assets.append(dict(path=str(p),sha256=sha(data)))
            elif v2 and ('overlay' in item or 'bound' in item or 'clock' in item):
                pb.keys(item,{'overlay','bound','clock'},'new object item')
                if 'overlay' in item:objs,info=restyle_ext.make_overlay(item['overlay'],doc,original,wid,U);objs=[objs]
                elif 'bound' in item:o_,info=restyle_ext.make_bound(item['bound'],doc,original,U);objs=[o_]
                else:objs,info=restyle_ext.make_clock(item['clock'],doc,U)
                for o_ in objs:
                    layer.objects.append(o_)
                    created.append(dict(info,window=wid,index=len(layer.objects)-1,rect=list(o_.rect),
                                        slot=repr(o_.slots[0]) if getattr(o_,'slots',None) else None))
            else:raise ValueError('Unknown restyle item')
        drops=page.get('drop_nav',[]);moves=page.get('move_out',[])
        for i in drops:
            pb.integer(i,0,len(sw.all_objects)-1,'drop_nav index')
            if not restyle_ext.is_nav_only(sw.all_objects[i]):raise ValueError(f'drop_nav only removes pure window-switch keys: page {wid} #{i}')
            dropped.append(dict(window=wid,index=i,target_window=sw.all_objects[i].type_params['target_window']))
        for i in moves:
            pb.integer(i,0,len(sw.all_objects)-1,'move_out index');move_req.append((wid,i))
        if sorted(covered+omits+drops+moves)!=list(range(len(sw.all_objects))):
            raise ValueError(f'Every original object must be retained exactly once or explicitly omitted as static: page {wid}')
    placed={(a['source_window'],a['source_index']) for a in audit if a['source_window']!=a['window']}
    for wid_,i_ in move_req:
        if (wid_,i_) not in placed:raise ValueError(f'move_out #{i_} of page {wid_} is not placed on another page')
    if v2:
        for a in spec.get('window_attrs',[]):
            pb.keys(a,{'window','base_window'},'window_attrs')
            if a['window'] in {p['window'] for p in pages}:raise ValueError('Set base_window on the page entry instead')
            attr_log.append(restyle_ext.set_base_window(doc,a['window'],a['base_window']))
    after=pb._snapshot(doc);touched={p['window'] for p in pages}|{a['window'] for a in attr_log}
    if any(before[k]!=after.get(k) for k in before if k not in touched):raise ValueError('Untouched window changed')
    from emtp_toolkit.crypto import unpack_emtp
    from emtp_toolkit import EmtpDocument
    from .parser_compat import compatibility
    packed=doc.save();stream,_=unpack_emtp(packed)
    with compatibility():loaded=EmtpDocument.from_archive_stream(stream,format_version=meta['format'],format2_version=meta['format2'],ebpro_version=meta['version'],encrypted=True,hint_cmt=src.suffix.lower()=='.cmtp')
    if loaded.to_archive_stream()!=stream or pb._snapshot(loaded)!=after:raise ValueError('Restyled project readback failed')
    for wid,index,source_w,i in proofs:
        assert_functional_equal(original.get_window(source_w).all_objects[i],loaded.get_window(wid).all_objects[index],loaded)
    for c in created:
        o_=loaded.get_window(c['window']).all_objects[c['index']]
        if c['slot'] is not None and repr(o_.slots[0])!=c['slot']:raise ValueError('New object binding changed on readback')
    if src.read_bytes()!=raw or sp.read_bytes()!=specraw:raise ValueError('Input changed during processing')
    report=dict(schema='superebpro.restyle_build.v1',source=str(src),source_sha256=sha(raw),spec_path=str(sp),spec_sha256=sha(specraw),changed_windows=sorted(touched),window_count=len(doc.windows),native_objects=audit,assets=assets,units=U.units,new_objects=created,window_attrs=attr_log,dropped_nav=dropped,moved=[dict(window=w_,index=i_) for w_,i_ in move_req],lint=ebpro_lint.lint_spec(spec,original),untouched_windows_exact=True,full_parser_roundtrip_exact=True,all_retained_functional_bytes_exact=True,compiled=False,runtime_verified=False)
    return packed,report

def plan(project,spec_path,output):
    out=absolute(output)
    if out.exists():raise FileExistsError(out)
    _,report=_prepare(project,spec_path)
    errors=[f for f in report.get('lint',[]) if f['level']=='error']
    if errors:raise ValueError('Lint errors: '+'; '.join(f"{f.get('font',f.get('index',''))}: {f['message']}" for f in errors))
    write(out,report)
    return dict(plan=str(out),source_sha256=report['source_sha256'],changed_windows=report['changed_windows'],native_objects=len(report['native_objects']),new_objects=len(report.get('new_objects',[])),lint=report.get('lint',[]),functional_bytes_preserved=True)

def apply(plan_path,output):
    p=absolute(plan_path);planraw=p.read_bytes();plan=read(p);out=absolute(output)
    if out.exists():raise FileExistsError(out)
    if out.suffix.lower()!=absolute(plan['source']).suffix.lower():raise ValueError('Retain source extension')
    packed,report=_prepare(plan['source'],plan['spec_path'])
    if report!=plan or p.read_bytes()!=planraw:raise ValueError('Plan or inputs changed; recompute and review')
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('xb') as f:f.write(packed)
    report.update(output=str(out),output_sha256=sha(packed),plan_sha256=sha(planraw));write(out.with_suffix(out.suffix+'.build.json'),report)
    return dict(output=str(out),sha256=report['output_sha256'],changed_windows=report['changed_windows'],retained_native_objects=len(report['native_objects']),all_retained_functional_bytes_exact=True,compiled=False,runtime_verified=False)

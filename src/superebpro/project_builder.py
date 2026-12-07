"""Lossless-template based native projects, without editor or controller access.

Only explicitly supported JSON fields are accepted. Source files must survive
the full parser/writer byte-exactly before they can be edited.
"""
import re
from .core import absolute, read, write, sha
from .direct import backend

COMMON={'id','type','rect'}
TEXT={'font_size','text_color','align','bold'}
COLORS={'fill_color','border_color','text_color','bg_color','off_color','on_color','header_bg_color','grid_color'}
FIELDS={
    'native_display':{'source_window','source_index','font_size','font_name','text_color'},
    'rectangle':{'fill_color','border_color','filled','line_width','corner_radius'},
    'text':TEXT|{'text','font_name','bg_color'},
    'numeric_display':{'address','data_format','int_digits','frac_digits','font_size','text_color','bg_color','flat','bold','align','leading_zero'},
    'numeric_input':{'address','data_format','int_digits','frac_digits','low_limit','high_limit','font_size','text_color','bg_color','flat','bold','align','leading_zero'},
    'word_set':TEXT|{'address','value','label','bg_color','skin','corner_radius','border_color'},
    'bit_switch':TEXT|{'address','style','off_text','on_text','off_color','on_color','skin','corner_radius','border_color'},
    'bit_lamp':TEXT|{'address','off_text','on_text','off_color','on_color','skin','corner_radius','border_color'},
    'navigation':TEXT|{'target_window','label','bg_color','skin','corner_radius','border_color'},
    'alarm_display':{'bg_color','header_bg_color','text_color','grid_color','message_chars'},
}
METHODS={'rectangle':'add_rect','text':'add_text','numeric_display':'add_numeric_display','numeric_input':'add_numeric_input','word_set':'add_word_set','bit_switch':'add_bit_switch','bit_lamp':'add_bit_lamp','navigation':'add_function_key'}

def keys(value, allowed, label):
    if not isinstance(value,dict):raise ValueError(label+' must be an object')
    unknown=set(value)-allowed
    if unknown:raise ValueError(f'{label}: unknown fields {sorted(unknown)}')

def integer(value,low,high,label):
    if type(value) is not int or not low<=value<=high:raise ValueError(f'{label} must be integer {low}..{high}')

def color(value):
    if not isinstance(value,str) or not re.fullmatch('#[0-9a-fA-F]{6}',value):raise ValueError('Color requires #RRGGBB')
    return int.from_bytes(bytes.fromhex(value[1:]),'little')

def address(value,bit=None,doc=None,writable=False):
    from emtp_toolkit.address import Address,MODBUS_REGISTERS,SIEMENS_S7_1200_1500_REGISTERS
    if isinstance(value,str) and re.fullmatch(r'L[WB][0-9]{1,5}',value):
        if bit is not None and not value.startswith('LB' if bit else 'LW'):raise ValueError('Address register type differs from widget')
        integer(int(value[2:]),0,12999 if value.startswith('LB') else 65535,'address')
        a=Address.parse(value)
        if doc is not None:a.device=doc.local_hmi_name
        return a
    if not isinstance(value,str) or ':' not in value or doc is None:raise ValueError('Expected local LW/LB or declared PLC:register-address')
    device,regaddr=value.split(':',1)
    ports=[p for p in doc.ports if p.device_name==device]
    if len(ports)!=1 or ports[0].driver_id not in (58,477):raise ValueError('External address requires declared Modbus TCP or S7-1200/1500 port')
    driver=ports[0].driver_id;table=MODBUS_REGISTERS if driver==58 else SIEMENS_S7_1200_1500_REGISTERS
    # Exclude bit-of-word, station prefixes, tag syntax, and inferred drivers.
    allowed=('0x','1x','3x','4x') if driver==58 else ('I','Q','M','IB','IW','QB','QW','MB','MW',*[f'DB{i}' for i in range(1,21)])
    match=re.fullmatch('('+'|'.join(sorted(allowed,key=len,reverse=True))+r')-([0-9]{1,5})(?:\.([0-7]))?',regaddr)
    if not match:raise ValueError('External syntax requires PLC:register-address (e.g. PLC:4x-1, S7:MW-100, S7:M-10.0)')
    reg,num,subbit=match.groups();desc=table[reg];number=int(num)
    if bit is not None and desc.is_bit!=bit:raise ValueError('Address register type differs from widget')
    if subbit is not None and not desc.is_byte_bit_octal:raise ValueError('Bit suffix unsupported for register')
    if desc.is_byte_bit_octal and subbit is None:raise ValueError('S7 bit address requires explicit byte.bit suffix')
    integer(number,desc.min_addr,desc.max_addr//10 if desc.is_byte_bit_octal else desc.max_addr,reg+' address')
    if writable and ((driver==58 and reg in ('1x','3x')) or (driver==477 and reg.startswith('I'))):raise ValueError('Read-only PLC register cannot be assigned to a write widget')
    return Address.parse(dict(device=device,reg_type=reg,address=number,bit=int(subbit) if subbit is not None else None,driver_hint='MODBUS' if driver==58 else 'SIEMENS_S7_1200_1500'))

def rect(value,width,height):
    if not isinstance(value,list) or len(value)!=4 or any(type(x) is not int for x in value):raise ValueError('rect requires four integers')
    if not (0<=value[0]<value[2]<width and 0<=value[1]<value[3]<height):raise ValueError('rect outside canvas or empty')

def text(value,label='text'):
    if not isinstance(value,str) or not 1<=len(value)<=120 or any(ord(c)>0xffff or c in '\r\n\0' for c in value):raise ValueError(label+' requires 1..120 single-line BMP characters')

def _load(path):
    backend()
    from emtp_toolkit import EmtpDocument
    from emtp_toolkit.crypto import unpack_emtp
    p=absolute(path)
    if p.suffix.lower() not in ('.cmtp','.emtp'):raise ValueError('Engineering file required')
    data=p.read_bytes();stream,meta=unpack_emtp(data)
    from .parser_compat import compatibility
    with compatibility():doc=EmtpDocument.load(p)
    if doc.to_archive_stream()!=stream:raise ValueError('Source full-parser roundtrip is not byte-exact; editing disabled')
    return p,data,doc,meta

def _object_hash(obj,doc):
    from emtp_toolkit.carchive import CArchiveWriter
    writer=CArchiveWriter(archive_version=doc.archive_version)
    # Objects may have nested object references; always serialize their local map.
    from emtp_toolkit.subsystems import resolve_hardware_model
    model=resolve_hardware_model(doc.sec5.model_id)
    writer.is_cmt_model='cmt' in model.category.lower() or 'cmt' in model.name.lower()
    writer.write_object(obj)
    return sha(writer.to_bytes())

def _snapshot(doc):
    return {i:dict(title=w.title,width=w.width,height=w.height,attrs=[w.present,w.attr_8,w.attr_10,w.attr_12,w.attr_14,w.attr_16,w.aux_flag_u32],layers=[dict(guid=x.guid.hex(),flags=x.flags,name=x.name,objects=[_object_hash(o,doc) for o in x.objects]) for x in w.layers]) for i,w in doc.windows.items()}

def _widget(item, width, height, available,doc):
    if not isinstance(item,dict) or item.get('type') not in FIELDS:raise ValueError('Unknown widget type')
    kind=item['type'];keys(item,COMMON|FIELDS[kind],'widget');text(item.get('id'),'widget id');rect(item.get('rect'),width,height)
    if kind=='native_display':
        integer(item.get('source_window'),0,doc.sec1.win_slots-1,'source_window')
        source=doc.get_window(item['source_window'])
        if source is None:raise ValueError('Display source window missing')
        integer(item.get('source_index'),0,len(source.all_objects)-1,'source_index')
        obj=source.all_objects[item['source_index']]
        if getattr(obj,'part_type',None) not in (22,30,32) or getattr(obj,'_raw_payload',None) is not None or getattr(obj,'is_wtk_object',False):
            raise ValueError('Native copy requires a parsed read-only display or picture')
        if getattr(obj,'use_label_lib',False):raise ValueError('Native display label library is not exposed')
    for k in COLORS&item.keys():color(item[k])
    for k in ('text','label','off_text','on_text','font_name'):
        if k in item:text(item[k],k)
    if kind=='text' and 'text' not in item:raise ValueError('Text widget requires text')
    if kind in ('numeric_display','numeric_input','word_set','bit_switch','bit_lamp'):address(item.get('address'),kind in ('bit_switch','bit_lamp'),doc,writable=kind in ('numeric_input','word_set','bit_switch'))
    for k in ('bold','filled','flat','leading_zero'):
        if k in item and type(item[k]) is not bool:raise ValueError(k+' requires boolean')
    if item.get('leading_zero'):raise ValueError('Backend does not implement leading-zero display; option disabled')
    if kind=='alarm_display':integer(item.get('message_chars',50),1,255,'message_chars')
    for k,lo,hi in [('font_size',8,72),('align',0,2),('line_width',1,8),('corner_radius',0,80),('int_digits',1,10),('frac_digits',0,6)]:
        if k in item:integer(item[k],lo,hi,k)
    if 'style' in item and item['style']!=4:raise ValueError('Only toggle bit-switch style 4 is exposed')
    if 'skin' in item and item['skin'] not in SKINS:raise ValueError('skin must be one of '+', '.join(sorted(SKINS)))
    if kind in SKINNED and item.get('skin','default')=='default' and ({'corner_radius','border_color'}&item.keys()):raise ValueError('corner_radius/border_color require skin="flat"')
    if 'data_format' in item and (type(item['data_format']) is not int or item['data_format'] not in (6,7,8,9,10)):raise ValueError('Unsupported numeric format')
    for k in ('value','low_limit','high_limit'):
        if k in item and (type(item[k]) not in (int,float) or not -2147483648<=item[k]<=4294967295):raise ValueError('Invalid numeric value')
    if item.get('low_limit',0)>item.get('high_limit',9999):raise ValueError('Limits reversed')
    if kind=='navigation':
        integer(item.get('target_window'),10,49,'target_window')
        if item['target_window'] not in available:raise ValueError('Navigation target does not exist')

SKINS={'default','flat'}
SKINNED={'bit_lamp','bit_switch','word_set','navigation'}
#: toolkit defaults, used when the spec omits a colour (mirrors emtp_toolkit.builder)
_SKIN_DEFAULTS={'bit_lamp':('#A0A0A0','#00FF00'),'bit_switch':('#4682B4','#00FF00'),'word_set':('#3C6EAF',None),'navigation':('#2D5F9B',None)}

def _flat_skin(win,item,args):
    """Replace the system picture group (glossy lamp/button) with flat rounded
    rectangles rendered from the spec colours. State count stays 2 as bound by
    the toolkit; single-colour controls repeat the colour for both states."""
    from emtp_toolkit.skins import register_flat_skin
    kind=item['type'];l,t,r,b=item['rect']
    off_d,on_d=_SKIN_DEFAULTS[kind]
    if kind in ('bit_lamp','bit_switch'):off,on=args.get('off_color',off_d),args.get('on_color',on_d)
    else:off=on=args.get('bg_color',off_d)
    radius=args.pop('corner_radius',6);border=args.pop('border_color',None)
    states=[{'fill_color':c,'border_color':border or c,'border_width':1,'corner_radius':radius} for c in (off,on)]
    return register_flat_skin(win.project.doc,r-l+1,b-t+1,states=states,group_prefix='SEBP_FLAT')

def _build_widget(win,item):
    args={k:v for k,v in item.items() if k not in COMMON}
    kind=item['type'];box=tuple(item['rect'])
    if kind=='native_display':
        import copy
        source=win.project.doc.get_window(item['source_window']).all_objects[item['source_index']]
        obj=copy.deepcopy(source)
        obj.rect=box
        for label in obj.base.state_labels:
            if 'font_name' in item:label.font_name=item['font_name']
            if 'font_size' in item:label.font_size=item['font_size']
            if 'text_color' in item:label.text_color=color(item['text_color'])
        if {'font_name','font_size'} & item.keys():obj._recompute_label_positions()
        # All bindings, formats, limits, conditions and resource references
        # remain a deep copy; no address or action mutation is exposed.
        win.add(obj)
        return
    if kind in SKINNED and args.pop('skin','default')=='flat':args['picture_group']=_flat_skin(win,item,args)
    if kind=='alarm_display':
        if win.project.doc.archive_version!=492 or win.project.doc.local_hmi_name!='Local HMI':raise ValueError('Alarm profile needs official archive 492 template with Local HMI')
        from .alarm_profile import make
        win.add(make(box,**args))
    elif kind=='text':getattr(win,METHODS[kind])(args.pop('text'),box,**args)
    elif 'address' in args:getattr(win,METHODS[kind])(address(args.pop('address'),kind in ('bit_switch','bit_lamp'),win.project.doc),box,**args)
    else:getattr(win,METHODS[kind])(box,**args)

def _check_address_profile(obj,doc):
    from emtp_toolkit.objects import CPartObject
    factories={23:CPartObject.make_bit_lamp,25:CPartObject.make_bit_switch,26:CPartObject.make_word_set,29:CPartObject.make_numeric_input,30:CPartObject.make_numeric_display}
    if obj.part_type not in factories:raise ValueError('Unsupported address control')
    reference=factories[obj.part_type]('LB100' if obj.part_type in (23,25) else 'LW100',(0,0,100,50))
    for field in ('ctrl_flags','ext_flags','vis_sec_flags','kbd_params'):
        if getattr(obj,field)!=getattr(reference,field):raise ValueError('Unqualified address-control mode: '+field)
    if obj.part_type in (23,25,26) and obj.sub_modes!=reference.sub_modes:raise ValueError('Unqualified address-control submode')
    if obj.part_type in (29,30) and obj.sub_modes[2]!=reference.sub_modes[2]:raise ValueError('Unqualified numeric-control submode')
    if obj.slots[1].address_str not in ('','0') or obj.slots[1].reg_type!=0 or obj.slots[1].device_name not in ('',doc.local_hmi_name):raise ValueError('Existing separate-address controls require specialized editing')

def _change(doc,item):
    from emtp_toolkit.objects import CPartObject,CDrawObject,PART_WINDOW_BG
    allowed={'window','index','rect','text','font_size','font_name','text_color','fill_color','border_color','read_address','write_address'}
    keys(item,allowed,'change');integer(item.get('window'),10,49,'window')
    w=doc.get_window(item['window'])
    if w is None:raise ValueError('Change window missing')
    integer(item.get('index'),0,len(w.all_objects)-1,'index');obj=w.all_objects[item['index']]
    if not isinstance(obj,(CPartObject,CDrawObject)) or getattr(obj,'_raw_payload',None) is not None or getattr(obj,'is_wtk_object',False):raise ValueError('Opaque/WTK objects cannot be edited')
    if isinstance(obj,CPartObject) and obj.part_type not in (21,23,25,26,29,30,33,45):raise ValueError('Unsupported object subtype for editing')
    if getattr(obj,'part_type',None)==PART_WINDOW_BG:raise ValueError('Use page background to edit window background')
    if len(item)==2:raise ValueError('Empty object change')
    if 'rect' in item:rect(item['rect'],w.width,w.height);obj.rect=tuple(item['rect'])
    if 'text' in item:
        if not isinstance(obj,CPartObject):raise ValueError('Text requires CPartObject')
        text(item['text']);obj.set_label(item['text'])
    if {'font_size','font_name','text_color'}&item.keys():
        if not isinstance(obj,CPartObject) or not obj.base.state_labels:raise ValueError('Font requires labeled CPartObject')
        label=obj.base.state_labels[0];name=item.get('font_name',label.font_name);size=item.get('font_size',label.font_size)
        text(name,'font_name');integer(size,8,72,'font_size')
        if obj.use_label_lib:raise ValueError('Label-library fonts require separate resource editing')
        for label in obj.base.state_labels:
            if 'font_name' in item:label.font_name=name
            if 'font_size' in item:label.font_size=size
            if 'text_color' in item:label.text_color=color(item['text_color'])
        if 'font_name' in item or 'font_size' in item:obj._recompute_label_positions()
    if {'fill_color','border_color'}&item.keys():
        if not obj.base.state_colors:raise ValueError('Object has no state colors')
        obj.base.state_colors=[(color(item['fill_color']) if 'fill_color' in item else a,color(item['border_color']) if 'border_color' in item else b) for a,b in obj.base.state_colors]
    for key,method in [('read_address','set_read_address'),('write_address','set_write_address')]:
        if key in item:
            if not isinstance(obj,CPartObject) or obj.part_type not in (23,25,26,29,30):raise ValueError('Address requires supported variable object')
            if key=='write_address' and obj.part_type in (23,30):raise ValueError('Read-only display has no exposed write action')
            _check_address_profile(obj,doc)
            if 'read_address' in item and 'write_address' in item and item['read_address']!=item['write_address']:raise ValueError('Separate read/write bindings are not exposed')
            addr=address(item[key],obj.part_type in (23,25),doc,writable=key=='write_address' or obj.part_type in (25,26,29))
            # These generated controls use shared primary slot 0 for their action;
            # setting dormant slot 1 would not activate a different write address.
            obj.set_read_address(addr)

def _run(source,spec_path,output,mode):
    from emtp_toolkit import EmtpDocument
    from emtp_toolkit.builder import ProjectBuilder
    from emtp_toolkit.crypto import unpack_emtp
    dst=absolute(output);src=absolute(source)
    if dst.exists():raise FileExistsError(dst)
    if dst.suffix.lower()!=src.suffix.lower():raise ValueError('Retain source project extension')
    specfile=absolute(spec_path);specbytes=specfile.read_bytes();spec=read(specfile)
    keys(spec,{'schema','project_title','startup_window','pages','changes','subsystems','hardware_model'},'spec')
    if spec.get('schema')!='superebpro.project.v1':raise ValueError('Unsupported project spec schema')
    src,data,doc,meta=_load(str(src));before=_snapshot(doc);width,height=doc.screen_resolution
    if 'hardware_model' in spec:
        # Qualified same-resolution cMT template route. No guessed resource resizing.
        # Model IDs come from official captures: cMT3072=77, cMT2109X2(V2)=174.
        if mode!='generate' or (doc.sec5.model_id,spec['hardware_model'],width,height)!=(77,174,1024,600):
            raise ValueError('Hardware override only supports generating cMT2109X2(V2) from the official 1024x600 cMT template')
        doc.set_hardware_model(174,width=1024,height=600,resize_base_windows=False)
    pages=spec.get('pages',[]);changes=spec.get('changes',[])
    if not isinstance(pages,list) or not isinstance(changes,list) or len(pages)>40 or len(changes)>2000 or not(pages or changes or spec.get('subsystems')):raise ValueError('Specify pages, changes, or subsystems')
    from . import project_subsystems
    subsystem_added=project_subsystems.apply(doc,spec['subsystems']) if 'subsystems' in spec else {}
    ids=[]
    for p in pages:
        keys(p,{'id','title','background','mode','objects'},'page');integer(p.get('id'),10,49,'page id');ids.append(p['id'])
        text(p.get('title'),'page title');color(p.get('background','#EFF3F7'))
        if p.get('mode') not in ('replace','append'):raise ValueError('Page mode must explicitly be replace or append')
        if mode=='generate' and p['mode']!='replace':raise ValueError('Generate pages require replace mode')
        if not isinstance(p.get('objects'),list) or len(p['objects'])>500:raise ValueError('objects requires list of at most 500')
        if len({x.get('id') for x in p['objects'] if isinstance(x,dict)})!=len(p['objects']):raise ValueError('Duplicate/invalid widget ids')
    if len(ids)!=len(set(ids)):raise ValueError('Duplicate page ids')
    available=set(ids)|{w.slot_index for w in doc.list_windows()}
    for p in pages:
        for item in p['objects']:_widget(item,width,height,available,doc)
    for c in changes:
        if isinstance(c,dict) and c.get('window') in ids:raise ValueError('Do not mix page rebuild and object changes on same page')
    if 'project_title' in spec:text(spec['project_title'],'project title');doc.sec11.project_title=spec['project_title']
    if 'startup_window' in spec:
        integer(spec['startup_window'],10,49,'startup_window')
        if spec['startup_window'] not in available:raise ValueError('Startup page missing')
        doc.set_startup_window(spec['startup_window'])
    builder=ProjectBuilder(doc);manifest=[]
    for p in pages:
        w=builder.window(p['id'],p['title'],bg_color=p.get('background','#EFF3F7'),reset=p['mode']=='replace')
        for item in p['objects']:
            _build_widget(w,item);manifest.append(dict(window=p['id'],id=item['id'],index=len(w.slot.all_objects)-1,type=item['type'],rect=item['rect'],address=item.get('address')))
    touched=set(ids)
    for change in changes:_change(doc,change);touched.add(change['window'])
    after=_snapshot(doc)
    if any(before[k]!=after.get(k) for k in before if k not in touched):raise ValueError('Untouched window changed')
    packed=doc.save();stream,_=unpack_emtp(packed)
    # Preserve extension hint for cMT variant parsing, without temporary project writes.
    from .parser_compat import compatibility
    with compatibility():
        loaded=EmtpDocument.from_archive_stream(stream,format_version=meta['format'],format2_version=meta['format2'],ebpro_version=meta['version'],encrypted=True,hint_cmt=dst.suffix.lower()=='.cmtp')
    if loaded.to_archive_stream()!=stream or _snapshot(loaded)!=after or project_subsystems.snapshot(loaded)!=project_subsystems.snapshot(doc):raise ValueError('Generated project readback failed')
    if src.read_bytes()!=data or specfile.read_bytes()!=specbytes:raise ValueError('Input changed during generation')
    dst.parent.mkdir(parents=True,exist_ok=True)
    with dst.open('xb') as f:f.write(packed)
    result=dict(schema='superebpro.project_build.v1',operation=mode,source=str(src),source_sha256=sha(data),spec_path=str(specfile),spec_sha256=sha(specbytes),output=str(dst),output_sha256=sha(packed),container=meta,canvas=[width,height],full_parser_roundtrip_exact=True,untouched_windows_exact=True,changed_windows=sorted(touched),objects=manifest,window_count=len(loaded.list_windows()),subsystems_added=subsystem_added,subsystems=project_subsystems.snapshot(loaded),compiled=False,runtime_verified=False,scope='Explicit supported fields; Local HMI or declared limited Modbus/S7 variables; vendor template supplies hardware/system resources')
    write(dst.with_suffix(dst.suffix+'.build.json'),result);return result

def generate(spec_path,template,output):
    """Create complete project from an explicit installed vendor blank template."""
    return _run(template,spec_path,output,'generate')

def edit(project,spec_path,output):
    """Edit supported full-parser projects; rebuild/append pages or change objects."""
    return _run(project,spec_path,output,'edit')

def inspect(project,window=None):
    """Inventory a proven lossless project, optionally filtering one window."""
    from .project_subsystems import snapshot
    source,data,doc,meta=_load(project)
    if window is not None:
        integer(window,0,doc.sec1.win_slots-1,'window')
        if doc.get_window(window) is None:raise ValueError('Window does not exist')
    rows=[]
    for w in doc.list_windows():
        if window is not None and w.slot_index!=window:continue
        objects=[]
        for i,obj in enumerate(w.all_objects):
            raw=getattr(obj,'_raw_payload',None) is not None;wtk=getattr(obj,'is_wtk_object',False)
            entry=dict(index=i,class_name=type(obj).__name__,part_type=getattr(obj,'part_type',None),rect=list(obj.rect) if hasattr(obj,'rect') else None,text=getattr(obj,'text',None),opaque=raw,wtk=wtk,object_sha256=_object_hash(obj,doc))
            if hasattr(obj,'base'):entry['state_texts']=[x.text for x in obj.base.state_labels]
            if getattr(obj,'part_type',None) in (23,25,26,29,30) and not raw and not wtk:
                def slot(s):return dict(device=s.device_name,register_code=s.reg_type,address=s.address_str,data_width=s.data_width,tag=s.tag_name)
                entry['address_slots']=[slot(s) for s in obj.slots]
                entry['primary_address']=slot(obj.slots[0]);entry['read_address']=None if obj.part_type==26 else slot(obj.slots[0])
                try:_check_address_profile(obj,doc);shared=True
                except ValueError:shared=False
                entry['write_address']=slot(obj.slots[0]) if shared and obj.part_type in (25,26,29) else None
                entry['shared_primary_binding']=shared
            objects.append(entry)
        rows.append(dict(id=w.slot_index,title=w.title,size=[w.width,w.height],objects=objects))
    return dict(path=str(source),sha256=sha(data),container=meta,hardware_model_id=doc.sec5.model_id,canvas=list(doc.screen_resolution),full_parser_roundtrip_exact=True,windows=rows,subsystems=snapshot(doc),note='Address slots are parsed fields; no PLC communication or runtime verification')

"""Explicit, append-only subsystem construction. No I/O or live connections."""
import ipaddress,math,re

FIELDS={
 'ports':{'name','driver','ip','port','station'},
 'tags':{'name','address','comment'},
 'labels':{'name','texts','description'},
 'alarms':{'kind','address','message','ack_address','trigger_on','threshold','condition'},
 'datalogs':{'name','address','interval_sec','trigger_address','channels'},
 'recipes':{'name','columns','records'},
 'macros':{'name','code','id','periodic','period_ms','run_on_init'},
}
DRIVERS={'modbus_tcp','siemens_s7_1200_1500'}
FORMATS={'uint16':2,'int16':3,'uint32':4,'int32':5,'float32':6}
CONDITIONS={'lt':5,'gt':4,'eq':2,'ne':3,'le':7,'ge':6}

def keys(d,allowed,label):
    if not isinstance(d,dict) or set(d)-allowed:raise ValueError(f'{label}: invalid object or unknown fields')
def text(v,label,maxlen=120):
    if not isinstance(v,str) or not 1<=len(v)<=maxlen or any(ord(c)>65535 or c in '\0\r\n' for c in v):raise ValueError(f'{label}: invalid text')
def integer(v,lo,hi,label):
    if type(v) is not int or not lo<=v<=hi:raise ValueError(f'{label}: integer {lo}..{hi} required')
def number(v,lo,hi,label):
    if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError(f'{label}: number outside range')
def address(v,bit=None):
    if not isinstance(v,str) or not re.fullmatch(r'L[WB][0-9]{1,5}',v):raise ValueError('Subsystem address must be Local HMI LW/LB without dash')
    if bit is not None and not v.startswith('LB' if bit else 'LW'):raise ValueError('Subsystem register type mismatch')
    integer(int(v[2:]),0,12999 if v.startswith('LB') else 65535,'address')
def unique(rows,key,existing,label):
    values=[r[key] for r in rows]
    if len(set(values))!=len(values) or set(values)&set(existing):raise ValueError(f'Duplicate existing or new {label}')

def validate(spec,doc=None):
    keys(spec,set(FIELDS),'subsystems')
    for kind,rows in spec.items():
        if not isinstance(rows,list) or len(rows)>256:raise ValueError(kind+' requires at most 256 items')
        for row in rows:
            keys(row,FIELDS[kind],kind)
            if kind in ('ports','tags','labels','datalogs','recipes','macros'):text(row.get('name'),'name')
            if kind=='ports':
                if row.get('driver') not in DRIVERS:raise ValueError('Unsupported driver')
                try:ipaddress.IPv4Address(row.get('ip',''))
                except (ValueError,TypeError) as exc:raise ValueError('Invalid IPv4 address') from exc
                integer(row.get('port',502 if row['driver']=='modbus_tcp' else 102),1,65535,'port')
                integer(row.get('station',1),0,255,'station')
            elif kind=='tags':
                address(row.get('address'))
                if 'comment' in row:text(row['comment'],'comment')
            elif kind=='labels':
                if not isinstance(row.get('texts'),list) or not 1<=len(row['texts'])<=32:raise ValueError('Label requires 1..32 state texts')
                for v in row['texts']:text(v,'label text')
                if 'description' in row:text(row['description'],'description')
            elif kind=='alarms':
                if row.get('kind') not in ('bit','word'):raise ValueError('Alarm kind must be bit/word')
                bit=row['kind']=='bit';address(row.get('address'),bit);text(row.get('message'),'alarm message')
                if bit:
                    if set(row)&{'threshold','condition'}:raise ValueError('Bit alarm cannot have word condition')
                    if 'ack_address' in row:address(row['ack_address'],True)
                    if 'trigger_on' in row and type(row['trigger_on']) is not bool:raise ValueError('trigger_on requires bool')
                else:
                    if set(row)&{'ack_address','trigger_on'}:raise ValueError('Word alarm cannot have bit options')
                    number(row.get('threshold'),-32768,65535,'threshold')
                    if row.get('condition','gt') not in CONDITIONS:raise ValueError('Invalid alarm condition')
            elif kind=='datalogs':
                address(row.get('address'),False)
                if 'trigger_address' in row:
                    address(row['trigger_address'],True)
                    if 'interval_sec' in row:raise ValueError('Choose trigger or periodic sampling')
                else:number(row.get('interval_sec',1),0.1,3600,'interval_sec')
                if not isinstance(row.get('channels'),list) or not 1<=len(row['channels'])<=32:raise ValueError('Sampling requires 1..32 channels')
                for c in row['channels']:
                    keys(c,{'name','type'},'channel');text(c.get('name'),'channel name')
                    if c.get('type') not in FORMATS:raise ValueError('Unsupported sampling type')
                unique(row['channels'],'name',[],'channel')
            elif kind=='recipes':
                cols=row.get('columns');records=row.get('records',[])
                if not isinstance(cols,list) or not 1<=len(cols)<=32 or not isinstance(records,list) or len(records)>1000:raise ValueError('Recipe size exceeds profile')
                for c in cols:
                    keys(c,{'name','type','decimals','display_width'},'recipe column');text(c.get('name'),'column name')
                    if c.get('type') not in ('uint16','int16','uint32','float32'):raise ValueError('Unsupported recipe type')
                    integer(c.get('decimals',0),0,6,'decimals');integer(c.get('display_width',10),1,80,'display_width')
                unique(cols,'name',[],'recipe column')
                for rec in records:
                    if not isinstance(rec,dict) or set(rec)!={c['name'] for c in cols}:raise ValueError('Recipe record must provide every column exactly')
                    for c in cols:
                        v=rec[c['name']];ranges={'uint16':(0,65535),'int16':(-32768,32767),'uint32':(0,4294967295),'float32':(-3e38,3e38)}
                        (number if c['type']=='float32' else integer)(v,*ranges[c['type']],c['name'])
            elif kind=='macros':
                code=row.get('code')
                if not isinstance(code,str) or not 1<=len(code)<=32768 or '\0' in code:raise ValueError('Invalid macro source')
                integer(row.get('id'),0,255,'macro id');integer(row.get('period_ms',1000),100,3600000,'period_ms')
                for k in ('periodic','run_on_init'):
                    if k in row and type(row[k]) is not bool:raise ValueError(k+' requires bool')
    existing={} if doc is None else dict(ports=[p.device_name for p in doc.ports],tags=[t.tag_name for t in doc.tags],labels=[x.label_name for x in doc.labels],datalogs=[x.description for x in doc.datalogs],recipes=[x.name for x in doc.recipes.tables],macros=[m.macro_name for m in doc.macros])
    for kind in ('ports','tags','labels','datalogs','recipes','macros'):unique(spec.get(kind,[]),'name',existing.get(kind,[]),kind)
    unique(spec.get('macros',[]),'id',[] if doc is None else [m.macro_id for m in doc.macros],'macro id')

def apply(doc,spec):
    """Append validated subsystem definitions to an in-memory document."""
    from emtp_toolkit import ProjectBuilder
    validate(spec,doc);p=ProjectBuilder(doc)
    for r in spec.get('ports',[]):
        options=dict(name=r['name'],ip=r['ip'],port=r.get('port',502 if r['driver']=='modbus_tcp' else 102),station_no=r.get('station',1))
        if r['driver']=='modbus_tcp':p.add_modbus_tcp(options.pop('name'),**options)
        else:p.add_ethernet_plc(r['driver'],**options)
    for r in spec.get('tags',[]):p.add_tag(r['name'],r['address'],comment=r.get('comment',''))
    for r in spec.get('labels',[]):p.add_label(r['name'],{0:r['texts']},description=r.get('description',''))
    for r in spec.get('alarms',[]):
        if r['kind']=='bit':p.add_bit_alarm(r['address'],r['message'],trigger_on=r.get('trigger_on',True),ack_address=r.get('ack_address'))
        else:p.add_word_alarm(r['address'],r['message'],condition=CONDITIONS[r.get('condition','gt')],threshold=r['threshold'])
    for r in spec.get('datalogs',[]):
        channels=[(c['name'],FORMATS[c['type']]) for c in r['channels']]
        if 'trigger_address' in r:p.add_triggered_datalog(r['name'],r['address'],r['trigger_address'],channels=channels)
        else:p.add_periodic_datalog(r['name'],r['address'],interval_sec=r.get('interval_sec',1),channels=channels)
    for r in spec.get('recipes',[]):p.add_recipe_table(r['name'],r['columns'],r.get('records',[]))
    for r in spec.get('macros',[]):p.add_macro(r['name'],r['code'],macro_id=r['id'],periodic=r.get('periodic',False),period_ms=r.get('period_ms',1000),run_on_init=r.get('run_on_init',False))
    return {k:len(v) for k,v in spec.items()}

def snapshot(doc):
    """Serializable inventory, not a claim of controller or runtime validation."""
    return dict(ports=[dict(name=p.device_name,driver=p.driver_id,ip=p.ip_address,port=p.tcp_port) for p in doc.ports],tags=len(doc.tags),labels=len(doc.labels),alarms=len(doc.eventlogs),datalogs=len(doc.datalogs),recipes=len(doc.recipes.tables),macros=[dict(id=m.macro_id,name=m.macro_name,source=m.source_code) for m in doc.macros])

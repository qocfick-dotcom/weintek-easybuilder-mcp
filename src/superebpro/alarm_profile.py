"""Official 6.10.02.284 default alarm display, with opaque column settings.

The toolkit's generic alarm-column parser cannot read this default object.
We match the complete observed prefix and decode only the standard base;
unknown profiles fail, rather than searching for an apparent next object.
"""
from pathlib import Path
from types import MethodType
from .core import read,sha

def sample():
    root=Path(__file__).resolve().parent/'data'
    meta=read(root/'alarm_display_492.json');raw=(root/'alarm_display_492.bin').read_bytes()
    if sha(raw)!=meta['sha256'] or len(raw)!=1199 or meta['prefix_bytes']!=716:raise ValueError('Alarm profile integrity check failed')
    return raw,meta

def serialize(obj,writer):
    if writer.archive_version!=492:raise ValueError('Alarm display profile requires archive 492')
    raw,_=sample();writer.write_bytes(raw[:716]);obj.base.write_to(writer,use_label_lib=0);writer.write_u8(0)

def try_read(obj,reader):
    if not reader.remaining or reader._buf[reader.pos]!=38:return False
    raw,_=sample();start=reader.pos
    if reader.archive_version!=492 or reader.remaining<716 or bytes(reader._buf[start:start+716])!=raw[:716]:
        raise ValueError('Unqualified alarm display column profile; obtain official native evidence')
    from emtp_toolkit.objects import CBaseObjectData
    reader.read_bytes(716);obj.part_type=38;obj.is_wtk_object=False;obj.use_label_lib=0
    obj.base=CBaseObjectData.read_from(reader,use_label_lib=0)
    if obj.base.obj_type!=38 or obj.base.state_count!=1 or len(obj.base.state_labels)!=11 or reader.read_u8()!=0:
        raise ValueError('Alarm display base profile differs')
    obj._raw_payload=bytes(reader._buf[start:reader.pos]);obj._raw_nested_cobjects=[]
    obj._alarm_profile=True;obj.serialize_to=MethodType(serialize,obj)
    return True

def make(rect,*,bg_color=None,header_bg_color=None,text_color=None,grid_color=None,message_chars=50):
    from emtp_toolkit.objects import CPartObject
    from emtp_toolkit.carchive import CArchiveReader
    from .project_builder import color
    raw,_=sample();obj=CPartObject();r=CArchiveReader(raw,archive_version=492);r.is_cmt_model=True
    if not try_read(obj,r) or r.pos!=len(raw):raise ValueError('Alarm sample decode incomplete')
    if type(message_chars) is not int or not 1<=message_chars<=255:raise ValueError('Alarm message_chars must be 1..255; zero is rejected by the official compiler')
    # Official Sort-grid calibration 0 -> 50 changed body byte 1033.
    # This overloaded label byte is column character count, not a font charset.
    obj.base.state_labels[6].charset_aux=message_chars
    old=obj.base.rect;dx,dy=rect[0]-old[0],rect[1]-old[1];obj.base.rect=tuple(rect)
    for label in obj.base.state_labels:label.label_x+=dx;label.label_y+=dy
    colors=obj.base.state_colors
    if bg_color is not None:
        c=color(bg_color);colors[0]=(c,colors[0][1]);colors[2]=(c,colors[2][1]);obj.base.state_labels[1].text_color=c
    if header_bg_color is not None:colors[1]=(color(header_bg_color),colors[1][1])
    if text_color is not None:obj.base.state_labels[0].text_color=color(text_color)
    if grid_color is not None:
        c=color(grid_color);obj.base.state_colors=[(a,c) for a,b in colors]
        for i in (4,6,7,8,9,10):obj.base.state_labels[i].text_color=c
    return obj

import copy
from pathlib import Path
import pytest
pytest.importorskip('emtp_toolkit')
from emtp_toolkit import EmtpDocument
from superebpro import core,project_builder as pb

@pytest.fixture
def setup(tmp_path):
    # Package blank template is a test input, not an installed vendor template.
    source=tmp_path/'blank.emtp';source.write_bytes(EmtpDocument.new_blank().save())
    spec={'schema':'superebpro.project.v1','startup_window':10,'pages':[
        {'id':10,'title':'Home','mode':'replace','objects':[
            {'id':'text','type':'text','rect':[10,10,300,70],'text':'Offline','bold':True},
            {'id':'value','type':'numeric_display','rect':[10,100,200,150],'address':'LW1000'},
            {'id':'nav','type':'navigation','rect':[10,200,200,270],'target_window':11}]},
        {'id':11,'title':'Params','mode':'replace','objects':[
            {'id':'input','type':'numeric_input','rect':[10,100,200,150],'address':'LW1000'}]}]}
    sp=tmp_path/'spec.json';core.write(sp,spec)
    return source,sp,spec

def test_generate_and_readback_preserves_template_windows(setup,tmp_path):
    source,sp,spec=setup;before=source.read_bytes();out=tmp_path/'new.emtp'
    report=pb.generate(str(sp),str(source),str(out));doc=EmtpDocument.load(out)
    assert source.read_bytes()==before and report['full_parser_roundtrip_exact'] and report['untouched_windows_exact']
    assert len(doc.get_window(10).all_objects)==4 and len(doc.get_window(11).all_objects)==2
    assert doc.get_window(10).all_objects[2].slots[0].address_str=='1000'
    scanned=pb.inspect(str(out),10)
    assert len(scanned['windows'])==1 and scanned['windows'][0]['objects'][2]['primary_address']['address']=='1000'
    with pytest.raises(FileExistsError):pb.generate(str(sp),str(source),str(out))

def test_edit_text_geometry_style_address_and_new_page(setup,tmp_path):
    source,sp,spec=setup;generated=tmp_path/'generated.emtp';pb.generate(str(sp),str(source),str(generated))
    changes={'schema':'superebpro.project.v1','changes':[
        {'window':10,'index':1,'text':'Changed','rect':[30,20,350,80],'font_size':24,'text_color':'#235678'},
        {'window':10,'index':2,'read_address':'LW1200'}],
        'pages':[{'id':12,'title':'New page','mode':'replace','objects':[{'id':'rect','type':'rectangle','rect':[10,10,100,100],'fill_color':'#123456'}]}]}
    sp2=tmp_path/'edit.json';core.write(sp2,changes);out=tmp_path/'edited.emtp';before=generated.read_bytes()
    result=pb.edit(str(generated),str(sp2),str(out));d=EmtpDocument.load(out);title=d.get_window(10).all_objects[1]
    assert generated.read_bytes()==before and result['untouched_windows_exact']
    assert title.text=='Changed' and title.rect==(30,20,350,80)
    assert title.base.state_labels[0].font_size==24 and title.base.state_labels[0].style_flags&1
    assert d.get_window(10).all_objects[2].slots[0].address_str=='1200'
    assert d.get_window(12).title=='New page'

def test_shared_primary_write_address_changes_action_binding(setup,tmp_path):
    source,sp,spec=setup;generated=tmp_path/'generated.emtp';pb.generate(str(sp),str(source),str(generated))
    core.write(sp,{'schema':'superebpro.project.v1','changes':[{'window':11,'index':1,'write_address':'LW1500'}]})
    out=tmp_path/'binding.emtp';pb.edit(str(generated),str(sp),str(out));d=EmtpDocument.load(out)
    assert d.get_window(11).all_objects[1].slots[0].address_str=='1500'
    assert d.get_window(11).all_objects[1].slots[1].address_str=='0'

def test_unknown_address_control_mode_rejected():
    from emtp_toolkit.objects import CPartObject
    d=EmtpDocument.new_blank();w=d.create_window(10,'Home');obj=CPartObject.make_numeric_input('LW100',(20,20,200,80));w.add_object(obj)
    obj.ctrl_flags=(16,obj.ctrl_flags[1],obj.ctrl_flags[2])
    with pytest.raises(ValueError,match='control mode'):pb._change(d,{'window':10,'index':1,'write_address':'LW200'})
    assert obj.slots[0].address_str=='100'

@pytest.mark.parametrize('bad',['unknown','bounds','dangling','address','mode'])
def test_invalid_specs_never_write(setup,tmp_path,bad):
    source,sp,spec=setup
    if bad=='unknown':spec['pages'][0]['objects'][0]['typo']=1
    elif bad=='bounds':spec['pages'][0]['objects'][0]['rect']=[0,0,9000,9000]
    elif bad=='dangling':spec['pages'][0]['objects'][2]['target_window']=49
    elif bad=='address':spec['pages'][0]['objects'][1]['address']='LB100'
    elif bad=='mode':spec['pages'][0].pop('mode')
    core.write(sp,spec);out=tmp_path/'invalid.emtp'
    with pytest.raises(ValueError):pb.generate(str(sp),str(source),str(out))
    assert not out.exists()

def test_declared_plc_binding_and_subsystems(setup,tmp_path):
    source,sp,spec=setup
    spec['subsystems']={'ports':[{'name':'PLC','driver':'siemens_s7_1200_1500','ip':'192.0.2.10'}],
       'alarms':[{'kind':'bit','address':'LB110','message':'Test alarm'}]}
    spec['pages'][0]['objects'][1]['address']='PLC:MW-100'
    core.write(sp,spec);out=tmp_path/'plc.emtp';r=pb.generate(str(sp),str(source),str(out));d=EmtpDocument.load(out)
    slot=d.get_window(10).all_objects[2].slots[0]
    assert slot.device_name=='PLC' and slot.reg_type==108 and slot.address_str=='100'
    assert r['subsystems_added']=={'ports':1,'alarms':1} and len(d.eventlogs)==1
    with pytest.raises(ValueError):pb.address('Missing:MW-100',False,d)
    with pytest.raises(ValueError):pb.address('PLC:MW-100',True,d)
    with pytest.raises(ValueError):pb.address('PLC:I-100.0',True,d,writable=True)
    with pytest.raises(ValueError):pb.address('PLC:M-100',True,d)
    assert pb.address('PLC:M-10.1',True,d).format_address_str()=='101'

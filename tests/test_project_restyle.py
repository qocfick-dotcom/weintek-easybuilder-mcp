import copy
import pytest
from emtp_toolkit import EmtpDocument
from emtp_toolkit.builder import ProjectBuilder
from superebpro import core,project_restyle as pr,project_builder as pb

def fixture(tmp_path):
    d=EmtpDocument.new_blank();b=ProjectBuilder(d);w=b.window(301,'Manual',reset=True)
    w.add_bit_switch('LB120',(20,80,140,120),style=1,off_text='HOME',on_text='HOME')
    w.add_numeric_input('LW400',(160,80,280,120),low_limit=-10,high_limit=50)
    w.add_text('Old heading',(20,20,400,50))
    src=tmp_path/'source.emtp';src.write_bytes(d.save())
    spec={'schema':'superebpro.restyle.v1','source_sha256':core.sha(src.read_bytes()),'pages':[{'window':301,'omit_static':[3],'items':[
        {'native':0},{'widget':{'id':'background','type':'rectangle','rect':[0,55,799,479],'fill_color':'#EDF2F7'}},
        {'native':1,'style':{'rect':[420,100,580,142],'font_size':14,'text_color':'#1F2D3D','flat_colors':['#FFFFFF','#EAF1FF']}},
        {'native':2,'style':{'rect':[160,100,300,142],'font_size':20,'text_color':'#347BEB'}}]}]}
    sp=tmp_path/'spec.json';core.write(sp,spec)
    return src,sp,spec

def test_existing_page_keeps_actions_limits_and_permission_bytes(tmp_path):
    src,sp,spec=fixture(tmp_path);plan=tmp_path/'plan.json';out=tmp_path/'out.emtp'
    pr.plan(str(src),str(sp),str(plan));r=pr.apply(str(plan),str(out))
    _,_,a,_=pb._load(str(src));_,_,b,_=pb._load(str(out))
    for si,ti in [(1,2),(2,3)]:
        old=a.get_window(301).all_objects[si];new=b.get_window(301).all_objects[ti]
        assert old.ctrl_flags==new.ctrl_flags and old.vis_sec_flags==new.vis_sec_flags
        assert old.type_params==new.type_params and old.slots==new.slots
        pr.assert_functional_equal(old,new,b)
    assert r['all_retained_functional_bytes_exact']

@pytest.mark.parametrize('kind',['drop_control','new_write','changed_input','unknown_style','duplicate','system'])
def test_invalid_requests_do_not_write(tmp_path,kind):
    src,sp,spec=fixture(tmp_path);page=spec['pages'][0]
    if kind=='drop_control':page['omit_static'].append(1);page['items'].pop(2)
    if kind=='new_write':page['items'].append({'widget':{'id':'write','type':'word_set','rect':[0,0,100,50],'address':'LW100','value':1}})
    if kind=='changed_input':spec['source_sha256']='0'*64
    if kind=='unknown_style':page['items'][2]['style']['read_address']='LB121'
    if kind=='duplicate':page['items'].append({'native':1})
    if kind=='system':page['window']=50
    core.write(sp,spec);out=tmp_path/'bad.json'
    with pytest.raises(ValueError):pr.plan(str(src),str(sp),str(out))
    assert not out.exists()

def test_changed_plan_input_requires_new_plan(tmp_path):
    src,sp,spec=fixture(tmp_path);plan=tmp_path/'plan.json';pr.plan(str(src),str(sp),str(plan))
    spec['pages'][0]['items'][2]['style']['font_size']=15;core.write(sp,spec)
    out=tmp_path/'out.emtp'
    with pytest.raises(ValueError,match='Plan or inputs changed'):pr.apply(str(plan),str(out))
    assert not out.exists()

def test_nonvisual_mutation_and_opaque_styles_rejected(tmp_path):
    src,sp,spec=fixture(tmp_path);_,_,d,_=pb._load(str(src));o=d.get_window(301).all_objects[1]
    changed=copy.deepcopy(o);changed.slots[0].address_str='999'
    with pytest.raises(ValueError,match='Non-appearance'):pr.assert_functional_equal(o,changed,d)
    o._raw_payload=b'opaque'
    with pytest.raises(ValueError,match='Opaque'):pr._visual_clone(o,{'rect':[10,10,100,50]},d)

def test_four_state_input_skin_keeps_state_and_behavior(tmp_path):
    src,sp,spec=fixture(tmp_path)
    _,_,d,_=pb._load(str(src));old=d.get_window(301).all_objects[2]
    assert old.base.state_count==4
    spec['pages'][0]['items'][3]['style']['flat_colors']=['#FFFFFF','#EAF1FF','#EDF2F7','#EDF2F7']
    core.write(sp,spec);plan=tmp_path/'four.json';out=tmp_path/'four.emtp'
    pr.plan(str(src),str(sp),str(plan));pr.apply(str(plan),str(out))
    _,_,result,_=pb._load(str(out));new=result.get_window(301).all_objects[3]
    assert new.base.state_count==4
    assert old.base.state_labels[1:]==new.base.state_labels[1:]
    assert old.base.state_labels[0].align==new.base.state_labels[0].align
    pr.assert_functional_equal(old,new,result)

def test_numeric_hidden_configuration_cannot_change(tmp_path):
    src,sp,spec=fixture(tmp_path);_,_,d,_=pb._load(str(src));old=d.get_window(301).all_objects[2]
    new=copy.deepcopy(old);new.base.state_labels[2].font_name='Changed address carrier'
    with pytest.raises(ValueError,match='Numeric auxiliary'):pr.assert_functional_equal(old,new,d)
    with pytest.raises(ValueError,match='Numeric display-format'):pr._visual_clone(old,{'align':1},d)

import json,struct
from pathlib import Path
import pytest
from superebpro import core

def test_vendor_integrity():
    assert core.doctor()['vendor_integrity_errors']==[]

def test_isolated_workspace_and_no_overwrite(tmp_path):
    src=tmp_path/'sample.cmtp';src.write_bytes(b'project identity')
    dst=tmp_path/'workspace';r=core.workspace_create(str(src),str(dst))
    assert Path(r['project']).read_bytes()==src.read_bytes()
    with pytest.raises(FileExistsError):core.workspace_create(str(src),str(dst))
    with pytest.raises(ValueError):core.project_inspect('relative.cmtp')

def test_generate_all_example_packets_and_compare(tmp_path):
    spec=Path(__file__).parents[1]/'examples/native_page.json';out=tmp_path/'build'
    result=core.native_build(str(spec),str(out));assert len(result['packages'])==7
    for row in result['packages']:
        p=out/row['file'];assert core.native_inspect(str(p))['count']==row['objects']
        assert core.native_compare(str(p),str(p))['ordered_object_bodies_equal']
    p=out/'002_numeric.bin';q=tmp_path/'changed.bin';data=bytearray(p.read_bytes());data[-1]^=1;q.write_bytes(data)
    assert not core.native_compare(str(p),str(q))['ordered_object_bodies_equal']
    with pytest.raises(RuntimeError):core.native_build(str(spec),str(out))

def test_invalid_spec_leaves_no_output(tmp_path):
    spec=tmp_path/'bad.json';spec.write_text(json.dumps(dict(canvas=[800,480],batches=[])))
    output=tmp_path/'output'
    with pytest.raises(RuntimeError):core.native_build(str(spec),str(output))
    assert not output.exists()

def test_token_only_comparison(tmp_path):
    p=core.VENDOR/'pro_full_hmi_learning_20261126/functionkey_to12.bin'
    q=tmp_path/'copy.bin';data=bytearray(p.read_bytes());struct.pack_into('<I',data,2,123);q.write_bytes(data)
    r=core.native_compare(str(p),str(q));assert r['copy_token_only_equal'] and r['ordered_object_bodies_equal']

def test_malformed_archive_rejected(tmp_path):
    p=tmp_path/'bad.bin';p.write_bytes(b'not a native packet')
    with pytest.raises(ValueError):core.native_inspect(str(p))

def test_geometry_learning_relayout_and_style(tmp_path):
    base=core.VENDOR/'pro_full_hmi_learning_20261126'
    source=base/'functionkey_previous_release.bin';moved=base/'functionkey_moved.bin'
    restored=tmp_path/'restored.bin';restored.write_bytes(source.read_bytes())
    inventory=tmp_path/'inventory.json'
    core.native_learn_geometry(str(source),str(moved),str(restored),str(inventory))
    inv=core.read(inventory);obj=inv['objects'][0]
    layout=tmp_path/'layout.json';core.write(layout,dict(canvas=[1024,600],objects=[dict(id=obj['id'],x=40,y=40)]))
    out=tmp_path/'relayout.bin';core.native_relayout(str(inventory),str(layout),str(out))
    assert core.native_inspect(str(out))['bbox'][:2]==[40,40]
    settings=core.read(layout);settings['styles']={obj['id']:dict(font='微软雅黑',size=14,color='#23343A')};core.write(layout,settings)
    styled=tmp_path/'styled.bin';r=core.native_style(str(inventory),str(layout),str(styled));assert r['original_controls_retained']
    audit=core.read(styled.with_suffix('.bin.json'))['style_audit'][0]
    assert audit['prefix_actions_security_exact'] and audit['suffix_exact'] and audit['both_caption_records_exact']
    # Changing a source after proof creation must fail, never silently rebase.
    inv['source_sha256']='0'*64;core.write(inventory,inv)
    with pytest.raises(ValueError):core.native_relayout(str(inventory),str(layout),str(tmp_path/'bad.bin'))

def test_button_codec(tmp_path):
    spec=tmp_path/'button.json';core.write(spec,dict(canvas=[1024,600],batches=[dict(type='button',items=[dict(address='1200',x=40,y=40,width=128,height=60,text='测试',value=11)])]))
    result=core.native_build(str(spec),str(tmp_path/'build'));assert result['packages'][0]['objects']==1

import json,struct
from pathlib import Path
import pytest
pytest.importorskip('emtp_toolkit')
from emtp_toolkit.crypto import pack_emtp,unpack_emtp
from superebpro import core,direct

@pytest.fixture
def fixture(tmp_path):
    packet=core.VENDOR/'pro_native_overview_20261126/samples/rect_border_neutral_03.bin'
    body=core.load_native().split(packet.read_bytes())['records'][0]['body']
    project=tmp_path/'fixture.cmtp'
    project.write_bytes(pack_emtp(b'fixture-envelope'+b'\x01\x80'+body+b'opaque-test-tail',format_code=492,format2=492,version='6.10.02.284'))
    return project,packet

def test_container_and_parser_failure_are_distinct(fixture,tmp_path):
    p,packet=fixture;r=direct.inspect(str(p));assert r['container_roundtrip_exact'] and not r['full_parser_supported']
    out=tmp_path/'copy.cmtp';direct.roundtrip(str(p),str(out));assert out.read_bytes()==p.read_bytes()
    with pytest.raises(FileExistsError):direct.roundtrip(str(p),str(out))

def test_color_only_and_stale_plan(fixture,tmp_path):
    p,packet=fixture;plan=tmp_path/'plan.json';original=p.read_bytes()
    r=direct.plan_color(str(p),str(packet),0,'#123456','#234567',str(plan))
    out=tmp_path/'edited.cmtp';proof=direct.apply_color(str(plan),str(out));a,_=unpack_emtp(p);b,_=unpack_emtp(out)
    assert len(a)==len(b) and proof['other_plaintext_bytes_exact']
    assert {i for i,(x,y) in enumerate(zip(a,b)) if x!=y}=={r['offset']+i for i in r['changed_offsets']}
    assert p.read_bytes()==original
    data=core.read(plan);data['offset']+=1;core.write(plan,data)
    with pytest.raises(ValueError):direct.apply_color(str(plan),str(tmp_path/'rejected.cmtp'))

def test_ambiguous_match_rejected(fixture,tmp_path):
    p,packet=fixture;s,m=unpack_emtp(p);p.write_bytes(pack_emtp(s+s,format_code=492,format2=492,version='6.10.02.284'))
    with pytest.raises(ValueError,match='not unique'):direct.plan_color(str(p),str(packet),0,'#123456','#234567',str(tmp_path/'plan.json'))

def test_unqualified_version_rejected(fixture,tmp_path):
    p,packet=fixture;s,m=unpack_emtp(p);p.write_bytes(pack_emtp(s,format_code=492,format2=493,version='6.10.02.421'))
    with pytest.raises(ValueError,match='profile requires'):direct.plan_color(str(p),str(packet),0,'#123456','#234567',str(tmp_path/'plan.json'))

def test_nonobject_boundary_rejected(fixture,tmp_path):
    p,packet=fixture;s,m=unpack_emtp(p);s=s.replace(b'\x01\x80',b'\x00\x00',1)
    p.write_bytes(pack_emtp(s,format_code=492,format2=492,version='6.10.02.284'))
    with pytest.raises(ValueError,match='boundary'):direct.plan_color(str(p),str(packet),0,'#123456','#234567',str(tmp_path/'plan.json'))

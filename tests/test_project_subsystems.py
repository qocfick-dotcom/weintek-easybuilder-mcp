import pytest
pytest.importorskip('emtp_toolkit')
from emtp_toolkit import EmtpDocument
from emtp_toolkit.crypto import unpack_emtp
from superebpro import project_subsystems as ps

def example():
    return dict(
      ports=[dict(name='SamplePLC',driver='modbus_tcp',ip='192.0.2.10')],
      tags=[dict(name='SampleValue',address='LW100')],
      labels=[dict(name='SampleStates',texts=['Stopped','Running'])],
      alarms=[dict(kind='bit',address='LB100',message='Bit alarm',ack_address='LB101'),dict(kind='word',address='LW100',message='High value',threshold=80)],
      datalogs=[dict(name='SampleLog',address='LW100',interval_sec=1,channels=[dict(name='Value',type='uint16')])],
      recipes=[dict(name='SampleRecipe',columns=[dict(name='Target',type='uint16'),dict(name='Speed',type='float32')],records=[dict(Target=100,Speed=12.5)])],
      macros=[dict(name='SampleInit',id=0,code='short value = 42\nSetData(value, "Local HMI", LW, 100, 1)',run_on_init=True)])

def test_subsystems_roundtrip_and_meaning(tmp_path):
    d=EmtpDocument.new_blank();ps.apply(d,example());raw=d.save();p=tmp_path/'test.emtp';p.write_bytes(raw);parsed=EmtpDocument.load(p)
    assert unpack_emtp(raw)[0]==parsed.to_archive_stream()
    assert parsed.ports[-1].ip_address=='192.0.2.10' and parsed.ports[-1].tcp_port==502
    assert parsed.labels[-1].state_count==2 and parsed.labels[-1].get_text(0,1)=='Running'
    assert parsed.tags[-1].address_str=='100'
    assert parsed.datalogs[-1].interval_or_limit==1000
    assert parsed.recipes.tables[-1].record_count==1
    assert 'SetData(value' in parsed.macros[-1].source_code
    assert ps.snapshot(parsed)==ps.snapshot(d)

def test_unknown_and_ambiguous_subsystems_rejected():
    with pytest.raises(ValueError):ps.validate({'unknown':[]})
    with pytest.raises(ValueError):ps.validate({'ports':[dict(name='PLC',driver='modbus_tcp',ip='999.1.2.3')]})
    with pytest.raises(ValueError):ps.validate({'alarms':[dict(kind='bit',address='LW100',message='Wrong register')]})
    with pytest.raises(ValueError):ps.validate({'datalogs':[dict(name='x',address='LW100',interval_sec=1,trigger_address='LB100',channels=[dict(name='Value',type='uint16')])]})
    with pytest.raises(ValueError):ps.validate({'recipes':[dict(name='x',columns=[dict(name='Set',type='uint16')],records=[dict(Set=-1)])]})

def test_no_silent_existing_replacement():
    d=EmtpDocument.new_blank();spec=example();ps.apply(d,spec);before=d.save()
    with pytest.raises(ValueError):ps.apply(d,spec)
    assert d.save()==before

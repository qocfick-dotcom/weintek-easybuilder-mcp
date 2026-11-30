import pytest
pytest.importorskip('emtp_toolkit')
from emtp_toolkit.carchive import CArchiveReader,CArchiveWriter
from emtp_toolkit.subsystems import CDataLog
from superebpro.datalog_compat import HEADER,WriterProxy,make_reader

def sample():
    d=CDataLog.make_periodic('Qualified sample','LW100',channels=[('Value',2)])
    d.chan_ver=2;d.chan_flags=32;d._compat_v2_extension=HEADER
    w=CArchiveWriter(archive_version=492);d.serialize_to(WriterProxy(w,d));return w.to_bytes()

def test_v2_channel_boundary_and_exact_roundtrip():
    raw=sample();r=CArchiveReader(raw+b'tail',archive_version=492);d=CDataLog();e=[]
    make_reader(CDataLog.deserialize_from,CDataLog.serialize_to,e)(d,r)
    assert r.pos==len(raw) and len(d.channels)==1 and d.channels[0].channel_name=='Value'
    w=CArchiveWriter(archive_version=492);d.serialize_to(w);assert w.to_bytes()==raw
    assert e[0]['kind']=='datalog_v2_single_channel'

def test_unknown_v2_profile_rejected():
    raw=sample();at=raw.find(HEADER);assert at>=0
    changed=raw[:at]+b'\x03'+raw[at+1:]
    d=CDataLog()
    with pytest.raises(ValueError,match='extension'):
        make_reader(CDataLog.deserialize_from,CDataLog.serialize_to,[])(d,CArchiveReader(changed,archive_version=492))

def test_v1_unchanged():
    d=CDataLog.make_periodic('Original sample','LW100',channels=[('A',2),('B',6)]);w=CArchiveWriter(archive_version=492);d.serialize_to(w);raw=w.to_bytes()
    other=CDataLog();e=[];r=CArchiveReader(raw,archive_version=492)
    make_reader(CDataLog.deserialize_from,CDataLog.serialize_to,e)(other,r)
    assert r.pos==len(raw) and len(other.channels)==2 and e==[]

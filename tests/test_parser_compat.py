import struct
import pytest
pytest.importorskip('emtp_toolkit')
from emtp_toolkit.carchive import CArchiveReader,CArchiveWriter,CArchiveError
from emtp_toolkit.objects import CPartObject
from emtp_toolkit.wtk import WtkPlcAddress
from superebpro.parser_compat import compatibility


def trigger_fixture():
    writer=CArchiveWriter(archive_version=492)
    # Prefix CObject ensures subsequent embedded objects share an existing class ref.
    writer.write_object(CPartObject.make_text('Before',(0,0,100,30)))
    obj=CPartObject();obj.part_type=112
    payload=CArchiveWriter(archive_version=492)
    payload.write_u8(112);payload.write_u16(2)
    payload.write_u16(4);payload.write_u16(0);payload.write_std_wstring('')
    payload.write_u8(0);WtkPlcAddress().write_to(payload)
    payload.write_u8(4);payload.write_std_wstring('');payload.write_u16(1)
    payload.write_std_wstring('');payload.write_u32(0)
    payload.write_u32(5);payload.write_bytes(b'abcde')
    obj._raw_payload=payload.to_bytes()
    writer.write_object(obj)
    writer.write_object(CPartObject.make_text('After',(0,80,100,110)))
    return writer.to_bytes()


def test_trigger_counted_boundary_preserves_following_peer_object():
    original=trigger_fixture();reader=CArchiveReader(original,archive_version=492);evidence=[]
    method=CPartObject.deserialize_from
    with compatibility(evidence):
        objects=[reader.read_object() for _ in range(3)]
    assert CPartObject.deserialize_from is method
    assert reader.at_eof() and len(reader.load_array)==5
    assert evidence[0]['condition_bytes']==5
    assert len(objects[1]._raw_nested_cobjects)==0
    writer=CArchiveWriter(archive_version=492)
    for obj in objects:writer.write_object(obj)
    assert writer.to_bytes()==original


def test_trigger_unsupported_version_does_not_scan_past_failure():
    reader=CArchiveReader(b'\x70'+struct.pack('<H',3)+b'opaque',archive_version=492)
    with compatibility(),pytest.raises(ValueError,match='version'):
        CPartObject().deserialize_from(reader)


@pytest.mark.parametrize('appearance,tail', [
    ('000f000e000182000e000100','140000000001'),
    ('050200090000730009000100','100000000001'),
])
def test_wtk74_ends_before_following_native_object(appearance,tail):
    from emtp_toolkit.objects import CDrawObject
    prefix=CArchiveWriter(archive_version=492)
    prefix.write_u8(74);prefix.write_u16(1);prefix.write_u16(6)
    prefix.write_u16(4);prefix.write_u16(0);prefix.write_std_wstring('')
    prefix.write_u8(0);WtkPlcAddress().write_to(prefix)
    prefix.write_u8(4);prefix.write_std_wstring('');prefix.write_u16(1)
    prefix.write_std_wstring('');prefix.write_u32(0)
    prefix.write_bytes(b'\0'*(8+155));prefix.write_bytes(bytes.fromhex(appearance))
    prefix.write_std_wstring('Arial');prefix.write_bytes(bytes.fromhex(tail))
    obj=CPartObject();obj._raw_payload=prefix.to_bytes()
    writer=CArchiveWriter(archive_version=492);writer.write_object(obj)
    boundary=writer.pos
    writer.write_object(CPartObject.make_text('Peer',(0,0,100,30)))
    reader=CArchiveReader(writer.to_bytes(),archive_version=492)
    with compatibility():
        first=reader.read_object();assert reader.pos==boundary
        second=reader.read_object();assert reader.at_eof()
    rebuilt=CArchiveWriter(archive_version=492)
    rebuilt.write_object(first);rebuilt.write_object(second)
    assert rebuilt.to_bytes()==writer.to_bytes()


@pytest.mark.parametrize('columns,items', [(4,2),(14,12)])
def test_wtk85_counted_boundary_preserves_next_object(columns,items):
    p=CArchiveWriter(archive_version=492)
    p.write_u8(85);p.write_u16(4);p.write_u16(6)
    p.write_u16(4);p.write_u16(0);p.write_std_wstring('')
    p.write_u8(0);WtkPlcAddress().write_to(p)
    p.write_u8(4);p.write_std_wstring('');p.write_u16(1)
    p.write_std_wstring('');p.write_u32(0)
    p.write_bytes(b'\0'*(8+155+40))
    p.write_u32(columns);p.write_bytes(b'\x01\x00'*columns)
    p.write_u32(items);p.write_bytes(b'\x01\x00'*items+b'\0'*4)
    obj=CPartObject();obj._raw_payload=p.to_bytes()
    w=CArchiveWriter(archive_version=492);w.write_object(obj);boundary=w.pos
    w.write_object(CPartObject.make_text('Next',(0,0,100,30)))
    r=CArchiveReader(w.to_bytes(),archive_version=492);evidence=[]
    with compatibility(evidence):
        first=r.read_object();assert r.pos==boundary
        second=r.read_object();assert r.at_eof()
    assert evidence[0]['columns']==columns and evidence[0]['items']==items
    rebuilt=CArchiveWriter(archive_version=492)
    rebuilt.write_object(first);rebuilt.write_object(second)
    assert rebuilt.to_bytes()==w.to_bytes()


def test_wtk85_unknown_version_fails_without_fallback():
    r=CArchiveReader(b'\x55'+struct.pack('<HH',5,6)+b'opaque',archive_version=492)
    with compatibility(),pytest.raises(ValueError,match='version'):
        CPartObject().deserialize_from(r)

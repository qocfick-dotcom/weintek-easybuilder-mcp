from dataclasses import replace
import pytest
pytest.importorskip('emtp_toolkit')
from emtp_toolkit.carchive import CArchiveReader,CArchiveWriter
from superebpro.s7_symbols import read_tree,write_tree

def frame():
    w=CArchiveWriter(archive_version=492)
    def node(name,depth,children):
        for s in (name,'','PLC' if depth==0 else '',name):w.write_cstring(s)
        w.write_u8(1 if children else 0);w.write_u16(depth+1);w.write_u32(depth+2)
        w.write_cstring('comment');w.write_cstring('DB1')
        w.write_bytes(bytes(range(17)));w.write_u16(111)
        w.write_cstring('DBnBit');w.write_cstring('100000')
        w.write_bytes(bytes(range(21)));w.write_cstring('UDT_Test');w.write_bytes(b'abcd')
        w.write_u32(children)
    node('Project',0,1);node('Value',1,0)
    return w.to_bytes()

def test_bounded_tree_roundtrip():
    raw=frame();r=CArchiveReader(raw+b'following-section',archive_version=492);t=read_tree(r)
    assert r.pos==len(raw) and t.node_count==2 and t.max_depth==1 and t.root_name=='Project'
    w=CArchiveWriter(archive_version=492);write_tree(w,t);assert w.to_bytes()==raw

def test_modified_symbol_blob_rejected():
    t=read_tree(CArchiveReader(frame(),archive_version=492));edited=replace(t,raw=t.raw[:-1]+b'\x01')
    with pytest.raises(ValueError,match='modified'):write_tree(CArchiveWriter(archive_version=492),edited)

def test_unqualified_or_truncated_tree_rejected():
    with pytest.raises(ValueError,match='492'):read_tree(CArchiveReader(frame(),archive_version=433))
    with pytest.raises(Exception):read_tree(CArchiveReader(frame()[:-7],archive_version=492))

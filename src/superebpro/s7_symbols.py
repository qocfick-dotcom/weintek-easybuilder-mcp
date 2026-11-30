"""Read bounded S7 symbolic trees while preserving their native bytes.

Qualified against both DemoProject 492-archive projects. Node framing and child
counts are decoded; several vendor fields remain opaque and are not editable.
This is not an S7 symbolic address editor or a compiled-project decompiler.
"""
from dataclasses import dataclass
import hashlib

@dataclass(frozen=True)
class SymbolTree:
    raw: bytes
    node_count: int
    root_name: str
    max_depth: int
    sha256: str

def read_tree(ar):
    if ar.archive_version!=492:raise ValueError('S7 symbolic profile requires archive version 492')
    start=ar.pos;count=0;maxdepth=0;root_name=''
    def node(depth):
        nonlocal count,maxdepth,root_name
        if depth>64 or count>=100000:raise ValueError('S7 symbolic tree bounds exceeded')
        count+=1;maxdepth=max(maxdepth,depth)
        # Preserve CString encoding verbatim: Chinese symbols in the sampled
        # files use UTF-8 carried in narrow CString bytes.
        strings=[ar.read_cstring() for _ in range(4)]
        if not strings[0] or any(len(s)>65535 for s in strings):raise ValueError('Invalid S7 symbol name/path')
        if depth==0:root_name=strings[0]
        kind=ar.read_u8();level=ar.read_u16();ident=ar.read_u32()
        if kind not in (0,1) or level!=depth+1:raise ValueError('Unqualified S7 node flags/depth')
        for _ in range(2):ar.read_cstring()  # comment, DB name
        ar.read_bytes(17)
        ar.read_u16()  # register code
        for _ in range(2):ar.read_cstring()  # register name, address
        ar.read_bytes(21)
        ar.read_cstring()  # user-defined type name
        ar.read_bytes(4)
        children=ar.read_u32()
        if children>100000-count:raise ValueError('S7 symbolic child count exceeds limit')
        for _ in range(children):node(depth+1)
    node(0)
    raw=bytes(ar._buf[start:ar.pos])
    return SymbolTree(raw,count,root_name,maxdepth,hashlib.sha256(raw).hexdigest())

def write_tree(aw,tree):
    if aw.archive_version!=492 or not isinstance(tree,SymbolTree):raise ValueError('Qualified S7 tree required')
    if hashlib.sha256(tree.raw).hexdigest()!=tree.sha256:raise ValueError('S7 symbolic payload modified')
    # Reparse the frame before copying; no synthesized fields or discarded nodes.
    from emtp_toolkit.carchive import CArchiveReader
    check=CArchiveReader(tree.raw,archive_version=492);again=read_tree(check)
    if check.pos!=len(tree.raw) or again!=tree:raise ValueError('S7 symbolic tree evidence mismatch')
    aw.write_bytes(tree.raw)

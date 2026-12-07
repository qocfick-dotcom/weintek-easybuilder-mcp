"""Scoped, evidence-based additions to the optional emtp-toolkit parser.

The trigger-condition (type 112) envelope ends at its counted condition block.
The following window belongs to the project, not to the object. Never use a
byte scan to guess an object end or absorb subsequent windows or objects.
"""
from contextlib import contextmanager
import importlib.metadata
from types import MethodType


@contextmanager
def compatibility(records=None):
    """Process-local patch; use only inside isolated workers, never concurrently."""
    if importlib.metadata.version('emtp-toolkit') != '1.0.0':
        raise RuntimeError('Parser compatibility requires emtp-toolkit 1.0.0')
    from emtp_toolkit.objects import CPartObject
    from emtp_toolkit.carchive import CArchiveError
    from emtp_toolkit.subsystems import CPortObject, CDataBlock, CDataLog, read_coblist, write_coblist
    from .s7_symbols import read_tree, write_tree
    from .datalog_compat import make_reader
    original = CPartObject.deserialize_from
    original_port_read = CPortObject.deserialize_from
    original_port_write = CPortObject.serialize_to
    original_datalog_read = CDataLog.deserialize_from
    evidence = records if records is not None else []

    def deserialize(obj, ar):
        from .alarm_profile import try_read
        if try_read(obj,ar):return
        body = ar.pos
        if ar.remaining and ar._buf[body] == 85:
            return read_wtk85(obj, ar)
        if ar.remaining and ar._buf[body] == 74:
            return read_wtk74(obj,ar)
        if ar.remaining < 1 or ar._buf[body] != 112:
            return original(obj, ar)
        if ar.archive_version != 492:
            raise CArchiveError('Trigger-condition compatibility requires archive 492')
        obj.part_type = ar.read_u8()
        version = ar.read_u16()
        if version != 2:
            raise CArchiveError('Unsupported trigger-condition envelope version')
        obj._read_eb_mini_header(ar)
        size = ar.read_u32()
        if size > ar.remaining:
            raise CArchiveError('Truncated trigger-condition counted block')
        ar.read_bytes(size)  # Preserve condition data verbatim, without claiming semantics.
        obj._raw_payload = bytes(ar._buf[body:ar.pos])
        obj._raw_nested_cobjects = []
        evidence.append(dict(kind='trigger_condition_v2_counted_block', body_offset=body,
            end_offset=ar.pos, condition_bytes=size, opaque_condition_preserved=True))

    def read_wtk85(obj, ar):
        # Official 284 native capture proves the table envelope boundaries:
        # counted u16 columns and items, then a four-byte trailer. Preserve
        # all opaque appearance/action bytes. Never scan for the next object.
        body = ar.pos
        if ar.archive_version != 492:
            raise ValueError('WTK85 requires archive 492')
        obj.part_type = ar.read_u8()
        if (ar.read_u16(), ar.read_u16()) != (4, 6):
            raise ValueError('Unsupported WTK85 version profile')
        obj._read_eb_mini_header(ar)
        ar.read_bytes(8 + 155 + 40)
        columns = ar.read_u32()
        if not 1 <= columns <= 256:
            raise ValueError('Unsupported WTK85 column profile')
        ar.read_bytes(columns * 2)
        count = ar.read_u32()
        if count > 4096 or count * 2 + 4 > ar.remaining:
            raise ValueError('Invalid WTK85 counted tail')
        ar.read_bytes(count * 2 + 4)
        obj._raw_payload = bytes(ar._buf[body:ar.pos])
        obj._raw_nested_cobjects = []
        evidence.append(dict(kind='wtk85_v4_counted_columns',body_offset=body,
            end_offset=ar.pos,columns=columns,items=count,opaque_fields_preserved=True))

    def read_wtk74(obj,ar):
        # A deliberately narrow profile: the official 421 sample contains
        # a bounded appearance record followed by eight separate rectangle objects.
        # Unknown variants fail instead of guessing their trailing boundary.
        body=ar.pos
        if ar.archive_version!=492:raise CArchiveError('WTK74 requires archive 492')
        obj.part_type=ar.read_u8()
        if (ar.read_u16(),ar.read_u16())!=(1,6):raise CArchiveError('Unknown WTK74 version profile')
        obj._read_eb_mini_header(ar)
        ar.read_bytes(8+155)
        appearance=ar.read_bytes(12)
        profiles={bytes.fromhex('000f000e000182000e000100'):bytes.fromhex('140000000001'),
                  bytes.fromhex('050200090000730009000100'):bytes.fromhex('100000000001')}
        if appearance not in profiles:
            raise CArchiveError('Unknown WTK74 appearance profile')
        name=ar.read_std_wstring()
        if len(name)>256 or ar.read_bytes(6)!=profiles[appearance]:
            raise CArchiveError('Unknown WTK74 font profile')
        obj._raw_payload=bytes(ar._buf[body:ar.pos]);obj._raw_nested_cobjects=[]
        evidence.append(dict(kind='wtk74_sampled_v1',body_offset=body,end_offset=ar.pos,
            opaque_appearance_preserved=True))

    def guarded_deserialize(obj,ar):
        tag=ar._buf[ar.pos] if ar.remaining else None
        try:return deserialize(obj,ar)
        except CArchiveError as exc:
            if tag in (74,85,112):
                # The upstream layer reader catches CArchiveError and tries
                # a heuristic fallback. Qualified-profile failures must not
                # be swallowed by that fallback.
                raise ValueError('Unsupported qualified object: '+str(exc)) from exc
            raise
    CPartObject.deserialize_from = guarded_deserialize
    def read_port(obj, ar):
        try:
            return original_port_read(obj, ar)
        except CArchiveError as exc:
            expected=f'Unsupported non-empty S7 symbolic blob in CPortObject driver={obj.driver_id}'
            if str(exc)!=expected or ar.archive_version!=492 or obj.driver_id not in (477,523):
                raise
            start=ar.pos
            obj._compat_s7_tree=read_tree(ar)
            evidence.append(dict(kind='s7_symbol_tree',body_offset=start,end_offset=ar.pos,
                nodes=obj._compat_s7_tree.node_count,bytes=len(obj._compat_s7_tree.raw),
                sha256=obj._compat_s7_tree.sha256,opaque_fields_preserved=True))
            blocks=read_coblist(ar)
            if any(not isinstance(x,CDataBlock) for x in blocks):
                raise CArchiveError('Unexpected S7 port data block class')
            obj.data_blocks=blocks
            # The returned document remains safely serializable after the
            # parser context restores global methods.
            obj.serialize_to=MethodType(write_port,obj)

    def write_port(obj, ar):
        tree=getattr(obj,'_compat_s7_tree',None)
        if tree is None:return original_port_write(obj, ar)
        if ar.archive_version!=492 or obj.driver_id not in (477,523) or obj.s7_symbolic_flag!=1:
            raise CArchiveError('S7 symbolic compatibility profile changed')
        blocks=obj.data_blocks
        try:
            # Use the original writer and shared class map for the supported
            # prefix. Its empty data-block count is the two-byte tail after
            # the symbolic-present flag; insert the tree at that exact point.
            obj.data_blocks=[]
            original_port_write(obj,ar)
        finally:obj.data_blocks=blocks
        if bytes(ar._buf[-3:])!=b'\x01\x00\x00':
            raise CArchiveError('Unexpected S7 port serializer tail')
        del ar._buf[-2:]
        write_tree(ar,tree)
        write_coblist(ar,blocks)

    CPortObject.deserialize_from=read_port
    CDataLog.deserialize_from=make_reader(original_datalog_read,CDataLog.serialize_to,evidence)
    try:
        yield evidence
    finally:
        CPartObject.deserialize_from = original
        CPortObject.deserialize_from=original_port_read
        CDataLog.deserialize_from=original_datalog_read


def load(path):
    """Load with known repairs. Unknown subsystems still fail explicitly."""
    from emtp_toolkit import EmtpDocument
    with compatibility():
        return EmtpDocument.load(path)


def diagnose(path):
    """Report repaired structure and the next blocking parser error; never save."""
    from emtp_toolkit import EmtpDocument
    from emtp_toolkit.crypto import unpack_emtp
    records = []
    report = dict(path=str(path), fixes=records, full_parser_supported=False,
                  full_rewrite_allowed=False)
    try:
        with compatibility(records):
            doc = EmtpDocument.load(path)
            original, _ = unpack_emtp(path)
            serialized, _ = unpack_emtp(doc.save())
        report.update(full_parser_supported=True, windows=len(doc.windows),
                      window_index_titles={str(i):w.title for i,w in doc.windows.items()},
                      plaintext_roundtrip_exact=original == serialized)
    except Exception as exc:
        report['error'] = str(exc)
        trace = exc.__traceback__
        while trace:
            values = trace.tb_frame.f_locals
            if trace.tb_frame.f_code.co_name == 'from_archive_stream':
                doc = values.get('doc')
                if doc is not None:
                    report['windows_read_before_failure'] = len(doc.windows)
                    report['objects_read_before_failure'] = sum(len(w.all_objects) for w in doc.windows.values())
            trace = trace.tb_next
    return report

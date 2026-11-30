"""Qualified CDataLog v2 extension emitted by EBPro 6.10.02.284s.

Only the observed single-channel extension is accepted. Its vendor fields are
preserved verbatim; other extensions must be calibrated before editing.
"""
from types import MethodType
HEADER=bytes.fromhex('010000000100040000000000000000')

class ReaderProxy:
    def __init__(self,ar,obj):self._ar=ar;self._obj=obj;self.extension=None;self.count_calls=0
    def __getattr__(self,key):return getattr(self._ar,key)
    def read_count(self):
        self.count_calls+=1
        if self.count_calls!=1:raise ValueError('Unexpected CDataLog nested count')
        if self._obj.chan_ver==2:
            if self.archive_version!=492 or self._obj.chan_flags!=32:raise ValueError('Unqualified CDataLog v2 flags/version')
            raw=self._ar.read_bytes(len(HEADER))
            if raw!=HEADER:raise ValueError('Unqualified CDataLog v2 extension')
            self.extension=raw
        elif self._obj.chan_ver!=1:raise ValueError('Unqualified CDataLog channel version')
        n=self._ar.read_count()
        if self.extension and n!=1:raise ValueError('CDataLog v2 profile requires one channel')
        return n

class WriterProxy:
    def __init__(self,aw,obj):self._aw=aw;self._obj=obj;self.count_calls=0
    def __getattr__(self,key):return getattr(self._aw,key)
    def write_count(self,n):
        self.count_calls+=1
        if self.count_calls!=1:raise ValueError('Unexpected CDataLog nested count')
        raw=getattr(self._obj,'_compat_v2_extension',None)
        if raw is not None:
            if self.archive_version!=492 or self._obj.chan_ver!=2 or self._obj.chan_flags!=32 or raw!=HEADER or n!=1:
                raise ValueError('CDataLog v2 profile changed')
            self._aw.write_bytes(raw)
        elif self._obj.chan_ver!=1:raise ValueError('Missing CDataLog v2 evidence')
        return self._aw.write_count(n)

def make_reader(original_read,original_write,evidence):
    def write(obj,aw):
        proxy=WriterProxy(aw,obj);original_write(obj,proxy)
        if proxy.count_calls!=1:raise ValueError('CDataLog channel serializer changed')
    def read(obj,ar):
        start=ar.pos;proxy=ReaderProxy(ar,obj);original_read(obj,proxy)
        if proxy.count_calls!=1:raise ValueError('CDataLog channel parser changed')
        if proxy.extension is not None:
            obj._compat_v2_extension=proxy.extension
            obj.serialize_to=MethodType(write,obj)
            evidence.append(dict(kind='datalog_v2_single_channel',start=start,end=ar.pos,description=obj.description,extension=proxy.extension.hex(),opaque_extension_preserved=True))
    return read

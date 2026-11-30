import pytest
pytest.importorskip('emtp_toolkit')
from emtp_toolkit.objects import CPartObject
from emtp_toolkit.carchive import CArchiveReader,CArchiveWriter
from superebpro import alarm_profile
from superebpro.parser_compat import compatibility

def test_official_alarm_sample_body_is_lossless():
    raw,meta=alarm_profile.sample();r=CArchiveReader(raw,archive_version=492);r.is_cmt_model=True
    o=CPartObject();assert alarm_profile.try_read(o,r) and r.pos==len(raw)
    w=CArchiveWriter(archive_version=492);w.is_cmt_model=True;o.serialize_to(w)
    assert w.to_bytes()==raw and o.base.rect==(83,182,1003,412)
    assert meta['bytes']==1199 and meta['prefix_bytes']==716
    assert o.base.state_labels[6].charset_aux==50 and raw[1033]==50

def test_alarm_rect_color_sequence_and_cobject_readback():
    obj=alarm_profile.make((40,110,980,420),bg_color='#123456',text_color='#234567')
    obj.base.seq_index=4
    w=CArchiveWriter(archive_version=492);w.is_cmt_model=True;w.write_object(obj)
    r=CArchiveReader(w.to_bytes(),archive_version=492);r.is_cmt_model=True
    with compatibility():parsed=r.read_object()
    assert parsed.base.rect==(40,110,980,420) and parsed.base.seq_index==4
    assert parsed.base.state_colors[0][0]==0x563412
    assert parsed.base.state_labels[0].text_color==0x674523
    # Official blank state-label anchors retain their relative offset; actual
    # table layout comes from the captured column configuration and base rect.
    assert (parsed.base.state_labels[0].label_x,parsed.base.state_labels[0].label_y)==(40,110)
    assert parsed.base.state_labels[6].charset_aux==50
    w2=CArchiveWriter(archive_version=492);w2.is_cmt_model=True;w2.write_object(parsed)
    assert w2.to_bytes()==w.to_bytes()

def test_unknown_alarm_prefix_is_not_guessed():
    raw,_=alarm_profile.sample();wrong=bytearray(raw);wrong[300]^=1
    with pytest.raises(ValueError,match='Unqualified'):alarm_profile.try_read(CPartObject(),CArchiveReader(wrong,archive_version=492))
    with pytest.raises(ValueError,match='Unqualified'):alarm_profile.try_read(CPartObject(),CArchiveReader(raw,archive_version=433))

def test_zero_message_character_count_rejected():
    with pytest.raises(ValueError,match='message_chars'):alarm_profile.make((40,110,980,420),message_chars=0)

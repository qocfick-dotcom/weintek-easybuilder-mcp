import pytest
from superebpro.ui import _js_picker_index


def test_address_column_is_not_part_of_custom_object_name():
    assert _js_picker_index(['GP_0', 'CO_0\t:\tLW-8200']) == 1
    with pytest.raises(RuntimeError):
        _js_picker_index(['CO_0\t:\tLW-8200', 'CO_1'])


def test_only_custom_object_selected():
    assert _js_picker_index(['GP_0', 'FK_0', 'TX_0', 'CO_0']) == 3


@pytest.mark.parametrize('items', [[], ['GP_0'], ['CO_0', 'CO_1'], ['CO_x'], ['CO_0 extra']])
def test_ambiguous_or_non_custom_selection_rejected(items):
    with pytest.raises(RuntimeError):
        _js_picker_index(items)

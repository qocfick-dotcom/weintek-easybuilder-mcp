import pytest
from superebpro import ui


def test_close_refuses_before_touching_editor(monkeypatch):
    def unexpected(*args):
        pytest.fail('Must not inspect or terminate an editor without explicit opt-in')
    monkeypatch.setattr(ui, '_owner', unexpected)
    with pytest.raises(ValueError, match='discard_unsaved'):
        ui.close_project('unused.cmtp')


@pytest.mark.parametrize('at,rect', [([1], None), ([-1, 0], None), ([0, 0], [0, 0, 5]),
                                    ([0, 0], [0, 0, 0, 10]), ([True, 0], None)])
def test_invalid_js_geometry_refused_before_file_or_ui_access(at, rect):
    with pytest.raises(ValueError):
        ui.js_object_set('unused.cmtp', 10, at, 'missing.js', rect=rect)

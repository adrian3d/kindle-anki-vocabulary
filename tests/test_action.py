import importlib
import sys
from types import SimpleNamespace

import pytest

pytest.importorskip('PyQt6.QtWidgets')

from qt.core import QWidget

from calibre_plugins.kindle_vocab_anki import action, kindle
from test_clippings import SAMPLE

PLUGIN = sys.modules['calibre_plugins.kindle_vocab_anki']


def make_action(bench, device=None):
    gui = bench.keep(QWidget())
    gui.device_manager = SimpleNamespace(connected_device=device)
    button = action.KindleVocabAction(gui)
    button.interface_action_base_plugin = PLUGIN.KindleVocabAnkiPlugin()
    return button


@pytest.fixture
def no_volume(monkeypatch):
    monkeypatch.setattr(kindle.glob, 'glob', lambda pattern: [])


def test_the_button_opens_the_window_on_the_files_of_the_kindle(bench, tmp_path, no_volume, vocab_db, desk):
    (tmp_path / 'Kindle' / 'documents').mkdir(parents=True)
    (tmp_path / 'Kindle' / 'documents' / 'My Clippings.txt').write_text(SAMPLE, encoding='utf-8')
    bench.settings['vocab_db'] = str(vocab_db)
    bench.settings['clippings'] = str(tmp_path / 'ancien' / 'My Clippings.txt')
    button = make_action(bench, SimpleNamespace(_main_prefix=str(tmp_path / 'Kindle')))
    button.genesis()

    button.qaction.trigger()

    window = desk.opened[0]
    assert window.vocab_tab.source.path.text() == str(vocab_db)
    assert window.highlights_tab.source.path.text() == str(tmp_path / 'Kindle' / 'documents' / 'My Clippings.txt')
    assert window.vocab_tab.table.rowCount() == window.highlights_tab.table.rowCount() == 3
    assert window.plugin is button.interface_action_base_plugin
    assert desk.errors == []


def test_without_a_kindle_the_button_opens_the_files_used_last_time(bench, no_volume, vocab_db, desk):
    bench.settings['vocab_db'] = str(vocab_db)
    button = make_action(bench)

    button.show_dialog()

    assert desk.opened[0].vocab_tab.table.rowCount() == 3
    assert desk.opened[0].highlights_tab.source.path.text() == ''
    assert (bench.cache.path, desk.errors) == (desk.opened[0].vocab_tab.services.cache.path, [])


def test_the_plugin_declares_its_action_and_its_preferences_to_calibre(bench):
    plugin = PLUGIN.KindleVocabAnkiPlugin()
    module, name = plugin.actual_plugin.split(':')
    widget = bench.keep(plugin.config_widget())

    widget.deepl_api_key.setText('key:fx')
    plugin.save_settings(widget)

    assert getattr(importlib.import_module(module), name) is action.KindleVocabAction
    assert plugin.is_customizable()
    assert bench.settings['deepl_api_key'] == 'key:fx'
    assert plugin.name == action.KindleVocabAction.name == 'Kindle Vocab to Anki'
    assert all(isinstance(part, int) for part in plugin.version) and len(plugin.version) == 3
    assert plugin.description.startswith('Vocabulaire et surlignages de la Kindle')

import importlib
import sys
from types import SimpleNamespace

import pytest

pytest.importorskip('PyQt6.QtWidgets')

from qt.core import QWidget

from calibre_plugins.kindle_vocab_anki import action
from test_clippings import SAMPLE

PLUGIN = sys.modules['calibre_plugins.kindle_vocab_anki']


def make_kindle(root):
    (root / 'system' / 'vocabulary').mkdir(parents=True)
    (root / 'documents').mkdir()
    (root / 'documents' / 'My Clippings.txt').write_text(SAMPLE, encoding='utf-8')
    return root


def make_action(bench, device=None):
    gui = bench.keep(QWidget())
    gui.device_manager = SimpleNamespace(connected_device=device)
    button = action.KindleVocabAction(gui)
    button.interface_action_base_plugin = PLUGIN.KindleVocabAnkiPlugin()
    return button


@pytest.fixture
def volumes(monkeypatch):
    mounted = {}
    monkeypatch.setattr(action.getpass, 'getuser', lambda: 'lectrice')
    monkeypatch.setattr(action.glob, 'glob', lambda pattern: mounted.get(pattern, []))
    return mounted


def test_it_finds_the_files_on_the_connected_kindle_first(bench, tmp_path, volumes):
    connected, mounted = make_kindle(tmp_path / 'connected'), make_kindle(tmp_path / 'mounted')
    volumes['/run/media/lectrice/*'] = [str(mounted)]
    button = make_action(bench, SimpleNamespace(_main_prefix=str(connected)))

    assert button._find(action.CLIPPINGS) == str(connected / 'documents' / 'My Clippings.txt')
    assert button._find(action.VOCAB_DB) == ''


def test_it_looks_at_the_mounted_volumes_of_each_system(bench, tmp_path, volumes):
    kindle = make_kindle(tmp_path / 'Kindle')
    button = make_action(bench)

    assert button._find(action.CLIPPINGS) == ''

    for pattern in ('/run/media/lectrice/*', '/media/lectrice/*', '/Volumes/*'):
        volumes.clear()
        volumes[pattern] = [str(tmp_path / 'Autre'), str(kindle)]
        assert button._find(action.CLIPPINGS) == str(kindle / 'documents' / 'My Clippings.txt')


def test_the_button_opens_the_window_on_the_files_of_the_kindle(bench, tmp_path, volumes, vocab_db, desk):
    kindle = make_kindle(tmp_path / 'Kindle')
    bench.settings['vocab_db'] = str(vocab_db)
    bench.settings['clippings'] = str(tmp_path / 'ancien' / 'My Clippings.txt')
    button = make_action(bench, SimpleNamespace(_main_prefix=str(kindle)))
    button.genesis()

    button.qaction.trigger()

    window = desk.opened[0]
    assert window.vocab_tab.source.path.text() == str(vocab_db)
    assert window.highlights_tab.source.path.text() == str(kindle / 'documents' / 'My Clippings.txt')
    assert window.vocab_tab.table.rowCount() == window.highlights_tab.table.rowCount() == 3
    assert window.plugin is button.interface_action_base_plugin
    assert desk.errors == []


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

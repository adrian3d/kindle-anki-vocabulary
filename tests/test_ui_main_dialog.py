import pytest

pytest.importorskip('PyQt6.QtWidgets')

from qt.core import QPushButton, QTabWidget

from test_clippings import SAMPLE
from workbench import choose, click, rows


@pytest.fixture
def clippings_file(tmp_path):
    path = tmp_path / 'My Clippings.txt'
    path.write_text(SAMPLE, encoding='utf-8')
    return path


def buttons(window):
    return [button.text() for button in window.findChildren(QPushButton)]


def test_it_opens_both_sources_in_their_own_tab(bench, vocab_db, clippings_file):
    window = bench.main_dialog(vocab_db, clippings_file)
    tabs = window.findChild(QTabWidget)

    assert window.windowTitle() == 'Vocabulaire et surlignages Kindle'
    assert [tabs.tabText(index) for index in range(tabs.count())] == ['Vocabulaire', 'Surlignages']
    assert window.vocab_tab.table.rowCount() == 3
    assert window.highlights_tab.table.rowCount() == 3
    assert 'Fermer' in buttons(window) and 'Préférences…' not in buttons(window)


def test_it_closes_with_its_button(bench):
    window, closed = bench.main_dialog(), []
    window.rejected.connect(lambda: closed.append(True))

    click(window, 'Fermer')

    assert closed == [True]


def test_the_preferences_apply_to_the_translations_shown(bench, vocab_db):
    bench.cache.put('claude:claude-haiku-5-5', 'en', 'fr', 'stench', 'A stench rose from the cave.', 'puanteur')
    plugin = bench.plugin()
    plugin.edit_config = lambda widget: widget.claude_model.setText('claude-haiku-5-5')
    window = bench.main_dialog(vocab_db, plugin=plugin)
    choose(window.vocab_tab.provider, 'claude')

    click(window, 'Préférences…')

    assert plugin.configured_from == [window]
    assert bench.settings['claude_model'] == 'claude-haiku-5-5'
    assert dict(rows(window.vocab_tab.table, 'Mot', 'Traduction'))['stench'] == 'puanteur'

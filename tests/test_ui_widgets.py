from datetime import date, timedelta

import pytest

pytest.importorskip('PyQt6.QtWidgets')

from qt.core import QApplication, QComboBox, QDate, QEvent, QKeyEvent, QMenu, QShowEvent, Qt, QTableWidgetItem, QToolButton

from calibre_plugins.kindle_vocab_anki.ui import widgets
from workbench import checks, choices, set_checked


def make_range(bench):
    dates, changes = bench.keep(widgets.DateRange()), []
    dates.changed.connect(lambda: changes.append(dates.bounds()))
    return dates, changes


def test_a_date_range_has_no_bound_until_one_is_set(bench):
    dates, changes = make_range(bench)

    assert dates.bounds() == (None, None)

    dates.set_bounds(date(2026, 1, 1), None)

    assert dates.bounds() == (date(2026, 1, 1), None)
    assert changes == [(date(2026, 1, 1), None)]


def test_editing_a_date_turns_its_bound_on(bench):
    dates, changes = make_range(bench)

    dates.end.setDate(QDate(2026, 11, 15))
    dates.end.setDate(QDate(2026, 11, 16))

    assert changes == [(None, date(2026, 11, 15)), (None, date(2026, 11, 16))]


def test_the_period_menu_sets_recent_bounds(bench):
    dates, changes = make_range(bench)
    periods = {action.text(): action for action in dates.findChild(QToolButton).menu().actions()}
    today = date.today()

    for label in ('7 derniers jours', '30 derniers jours', 'Cette année', "Aujourd'hui", 'Toutes les dates'):
        periods[label].trigger()

    assert changes == [
        (today - timedelta(days=6), None),
        (today - timedelta(days=29), None),
        (today.replace(month=1, day=1), None),
        (today, None),
        (None, None),
    ]


def test_the_span_of_the_rows_moves_the_unset_bounds_and_their_calendar(bench):
    dates, changes = make_range(bench)
    dates.set_bounds(None, date(2026, 6, 30))
    set_calendar = dates.end.calendarWidget()
    before = (set_calendar.yearShown(), set_calendar.monthShown())

    dates.set_span(date(2025, 12, 31), date(2026, 11, 18))
    for calendar in (dates.start.calendarWidget(), set_calendar):
        QApplication.sendEvent(calendar, QShowEvent())

    assert dates.start.date().toPyDate() == date(2025, 12, 31)
    assert dates.bounds() == (None, date(2026, 6, 30))
    assert len(changes) == 1
    assert (dates.start.calendarWidget().yearShown(), dates.start.calendarWidget().monthShown()) == (2026, 11)
    assert (set_calendar.yearShown(), set_calendar.monthShown()) == before


def make_checklist(bench, count=4, is_filling=lambda: False):
    table = bench.keep(widgets.make_table(('', 'Mot'), 1))
    table.setRowCount(count)
    for row in range(count):
        check = QTableWidgetItem()
        check.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
        check.setCheckState(Qt.CheckState.Checked)
        table.setItem(row, 0, check)
        table.setItem(row, 1, widgets.make_cell(f'mot {row}'))
    changes = []
    checker = widgets.RowChecker(table, 0, is_filling, lambda: changes.append(checks(table)))
    return table, checker, changes


def select_rows(table, *selected):
    table.clearSelection()
    table.setSelectionMode(table.SelectionMode.MultiSelection)
    for row in selected:
        table.selectRow(row)


def test_checking_rows_reports_a_single_change(bench):
    table, checker, changes = make_checklist(bench)

    checker.set_rows([0, 2], False)

    assert changes == [[False, True, False, True]]
    assert checker.is_checked(1) and not checker.is_checked(2)


def test_toggling_the_selection_unchecks_it_only_when_it_is_all_checked(bench):
    table, checker, changes = make_checklist(bench)
    select_rows(table, 1, 2)

    checker.toggle_selection()
    set_checked(table, 1, True)
    checker.toggle_selection()

    assert changes == [[True, False, False, True], [True, True, True, True]]
    assert checker.selected_rows() == [1, 2]


def test_toggling_without_a_selection_changes_nothing(bench):
    table, checker, changes = make_checklist(bench)

    checker.toggle_selection()

    assert changes == []
    assert checks(table) == [True] * 4


def test_the_space_key_toggles_the_selected_rows(bench):
    table, checker, changes = make_checklist(bench)
    select_rows(table, 0, 3)
    space = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier)
    other = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_A, Qt.KeyboardModifier.NoModifier)

    assert checker.eventFilter(table, space) is True
    assert checker.eventFilter(table, other) is False
    assert checks(table) == [False, True, True, False]


def test_a_shift_click_checks_the_whole_range_since_the_last_click(bench, monkeypatch):
    table, checker, changes = make_checklist(bench, count=5)

    set_checked(table, 1, False)
    monkeypatch.setattr(QApplication, 'keyboardModifiers', staticmethod(lambda: Qt.KeyboardModifier.ShiftModifier))
    set_checked(table, 3, False)

    assert checks(table) == [True, False, False, False, True]

    monkeypatch.setattr(QApplication, 'keyboardModifiers', staticmethod(lambda: Qt.KeyboardModifier.NoModifier))
    set_checked(table, 0, False)

    assert checks(table) == [False, False, False, False, True]


def test_a_shift_click_is_ignored_while_the_table_is_being_filled(bench, monkeypatch):
    table, checker, changes = make_checklist(bench, is_filling=lambda: True)
    monkeypatch.setattr(QApplication, 'keyboardModifiers', staticmethod(lambda: Qt.KeyboardModifier.ShiftModifier))

    set_checked(table, 0, False)
    set_checked(table, 3, False)

    assert checks(table) == [False, True, True, False]


def test_the_context_menu_checks_or_unchecks_the_selected_rows(bench, monkeypatch):
    table, checker, changes = make_checklist(bench)
    menus = []

    def choose_uncheck(menu, *args):
        menus.append([(action.text(), action.isEnabled()) for action in menu.actions()])
        menu.actions()[1].trigger()

    monkeypatch.setattr(QMenu, 'exec', choose_uncheck)

    checker.show_menu(table.viewport().rect().center())
    select_rows(table, 1, 2)
    checker.show_menu(table.viewport().rect().center())

    assert menus == [
        [('Cocher les lignes sélectionnées', False), ('Décocher les lignes sélectionnées', False)],
        [('Cocher les lignes sélectionnées', True), ('Décocher les lignes sélectionnées', True)],
    ]
    assert checks(table) == [True, False, False, True]


def test_the_deck_chooser_proposes_a_new_deck_until_the_destination_lists_its_own(bench):
    chooser, changes = bench.deck_chooser('Ajouter à un deck existant :'), []
    chooser.changed.connect(lambda: changes.append(chooser.deck_name()))

    assert chooser.deck_name() == 'Kindle vocabulary'
    assert chooser.new_choice.isChecked() and not chooser.existing_choice.isEnabled()

    chooser.set_decks(['Anglais', 'Default'])

    assert chooser.existing_choice.isEnabled() and not chooser.existing_deck.isEnabled()
    assert chooser.deck_name() == 'Kindle vocabulary'

    chooser.existing_choice.setChecked(True)

    assert chooser.existing_deck.isEnabled()
    assert chooser.deck_name() == 'Anglais'
    assert changes[-1] == 'Anglais'


def test_the_deck_chooser_selects_the_deck_used_last_time(bench):
    bench.settings['deck_name'] = 'Anglais::Dune'
    chooser = bench.deck_chooser('Ajouter à un deck existant :')

    chooser.set_decks(['Anglais', 'Anglais::Dune', 'Default'])

    assert chooser.existing_choice.isChecked()
    assert chooser.new_deck.text() == ''
    assert chooser.deck_name() == 'Anglais::Dune'


def test_typing_a_deck_name_switches_back_to_a_new_deck(bench):
    from PyQt6.QtTest import QTest

    bench.settings['deck_name'] = 'Anglais'
    chooser = bench.deck_chooser('Ajouter à un deck existant :')
    chooser.set_decks(['Anglais'])

    QTest.keyClicks(chooser.new_deck, ' Siege and Storm ')

    assert chooser.new_choice.isChecked()
    assert chooser.deck_name() == 'Siege and Storm'

    chooser.set_decks([])

    assert not chooser.existing_choice.isEnabled()
    assert chooser.new_choice.isChecked()


def test_the_source_row_announces_the_chosen_file(bench, desk):
    row, chosen = bench.keep(widgets.SourceRow('vocab.db', 'kindle-vocab-anki-db', ('Base', ['db']), '/ancien/vocab.db')), []
    row.changed.connect(chosen.append)

    row.browse()
    desk.files = ['/kindle/system/vocabulary/vocab.db']
    row.browse()

    assert chosen == ['/kindle/system/vocabulary/vocab.db']
    assert row.path.text() == '/kindle/system/vocabulary/vocab.db'
    assert row.path.isReadOnly()


def test_refilling_a_combo_keeps_its_choice_when_it_still_exists(bench):
    combo, changes = bench.keep(QComboBox()), []
    combo.currentIndexChanged.connect(changes.append)
    widgets.fill_combo(combo, 'Tous les livres', [('dune', 'Dune (2)'), ('siege', 'Siege and Storm (1)')])
    combo.setCurrentIndex(2)

    widgets.fill_combo(combo, 'Tous les livres', [('siege', 'Siege and Storm (3)'), ('nansen', 'Vers le Pôle (1)')])

    assert choices(combo) == ['Tous les livres', 'Siege and Storm (3)', 'Vers le Pôle (1)']
    assert combo.currentData() == 'siege'

    widgets.fill_combo(combo, 'Tous les livres', [('nansen', 'Vers le Pôle (1)')])

    assert combo.currentData() is None
    assert changes == [2]


def test_cells_show_their_text_as_a_tooltip_and_are_read_only_by_default(bench):
    cell = widgets.make_cell('his black kefta billowing around him')

    assert cell.toolTip() == 'his black kefta billowing around him'
    assert not cell.flags() & Qt.ItemFlag.ItemIsEditable

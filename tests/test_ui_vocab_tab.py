import sqlite3
from datetime import date

import pytest

pytest.importorskip('PyQt6.QtWidgets')

from qt.core import QProgressDialog, Qt

from calibre_plugins.kindle_vocab_anki.errors import TranslationError
from calibre_plugins.kindle_vocab_anki.services import Provider, catalog
from calibre_plugins.kindle_vocab_anki.translators import Translator, WiktionaryTranslator
from workbench import FakeTranslator, cell, checks, choices, choose, click, row_of, rows, set_checked, write_vocab_db

FRENCH = {'stench': 'puanteur', 'billow': 'onduler'}


def translations(tab):
    return dict(rows(tab.table, 'Mot', 'Traduction'))


def test_it_lists_the_words_of_the_kindle_with_their_filters(bench, vocab_db):
    tab = bench.vocab_tab(vocab_db)

    assert rows(tab.table, 'Mot', 'Forme de base', 'Traduction', 'Ajouté le', 'Livre', 'Phrase') == [
        ('stench', 'stench', '', '2025-12-31', 'Dune', 'A stench rose from the cave.'),
        ('banquise', 'banquise', '', '2026-06-25', 'Vers le Pôle', 'La banquise craquait.'),
        ('billowing', 'billow', '', '2026-11-18', 'Siege and Storm', 'his black kefta billowing around him'),
    ]
    assert choices(tab.language) == ['Toutes les langues', 'Anglais (2)', 'Français (1)']
    assert choices(tab.book) == ['Tous les livres', 'Siege and Storm (2)', 'Vers le Pôle (1)', 'Dune (1)']
    assert tab.count.text() == '3 mot(s) coché(s) sur 3, dont 0 traduit(s)'
    assert tab.source.path.text() == bench.settings['vocab_db'] == str(vocab_db)
    assert (tab.dates.start.date().toPyDate(), tab.dates.end.date().toPyDate()) == (date(2025, 12, 31), date(2026, 11, 18))
    assert tab.dates.bounds() == (None, None)


def test_it_starts_empty_without_a_database(bench):
    tab = bench.vocab_tab()

    tab.search.setText('stench')
    tab.language.currentIndexChanged.emit(0)

    assert tab.table.rowCount() == 0
    assert choices(tab.language) == choices(tab.book) == []
    assert bench.settings['vocab_db'] == ''
    assert tab.collect_notes() == ([], 0)


def test_it_filters_by_language_book_dates_and_search(bench, vocab_db):
    tab = bench.vocab_tab(vocab_db)
    words = lambda: [word for (word,) in rows(tab.table, 'Mot')]

    choose(tab.language, 'fr')
    assert words() == ['banquise']
    assert choices(tab.book) == ['Tous les livres', 'Vers le Pôle (1)']

    choose(tab.language, None)
    choose(tab.book, 'Siege and Storm')
    assert rows(tab.table, 'Mot', 'Ajouté le', 'Phrase') == [
        ('stench', '2026-11-18', 'free of that rotting stench'),
        ('billowing', '2026-11-18', 'his black kefta billowing around him'),
    ]

    tab.search.setText(' BILL ')
    assert words() == ['billowing']
    assert tab.count.text() == '1 mot(s) coché(s) sur 1, dont 0 traduit(s)'

    tab.search.clear()
    choose(tab.book, None)
    tab.dates.set_bounds(date(2026, 6, 1), date(2026, 6, 30))
    assert words() == ['banquise']


def test_it_reports_an_unreadable_database_and_keeps_the_one_shown(bench, vocab_db, tmp_path, desk):
    (tmp_path / 'notes.db').write_text('pas une base')
    tab = bench.vocab_tab(vocab_db)

    tab.load(str(tmp_path / 'absente.db'))
    tab.load(str(tmp_path / 'notes.db'))

    assert [title for title, message in desk.errors] == ['Vocabulaire Kindle'] * 2
    assert desk.errors[0][1].startswith(f'Impossible de lire {tmp_path / "absente.db"} : ')
    assert tab.table.rowCount() == 3
    assert bench.settings['vocab_db'] == str(vocab_db)


def test_browsing_for_the_database_loads_it(bench, vocab_db, desk):
    tab = bench.vocab_tab()
    desk.files = [str(vocab_db)]

    click(tab, 'Parcourir…')

    assert tab.table.rowCount() == 3
    assert bench.settings['vocab_db'] == str(vocab_db)


def test_it_shows_the_translations_already_in_cache_for_the_chosen_source(bench, vocab_db):
    bench.cache.put('wiktionary', 'en', 'fr', 'stench', '', 'puanteur')
    bench.cache.put('wiktionary', 'en', 'de', 'stench', '', 'Gestank')
    bench.cache.put('deepl', 'en', 'fr', 'billow', 'his black kefta billowing around him', 'onduler')
    bench.cache.put('deepl', 'en', 'fr', 'stench', 'another sentence', 'odeur')

    tab = bench.vocab_tab(vocab_db)

    assert translations(tab) == {'stench': 'puanteur', 'banquise': '', 'billowing': ''}
    assert tab.count.text() == '3 mot(s) coché(s) sur 3, dont 1 traduit(s)'

    choose(tab.provider, 'deepl')

    assert translations(tab) == {'stench': 'puanteur', 'banquise': '', 'billowing': 'onduler'}


def test_changing_the_target_language_forgets_the_translations_shown(bench, vocab_db):
    bench.cache.put('wiktionary', 'en', 'fr', 'stench', '', 'puanteur')
    bench.cache.put('wiktionary', 'en', 'de', 'billow', '', 'wogen')
    tab = bench.vocab_tab(vocab_db)

    choose(tab.target, 'de')

    assert translations(tab) == {'stench': '', 'banquise': '', 'billowing': 'wogen'}


def test_it_offers_every_language_and_source_and_remembers_the_last_ones(bench, vocab_db):
    bench.settings['target_lang'], bench.settings['provider'] = 'de', 'ollama'

    tab = bench.vocab_tab(vocab_db)

    assert choices(tab.provider) == ['Wiktionnaire (hors ligne)', 'DeepL', 'Claude', 'Ollama (local)']
    assert choices(tab.target)[:4] == ['Allemand', 'Anglais', 'Catalan', 'Chinois']
    assert (tab.target.currentData(), tab.provider.currentData()) == ('de', 'ollama')


def test_it_translates_the_checked_words_that_have_no_translation(bench, vocab_db, desk):
    bench.translators['wiktionary'] = translator = FakeTranslator(FRENCH)
    tab = bench.vocab_tab(vocab_db)
    choose(tab.target, 'fr')

    click(tab, 'Traduire les mots cochés')

    assert translator.calls == [('en', 'fr', ['stench', 'billow'])]
    assert translations(tab) == {'stench': 'puanteur', 'banquise': '', 'billowing': 'onduler'}
    assert tab.count.text() == '3 mot(s) coché(s) sur 3, dont 2 traduit(s)'
    assert (bench.settings['target_lang'], bench.settings['provider']) == ('fr', 'wiktionary')
    assert desk.errors == [] and tab.findChild(QProgressDialog).isHidden()
    assert bench.cache.get('fake', 'en', 'fr', 'billow', 'his black kefta billowing around him') == 'onduler'

    assert translations(bench.vocab_tab(vocab_db)) == translations(tab)


def test_it_only_translates_again_when_asked_to_replace(bench, vocab_db, desk):
    bench.translators['wiktionary'] = translator = FakeTranslator({'stench': 'puanteur'})
    tab = bench.vocab_tab(vocab_db)
    set_checked(tab.table, row_of(tab.table, 'Mot', 'billowing'), False)

    click(tab, 'Traduire les mots cochés')
    click(tab, 'Traduire les mots cochés')

    assert translator.calls == [('en', 'fr', ['stench'])]
    assert desk.infos == [('Vocabulaire Kindle', 'Aucun mot coché à traduire.')]

    cell(tab.table, row_of(tab.table, 'Mot', 'stench'), 'Traduction').setText('odeur')
    translator.translations['stench'] = 'relent'
    bench.cache.put('fake', 'en', 'fr', 'stench', 'A stench rose from the cave.', '')
    tab.replace.setChecked(True)
    click(tab, 'Traduire les mots cochés')

    assert translations(tab)['stench'] == 'relent'


def test_it_asks_before_sending_many_words_to_a_paid_service(bench, tmp_path, desk):
    bench.translators['claude'] = paid = FakeTranslator()
    bench.translators['ollama'] = free = FakeTranslator()
    tab = bench.vocab_tab(write_vocab_db(tmp_path / 'vocab.db', 201))

    choose(tab.provider, 'claude')
    desk.answer = False
    click(tab, 'Traduire les mots cochés')

    assert paid.calls == []
    assert desk.questions == [('Vocabulaire Kindle', '201 mots vont être envoyés à Claude, un service payant. Continuer ?')]

    desk.answer = True
    click(tab, 'Traduire les mots cochés')
    choose(tab.provider, 'ollama')
    click(tab, 'Traduire les mots cochés')

    assert sum(len(stems) for source, target, stems in paid.calls) == 201
    assert sum(len(stems) for source, target, stems in free.calls) == 201
    assert len(desk.questions) == 2


def test_it_does_not_ask_for_a_few_words_even_with_a_paid_service(bench, vocab_db, desk):
    bench.translators['deepl'] = translator = FakeTranslator(FRENCH)
    tab = bench.vocab_tab(vocab_db)
    choose(tab.provider, 'deepl')

    click(tab, 'Traduire les mots cochés')

    assert desk.questions == []
    assert len(translator.calls) == 1


def test_it_keeps_the_languages_translated_before_an_error(bench, vocab_db, desk):
    failure = TranslationError('DeepL : HTTP 456 — quota épuisé')
    bench.translators['wiktionary'] = translator = FakeTranslator({'stench': 'Gestank', 'billow': 'wogen'}, {'fr': failure})
    tab = bench.vocab_tab(vocab_db)
    choose(tab.target, 'de')

    click(tab, 'Traduire les mots cochés')

    assert [source for source, target, stems in translator.calls] == ['en', 'fr']
    assert translations(tab) == {'stench': 'Gestank', 'banquise': '', 'billowing': 'wogen'}
    assert desk.errors == [('Vocabulaire Kindle', 'DeepL : HTTP 456 — quota épuisé')]
    assert bench.settings['target_lang'] == 'de'
    assert bench.progress == [0, 0, 2, 2]
    assert bench.steps == ['Traduction en cours…', 'Traduction en cours…']


def test_it_reports_an_unexpected_error_as_such(bench, vocab_db, desk):
    bench.translators['wiktionary'] = FakeTranslator(failures={'en': RuntimeError('boum')})
    tab = bench.vocab_tab(vocab_db)

    click(tab, 'Traduire les mots cochés')

    assert desk.errors == [('Vocabulaire Kindle', 'Erreur inattendue : boum')]


def test_it_stops_at_the_next_batch_when_cancelled(bench, tmp_path):
    tab = bench.vocab_tab(write_vocab_db(tmp_path / 'vocab.db', 25))
    bench.translators['wiktionary'] = translator = FakeTranslator(
        {f'word{index:03d}': f'mot{index}' for index in range(25)},
        on_translate=lambda: click(tab.findChild(QProgressDialog), 'Annuler'),
    )

    click(tab, 'Traduire les mots cochés')

    assert [len(stems) for source, target, stems in translator.calls] == [10]
    assert tab.count.text() == '25 mot(s) coché(s) sur 25, dont 10 traduit(s)'


def test_it_downloads_a_missing_dictionary_before_translating_with_wiktionary(bench, vocab_db, fake_server, tmp_path):
    source = tmp_path / 'source.sqlite3'
    conn = sqlite3.connect(source)
    conn.execute('CREATE TABLE simple_translation (written_rep TEXT, trans_list, max_score, rel_importance)')
    conn.execute("INSERT INTO simple_translation VALUES ('stench', 'puanteur | odeur', 100, 0.9)")
    conn.commit()
    conn.close()
    fake_server.queue(200, source.read_bytes())
    bench.translators['wiktionary'] = WiktionaryTranslator(tmp_path / 'dictionaries', fake_server.url)
    tab = bench.vocab_tab(vocab_db)

    click(tab, 'Traduire les mots cochés')
    click(tab, 'Traduire les mots cochés')

    assert [request['path'] for request in fake_server.requests] == ['/en-fr.sqlite3']
    assert bench.steps == [
        'Téléchargement du dictionnaire Anglais → Français…', 'Traduction en cours…', 'Traduction en cours…',
    ]
    assert translations(tab) == {'stench': 'puanteur, odeur', 'banquise': '', 'billowing': ''}


def test_a_translation_typed_by_hand_is_counted_and_exported(bench, vocab_db):
    tab = bench.vocab_tab(vocab_db)

    cell(tab.table, row_of(tab.table, 'Mot', 'billowing'), 'Traduction').setText('  flotter au vent ')
    notes, skipped = tab.collect_notes()

    assert tab.count.text() == '3 mot(s) coché(s) sur 3, dont 1 traduit(s)'
    assert [(note.key, note.translation) for note in notes] == [('en:billowing', 'flotter au vent')]
    assert skipped == 2

    choose(tab.book, 'Siege and Storm')

    assert translations(tab) == {'stench': '', 'billowing': 'flotter au vent'}


def test_it_makes_a_note_of_each_checked_word_that_has_a_translation(bench, vocab_db):
    bench.translators['wiktionary'] = FakeTranslator(FRENCH)
    tab = bench.vocab_tab(vocab_db)
    click(tab, 'Traduire les mots cochés')
    set_checked(tab.table, row_of(tab.table, 'Mot', 'billowing'), False)

    notes, skipped = tab.collect_notes()

    assert [(note.key, note.word, note.translation, note.sentence, note.highlight, note.book, note.tags, note.lang)
            for note in notes] == [
        ('en:stench', 'stench', 'puanteur', 'A stench rose from the cave.', 'stench', 'Dune', ('kindle', 'en', 'dune'), 'en'),
    ]
    assert (notes[0].note, notes[0].passage, notes[0].audio) == ('', False, '')
    assert skipped == 1
    assert tab.export_bar.collect_notes() == (notes, skipped)


def test_checking_and_unchecking_everything_updates_the_count(bench, vocab_db):
    tab = bench.vocab_tab(vocab_db)

    click(tab, 'Tout décocher')

    assert checks(tab.table) == [False, False, False]
    assert tab.count.text() == '0 mot(s) coché(s) sur 3, dont 0 traduit(s)'

    click(tab, 'Tout cocher')
    set_checked(tab.table, 0, False)

    assert tab.count.text() == '2 mot(s) coché(s) sur 3, dont 0 traduit(s)'


def test_translations_follow_their_word_when_the_table_is_sorted(bench, vocab_db):
    bench.translators['wiktionary'] = FakeTranslator(FRENCH)
    tab = bench.vocab_tab(vocab_db)
    tab.table.sortItems(1, Qt.SortOrder.AscendingOrder)

    click(tab, 'Traduire les mots cochés')

    assert rows(tab.table, 'Mot', 'Traduction') == [('banquise', ''), ('billowing', 'onduler'), ('stench', 'puanteur')]


def test_a_source_added_to_the_catalog_is_offered_and_translates(bench, vocab_db):
    class Echo(Translator):
        cache_id = 'echo'

        def translate(self, items, source, target):
            return {item.key: item.stem[::-1] for item in items}

    bench.services.translators = catalog(*bench.services.translators.values(), Provider('echo', 'Écho', lambda services: Echo()))
    tab = bench.vocab_tab(vocab_db)

    choose(tab.provider, 'echo')
    click(tab, 'Traduire les mots cochés')

    assert choices(tab.provider) == ['Wiktionnaire (hors ligne)', 'DeepL', 'Claude', 'Ollama (local)', 'Écho']
    assert translations(tab) == {'stench': 'hcnets', 'banquise': '', 'billowing': 'wollib'}
    assert bench.settings['provider'] == 'echo'


def test_a_system_error_while_translating_is_reported_as_unexpected(bench, vocab_db, desk):
    bench.translators['wiktionary'] = FakeTranslator(failures={'en': PermissionError('cache en lecture seule')})
    tab = bench.vocab_tab(vocab_db)

    click(tab, 'Traduire les mots cochés')

    assert desk.errors == [('Vocabulaire Kindle', 'Erreur inattendue : cache en lecture seule')]

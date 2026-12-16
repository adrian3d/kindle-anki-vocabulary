import hashlib
from datetime import date

import pytest

pytest.importorskip('PyQt6.QtWidgets')

from qt.core import QApplication, QProgressDialog

from calibre_plugins.kindle_vocab_anki import clippings
from calibre_plugins.kindle_vocab_anki.errors import TranslationError
from test_clippings import SAMPLE
from workbench import FakeLlm, checks, choices, choose, click, rows, set_checked

FEAR = "La peur tue l'esprit."
QUESTION = 'Puis-je savoir ce que vous regardez ?'
CARDS = {
    FEAR: [{'kind': 'vocabulary', 'excerpt': 'peur', 'front': 'peur', 'back': 'fear'}],
    QUESTION: [{'kind': 'expression', 'excerpt': 'Puis-je savoir', 'front': 'puis-je savoir ...', 'back': 'may I know ...'}],
}


@pytest.fixture
def clippings_file(tmp_path):
    path = tmp_path / 'My Clippings.txt'
    path.write_text(SAMPLE, encoding='utf-8')
    return path


def many_highlights(count):
    return ''.join(
        f'Dune (Frank Herbert)\r\n- Your Highlight at location {index + 1} | Added on Wednesday, 31 December 2025 10:31:20\r\n\r\n'
        f'Passage numéro {index}\r\n==========\r\n'
        for index in range(count)
    )


def test_it_lists_the_highlights_with_their_notes_and_reference(bench, clippings_file):
    tab = bench.highlights_tab(clippings_file)

    assert rows(tab.table, 'Date', 'Livre', 'Référence', 'Texte', 'Note') == [
        ('2022-12-12', 'Mamu (Alces)', 'p. 72 · emp. 1096 · 12/12/2022', QUESTION, 'Trop poli'),
        ('2026-01-01', 'Dune (Frank Herbert)', 'emp. 10 · 01/01/2026', '', 'Note isolée'),
        ('2025-12-31', 'Dune (Frank Herbert)', 'emp. 2787-2788 · 31/12/2025', FEAR, ''),
    ]
    assert choices(tab.book) == ['Tous les livres', 'Dune (Frank Herbert) (2)', 'Mamu (Alces) (1)']
    assert tab.count.text() == '3 passage(s) coché(s) sur 3 affiché(s), 3 au total'
    assert tab.source.path.text() == bench.settings['clippings'] == str(clippings_file)
    assert (tab.dates.start.date().toPyDate(), tab.dates.end.date().toPyDate()) == (date(2022, 12, 12), date(2026, 1, 1))


def test_it_filters_by_book_and_dates(bench, clippings_file):
    tab = bench.highlights_tab(clippings_file)

    choose(tab.book, 'Dune (Frank Herbert)')

    assert [text for (text,) in rows(tab.table, 'Texte')] == ['', FEAR]
    assert tab.count.text() == '2 passage(s) coché(s) sur 2 affiché(s), 3 au total'

    tab.dates.set_bounds(date(2025, 12, 31), date(2025, 12, 31))

    assert [text for (text,) in rows(tab.table, 'Texte')] == [FEAR]


def test_it_reports_an_unreadable_file_and_keeps_the_highlights_shown(bench, clippings_file, tmp_path, desk):
    (tmp_path / 'binaire.txt').write_bytes(b'\xff\xfe\xff')
    tab = bench.highlights_tab(clippings_file)

    tab.load(str(tmp_path / 'absent.txt'))
    tab.load(str(tmp_path / 'binaire.txt'))

    assert [title for title, message in desk.errors] == ['Surlignages Kindle'] * 2
    assert desk.errors[0][1].startswith(f'Impossible de lire {tmp_path / "absent.txt"} : ')
    assert tab.table.rowCount() == 3
    assert bench.settings['clippings'] == str(clippings_file)


def test_browsing_for_the_clippings_loads_them(bench, clippings_file, desk):
    tab = bench.highlights_tab()
    desk.files = [str(clippings_file)]

    click(tab, 'Parcourir…')

    assert tab.table.rowCount() == 3


def test_it_makes_a_quote_card_of_each_checked_highlight(bench, clippings_file):
    tab = bench.highlights_tab(clippings_file)

    notes, skipped = tab.collect_notes()

    assert [(note.key, note.word, note.translation, note.book, note.tags, note.note, note.passage) for note in notes] == [
        ('passage:' + hashlib.sha1(QUESTION.encode('utf-8')).hexdigest(), QUESTION, '', 'Mamu (Alces)',
         ('kindle', 'surlignage', 'mamu-alces'), 'Trop poli — p. 72 · emp. 1096 · 12/12/2022', True),
        ('passage:' + hashlib.sha1(FEAR.encode('utf-8')).hexdigest(), FEAR, '', 'Dune (Frank Herbert)',
         ('kindle', 'surlignage', 'dune-frank-herbert'), 'emp. 2787-2788 · 31/12/2025', True),
    ]
    assert (notes[0].sentence, notes[0].highlight, notes[0].lang, notes[0].audio) == ('', '', '', '')
    assert skipped == 1
    assert tab.export_bar.collect_notes() == (notes, skipped)


def test_quote_cards_have_neither_reverse_nor_pronunciation(bench, clippings_file):
    bar = bench.highlights_tab(clippings_file).export_bar

    assert bar.reverse.isHidden() and bar.audio.isHidden() and bar.audio_provider.isHidden()
    assert not bar.reverse.isChecked() and not bar.audio.isChecked()


def test_it_copies_the_checked_highlights_as_markdown(bench, clippings_file):
    tab = bench.highlights_tab(clippings_file)
    set_checked(tab.table, 0, False)

    click(tab, 'Copier en Markdown')

    assert QApplication.clipboard().text() == clippings.to_markdown(clippings.parse(SAMPLE)[1:])
    assert tab.count.text() == '2 passage(s) copié(s) dans le presse-papiers'


def test_it_exports_the_checked_highlights_as_markdown(bench, clippings_file, tmp_path, desk):
    tab = bench.highlights_tab(clippings_file)
    desk.save_path = str(tmp_path / 'export.md')

    click(tab, 'Exporter en Markdown…')
    choose(tab.book, 'Dune (Frank Herbert)')
    click(tab, 'Exporter en Markdown…')

    assert (tmp_path / 'export.md').read_text(encoding='utf-8') == clippings.to_markdown(clippings.parse(SAMPLE)[1:])
    assert desk.infos == [
        ('Surlignages Kindle', f'3 passage(s) exporté(s) dans {tmp_path / "export.md"}.'),
        ('Surlignages Kindle', f'2 passage(s) exporté(s) dans {tmp_path / "export.md"}.'),
    ]
    assert [(request['name'], request['filters'], request['initial_filename']) for request in desk.save_requests] == [
        ('kindle-vocab-anki-markdown', [('Markdown', ['md'])], 'surlignages-kindle.md'),
        ('kindle-vocab-anki-markdown', [('Markdown', ['md'])], 'dune-frank-herbert.md'),
    ]


def test_it_does_not_export_markdown_without_a_highlight_a_file_or_a_writable_folder(bench, clippings_file, tmp_path, desk):
    tab = bench.highlights_tab(clippings_file)

    click(tab, 'Exporter en Markdown…')
    desk.save_path = str(tmp_path / 'absent' / 'export.md')
    click(tab, 'Exporter en Markdown…')
    click(tab, 'Tout décocher')
    click(tab, 'Exporter en Markdown…')

    assert desk.infos == []
    assert len(desk.save_requests) == 2
    assert desk.errors[0][1].startswith('Écriture impossible : ')
    assert desk.errors[1] == ('Surlignages Kindle', 'Aucun surlignage coché.')


def test_checking_and_unchecking_everything_updates_the_count(bench, clippings_file):
    tab = bench.highlights_tab(clippings_file)

    click(tab, 'Tout décocher')

    assert checks(tab.table) == [False, False, False]
    assert tab.count.text() == '0 passage(s) coché(s) sur 3 affiché(s), 3 au total'

    click(tab, 'Tout cocher')
    set_checked(tab.table, 2, False)

    assert tab.count.text() == '2 passage(s) coché(s) sur 3 affiché(s), 3 au total'
    assert [note.word for note in tab.collect_notes()[0]] == [QUESTION]


def test_it_only_offers_language_models_to_extract_flashcards(bench, clippings_file):
    bench.settings['target_lang'], bench.settings['extract_provider'] = 'en', 'ollama'

    tab = bench.highlights_tab(clippings_file)

    assert choices(tab.provider) == ['Claude', 'Ollama (local)']
    assert (tab.target.currentData(), tab.provider.currentData()) == ('en', 'ollama')


def test_it_extracts_flashcards_from_the_checked_highlights_and_opens_them_for_review(bench, clippings_file, desk):
    bench.llms['claude'] = llm = FakeLlm(CARDS)
    tab = bench.highlights_tab(clippings_file)
    choose(tab.target, 'en')

    click(tab, 'Extraire vocabulaire et tournures…')

    review = desk.opened[-1]
    assert llm.calls == [[QUESTION, FEAR]]
    assert review.windowTitle() == 'Flashcards extraites des surlignages'
    assert rows(review.table, 'Type', 'Recto', 'Verso', 'Passage') == [
        ('Tournure', 'puis-je savoir ...', 'may I know ...', QUESTION),
        ('Vocabulaire', 'peur', 'fear', FEAR),
    ]
    assert (bench.settings['target_lang'], bench.settings['extract_provider']) == ('en', 'claude')
    assert bench.steps == ['Analyse des surlignages : 0/2 passage(s)…', 'Analyse des surlignages : 2/2 passage(s)…']
    assert bench.progress == [0, 0, 2]
    assert tab.findChild(QProgressDialog).isHidden()


def test_it_asks_the_model_again_only_when_told_to(bench, clippings_file, desk):
    bench.llms['claude'] = llm = FakeLlm(CARDS)
    tab = bench.highlights_tab(clippings_file)

    click(tab, 'Extraire vocabulaire et tournures…')
    click(tab, 'Extraire vocabulaire et tournures…')
    tab.refresh_cards.setChecked(True)
    click(tab, 'Extraire vocabulaire et tournures…')

    assert len(llm.calls) == 2
    assert len(desk.opened) == 3


def test_it_says_when_there_is_nothing_to_extract_or_nothing_found(bench, clippings_file, desk):
    bench.llms['claude'] = llm = FakeLlm()
    tab = bench.highlights_tab(clippings_file)

    click(tab, 'Extraire vocabulaire et tournures…')
    set_checked(tab.table, 0, False)
    set_checked(tab.table, 2, False)
    click(tab, 'Extraire vocabulaire et tournures…')

    assert desk.infos == [('Surlignages Kindle', "Le modèle n'a rien trouvé à mettre en carte dans ces passages.")]
    assert desk.errors == [('Surlignages Kindle', 'Aucun surlignage coché.')]
    assert desk.opened == [] and len(llm.calls) == 1


def test_it_reports_the_errors_of_the_model(bench, clippings_file, desk):
    bench.llms['claude'] = FakeLlm(error=TranslationError('Claude : requête refusée par le modèle'))
    bench.llms['ollama'] = FakeLlm(error=RuntimeError('boum'))
    tab = bench.highlights_tab(clippings_file)

    click(tab, 'Extraire vocabulaire et tournures…')
    choose(tab.provider, 'ollama')
    click(tab, 'Extraire vocabulaire et tournures…')

    assert desk.errors == [
        ('Surlignages Kindle', 'Claude : requête refusée par le modèle'),
        ('Surlignages Kindle', 'Erreur inattendue : boum'),
    ]
    assert desk.opened == []
    assert bench.settings['extract_provider'] == 'ollama'


def test_it_asks_before_sending_many_passages_to_a_paid_service(bench, tmp_path, desk):
    path = tmp_path / 'My Clippings.txt'
    path.write_text(many_highlights(201), encoding='utf-8')
    bench.llms['claude'] = paid = FakeLlm(cache_id='payant')
    bench.llms['ollama'] = free = FakeLlm(cache_id='gratuit')
    tab = bench.highlights_tab(path)

    desk.answer = False
    click(tab, 'Extraire vocabulaire et tournures…')

    assert paid.calls == []
    assert desk.questions == [('Surlignages Kindle', '201 passages vont être envoyés à Claude, un service payant. Continuer ?')]

    desk.answer = True
    click(tab, 'Extraire vocabulaire et tournures…')
    choose(tab.provider, 'ollama')
    click(tab, 'Extraire vocabulaire et tournures…')

    assert sum(len(call) for call in paid.calls) == sum(len(call) for call in free.calls) == 201
    assert len(desk.questions) == 2


def test_it_stops_extracting_at_the_next_batch_when_cancelled(bench, tmp_path):
    path = tmp_path / 'My Clippings.txt'
    path.write_text(many_highlights(25), encoding='utf-8')
    tab = bench.highlights_tab(path)
    bench.llms['claude'] = llm = FakeLlm()
    llm.complete_json = lambda *args, **kwargs: (click(tab.findChild(QProgressDialog), 'Annuler'), llm.calls.append(1), {'cards': []})[2]

    click(tab, 'Extraire vocabulaire et tournures…')

    assert llm.calls == [1]


def test_a_system_error_while_extracting_is_reported_as_unexpected(bench, clippings_file, desk):
    bench.llms['claude'] = FakeLlm(error=PermissionError('cache en lecture seule'))
    tab = bench.highlights_tab(clippings_file)

    click(tab, 'Extraire vocabulaire et tournures…')

    assert desk.errors == [('Surlignages Kindle', 'Erreur inattendue : cache en lecture seule')]

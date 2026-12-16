import pytest

pytest.importorskip('PyQt6.QtWidgets')

from qt.core import QProgressDialog

from calibre_plugins.kindle_vocab_anki.notes import Note
from calibre_plugins.kindle_vocab_anki.audio import SpeechError
from workbench import FakeAudio, choices, choose, click, read_package

NOTES = [
    Note('en:stench', 'stench', 'puanteur', 'free of that rotting stench', 'stench', 'Dune', ('kindle', 'en', 'dune'), lang='en'),
    Note('en:billowing', 'billow', 'onduler', 'his black kefta billowing around him', 'billowing', 'Dune', lang='en'),
]
QUOTE = Note('passage:1', 'La peur tue l\'esprit.', '', book='Dune', note='emp. 12', passage=True, lang='fr')


def make_bar(bench, notes=NOTES, skipped=0, **options):
    return bench.export_bar(lambda: (list(notes), skipped), **options)


def test_it_starts_from_the_options_used_last_time(bench):
    bar = make_bar(bench)

    assert bar.deck.text() == 'Kindle vocabulary'
    assert choices(bar.format) == ['Paquet Anki (.apkg)', 'CSV pour Anki (.csv)']
    assert choices(bar.audio_provider) == ['Wiktionnaire', 'Ollama (local)']
    assert (bar.format.currentData(), bar.reverse.isChecked(), bar.audio.isChecked()) == ('apkg', True, True)
    assert bar.reverse.isEnabled() and bar.audio_provider.isEnabled()
    assert bar.chosen_audio_provider() == 'wiktionary'

    bench.settings.update(deck_name='Anglais', export_format='csv', reverse=False, audio=False, audio_provider='ollama')
    remembered = make_bar(bench)

    assert remembered.deck.text() == 'Anglais'
    assert (remembered.format.currentData(), remembered.reverse.isChecked(), remembered.audio.isChecked()) == ('csv', False, False)
    assert not remembered.reverse.isEnabled() and not remembered.audio_provider.isEnabled()
    assert remembered.audio_provider.currentData() == 'ollama'
    assert remembered.chosen_audio_provider() == ''


def test_card_directions_only_apply_to_a_package_and_the_source_to_a_pronunciation(bench):
    bar = make_bar(bench)

    choose(bar.format, 'csv')
    bar.audio.setChecked(False)

    assert not bar.reverse.isEnabled() and not bar.audio_provider.isEnabled()

    choose(bar.format, 'apkg')
    bar.audio.setChecked(True)
    choose(bar.audio_provider, 'ollama')

    assert bar.reverse.isEnabled() and bar.audio_provider.isEnabled()
    assert bar.chosen_audio_provider() == 'ollama'


def test_quote_cards_hide_the_options_that_do_not_apply_and_leave_them_as_remembered(bench, tmp_path, desk):
    bar = make_bar(bench, [QUOTE], reverse_allowed=False, audio_allowed=False)
    desk.save_path = str(tmp_path / 'citations.apkg')

    click(bar, 'Exporter…')

    assert bar.reverse.isHidden() and bar.audio.isHidden() and bar.audio_provider.isHidden()
    assert bar.chosen_audio_provider() == ''
    assert read_package(tmp_path / 'citations.apkg').cards == 1
    assert 'reverse' not in bench.settings and 'audio' not in bench.settings and 'audio_provider' not in bench.settings


def test_it_needs_a_deck_name_and_a_note_to_export(bench, desk):
    empty = make_bar(bench, [])
    unnamed = make_bar(bench)
    unnamed.deck.setText('   ')

    click(empty, 'Exporter…')
    click(unnamed, 'Exporter…')

    message = 'Rien à exporter : il faut un nom de deck et au moins une ligne cochée exportable.'
    assert desk.errors == [('Export Anki', message)] * 2
    assert desk.save_requests == []


def test_it_does_nothing_when_no_file_is_chosen(bench, desk):
    bar = make_bar(bench)
    bar.deck.setText('Anglais')

    click(bar, 'Exporter…')

    assert desk.infos == desk.errors == []
    assert 'deck_name' not in bench.settings


def test_it_exports_a_csv_and_remembers_the_options(bench, tmp_path, desk):
    bar = make_bar(bench, skipped=3)
    bar.deck.setText(' Anglais ')
    choose(bar.format, 'csv')
    bar.audio.setChecked(False)
    desk.save_path = str(tmp_path / 'Anglais.csv')

    click(bar, 'Exporter…')

    lines = (tmp_path / 'Anglais.csv').read_text(encoding='utf-8').splitlines()
    assert lines[:3] == ['#separator:Comma', '#html:true', '#deck:Anglais']
    assert [line.split(',')[0] for line in lines[5:]] == ['stench', 'billow']
    assert desk.infos == [('Export Anki', f'2 note(s) exportée(s) dans {tmp_path / "Anglais.csv"}.\n'
                                          '3 ligne(s) cochée(s) sans contenu exportable ont été ignorée(s).')]
    assert desk.save_requests == [{'name': 'kindle-vocab-anki-export-csv', 'title': 'Exporter pour Anki',
                                   'filters': [('CSV pour Anki (.csv)', ['csv'])], 'initial_filename': 'Anglais.csv'}]
    assert bench.settings == {'deck_name': 'Anglais', 'export_format': 'csv', 'reverse': True, 'audio': False,
                              'audio_provider': 'wiktionary'}


def test_it_reports_a_csv_that_cannot_be_written(bench, tmp_path, desk):
    bar = make_bar(bench)
    choose(bar.format, 'csv')
    desk.save_path = str(tmp_path / 'absent' / 'Anglais.csv')

    click(bar, 'Exporter…')

    assert desk.infos == []
    assert desk.errors[0][0] == 'Export Anki' and desk.errors[0][1].startswith('Écriture impossible : ')
    assert 'export_format' not in bench.settings


def test_it_exports_a_silent_package_when_pronunciation_is_off(bench, tmp_path, desk):
    bench.audio_sources['wiktionary'] = source = FakeAudio(tmp_path / 'audio', {'stench'})
    bar = make_bar(bench)
    bar.audio.setChecked(False)
    bar.reverse.setChecked(False)
    desk.save_path = str(tmp_path / 'deck.apkg')

    click(bar, 'Exporter…')

    package = read_package(tmp_path / 'deck.apkg')
    assert 'Kindle vocabulary' in package.decks
    assert [(fields[0], fields[1], fields[-1]) for fields in package.notes] == [('stench', 'puanteur', ''), ('billow', 'onduler', '')]
    assert (package.cards, package.media) == (2, [])
    assert source.asked == []
    assert desk.infos == [('Export Anki', f'2 note(s) exportée(s) dans {tmp_path / "deck.apkg"}.')]
    assert desk.save_requests[0]['filters'] == [('Paquet Anki (.apkg)', ['apkg'])]
    assert (bench.settings['export_format'], bench.settings['reverse'], bench.settings['audio']) == ('apkg', False, False)
    assert bar.findChild(QProgressDialog).isHidden()


def test_it_adds_the_pronunciations_of_the_chosen_source_to_the_package(bench, tmp_path, desk):
    bench.audio_sources['wiktionary'] = source = FakeAudio(tmp_path / 'audio', {'stench'})
    bar = make_bar(bench, [*NOTES, QUOTE])
    desk.save_path = str(tmp_path / 'deck.apkg')

    click(bar, 'Exporter…')

    package = read_package(tmp_path / 'deck.apkg')
    assert sorted(source.asked) == [('billow', 'en'), ('stench', 'en')]
    assert package.media == ['kindle-en-stench.ogg']
    assert [fields[-1] for fields in package.notes] == [
        '[sound:kindle-en-stench.ogg]', '[anki:tts lang=en_US]billow[/anki:tts]', '',
    ]
    assert package.cards == 6
    assert bench.steps == ['Prononciations Wiktionary : 1/2…', 'Prononciations Wiktionary : 2/2…']
    assert (bench.settings['audio'], bench.settings['audio_provider']) == (True, 'wiktionary')


def test_it_reports_a_package_that_cannot_be_written_or_spoken(bench, tmp_path, desk):
    failure = SpeechError('Ollama : aucun modèle audio choisi (Préférences du plugin)')
    bench.audio_sources['ollama'] = FakeAudio(tmp_path / 'audio', error=failure)
    bar = make_bar(bench)
    bar.audio.setChecked(False)
    desk.save_path = str(tmp_path / 'absent' / 'deck.apkg')

    click(bar, 'Exporter…')
    bar.audio.setChecked(True)
    choose(bar.audio_provider, 'ollama')
    desk.save_path = str(tmp_path / 'deck.apkg')
    click(bar, 'Exporter…')

    assert desk.infos == []
    assert desk.errors[0][1].startswith('Écriture impossible : [Errno 2]')
    assert desk.errors[1] == ('Export Anki', 'Écriture impossible : Ollama : aucun modèle audio choisi (Préférences du plugin)')
    assert 'export_format' not in bench.settings


def test_it_needs_a_note_to_open_a_send_window(bench, desk):
    bar = make_bar(bench, [])

    click(bar, 'Envoyer au téléphone…')
    click(bar, 'Envoyer vers AnkiWeb…')

    message = 'Rien à envoyer : cochez au moins une ligne exportable.'
    assert desk.errors == [('Envoyer au téléphone', message), ('Envoyer vers AnkiWeb', message)]
    assert desk.opened == []


def test_it_opens_the_send_windows_with_the_notes_and_the_chosen_pronunciation(bench, tmp_path, desk):
    bench.audio_sources['ollama'] = source = FakeAudio(tmp_path / 'audio', {'stench'})
    bar = make_bar(bench, skipped=1)
    choose(bar.audio_provider, 'ollama')

    click(bar, 'Envoyer au téléphone…')
    click(bar, 'Envoyer vers AnkiWeb…')

    to_phone, to_ankiweb = desk.opened
    assert (to_phone.windowTitle(), to_ankiweb.windowTitle()) == ('Envoyer au téléphone', 'Envoyer vers AnkiWeb')
    assert to_phone.summary.text() == ('2 note(s) à envoyer vers AnkiDroid, par le câble USB. '
                                       '1 ligne(s) cochée(s) sans contenu exportable sont laissées de côté.')
    assert (bench.settings['audio'], bench.settings['audio_provider']) == (True, 'ollama')
    assert 'reverse' not in bench.settings

    click(to_phone, 'Envoyer')

    assert bench.phone.received[0].media == ['kindle-en-stench.ogg']
    assert sorted(source.asked) == [('billow', 'en'), ('stench', 'en')]


def test_the_send_windows_of_quote_cards_offer_no_reverse(bench, desk):
    bar = make_bar(bench, [QUOTE], reverse_allowed=False, audio_allowed=False)

    click(bar, 'Envoyer au téléphone…')

    assert desk.opened[0].reverse.isHidden() and not desk.opened[0].reverse.isChecked()


def test_a_pronunciation_source_that_cannot_be_built_is_reported_like_any_export_failure(bench, tmp_path, desk):
    bench.settings['wikimedia_contact'] = None
    bar = make_bar(bench)
    desk.save_path = str(tmp_path / 'deck.apkg')

    click(bar, 'Exporter…')

    assert desk.errors == [('Export Anki', "Écriture impossible : Erreur inattendue : 'NoneType' object has no attribute 'strip'")]
    assert bar.findChild(QProgressDialog).isHidden()

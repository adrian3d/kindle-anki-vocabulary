import threading

import pytest

pytest.importorskip('PyQt6.QtWidgets')

from calibre_plugins.kindle_vocab_anki import phone
from calibre_plugins.kindle_vocab_anki.errors import AnkiWebError
from calibre_plugins.kindle_vocab_anki.notes import Note
from workbench import FakeAudio, choices, click

NOTES = [
    Note('en:stench', 'stench', 'puanteur', 'free of that rotting stench', 'stench', 'Dune', ('kindle', 'en', 'dune'), lang='en'),
    Note('en:billowing', 'billow', 'onduler', 'his black kefta billowing around him', 'billowing', 'Dune', lang='en'),
]
ACCOUNT = {'hkey': 'HKEY', 'endpoint': 'https://sync.example/'}


def log_in(bench):
    bench.settings.update(ankiweb_user='lecteur@example.org', ankiweb_hkey='HKEY', ankiweb_endpoint='https://sync.example/')


def test_the_phone_window_lists_the_decks_of_the_connected_phone(bench):
    window = bench.phone_dialog(NOTES, skipped=1)

    assert window.windowTitle() == 'Envoyer au téléphone'
    assert window.summary.text() == ('2 note(s) à envoyer vers AnkiDroid, par le câble USB. '
                                     '1 ligne(s) cochée(s) sans contenu exportable sont laissées de côté.')
    assert window.phone_status.text() == 'Téléphone SERIAL connecté, 2 deck(s) dans AnkiDroid.'
    assert window.chooser.existing_choice.text() == 'Ajouter à un deck existant du téléphone :'
    assert choices(window.chooser.existing_deck) == ['Default', 'Anglais']
    assert window.send_button.isEnabled() and window.refresh_button.isEnabled()
    assert window.busy_bar.isHidden() and window.progress.text() == ''


def test_the_phone_window_waits_for_a_phone_and_refreshes(bench):
    bench.phone_error = phone.PhoneError('Aucun téléphone détecté : branchez-le en USB et activez le débogage USB.')
    window = bench.phone_dialog(NOTES)

    assert window.phone_status.text() == ('Téléphone non disponible. Aucun téléphone détecté : branchez-le en USB et '
                                          'activez le débogage USB.')
    assert not window.send_button.isEnabled()
    assert choices(window.chooser.existing_deck) == []

    bench.phone_error = None
    click(window, 'Actualiser')

    assert window.phone_status.text() == 'Téléphone SERIAL connecté, 2 deck(s) dans AnkiDroid.'
    assert window.send_button.isEnabled()


def test_it_needs_a_deck_name_to_send(bench):
    window = bench.phone_dialog(NOTES)

    window.chooser.new_deck.setText('  ')

    assert not window.send_button.isEnabled()

    window.chooser.existing_choice.setChecked(True)

    assert window.send_button.isEnabled()


def test_it_sends_a_package_to_the_phone_and_remembers_the_deck(bench):
    window = bench.phone_dialog(NOTES)
    window.chooser.new_deck.setText('Anglais::Dune')
    window.reverse.setChecked(False)

    click(window, 'Envoyer')

    package = bench.phone.received[0]
    assert 'Anglais::Dune' in package.decks
    assert [fields[0] for fields in package.notes] == ['stench', 'billow']
    assert (package.cards, package.media) == (2, [])
    assert window.progress.text() == '2 note(s) importée(s) dans le deck « Anglais::Dune » du téléphone.'
    assert (bench.settings['deck_name'], bench.settings['reverse']) == ('Anglais::Dune', False)
    assert window.busy_bar.isHidden() and window.send_button.isEnabled()


def test_it_says_when_the_import_must_be_confirmed_on_the_phone_or_failed(bench):
    window = bench.phone_dialog(NOTES)

    bench.phone.outcome = phone.NEEDS_CONFIRMATION
    click(window, 'Envoyer')

    assert window.progress.text() == ("Le paquet est ouvert dans AnkiDroid, mais la validation automatique n'a pas abouti : "
                                      "confirmez l'import sur le téléphone.")

    bench.phone.error = phone.PhoneError("Le téléphone est verrouillé : déverrouillez-le puis relancez l'envoi.")
    click(window, 'Envoyer')

    assert window.progress.text() == "Échec : Le téléphone est verrouillé : déverrouillez-le puis relancez l'envoi."

    bench.phone.error = RuntimeError('boum')
    click(window, 'Envoyer')

    assert window.progress.text() == 'Échec : Erreur inattendue : boum'


def test_quote_cards_are_sent_in_one_direction_without_touching_the_remembered_one(bench):
    window = bench.phone_dialog([Note('passage:1', 'La peur tue.', '', passage=True)], reverse_allowed=False)

    click(window, 'Envoyer')

    assert window.reverse.isHidden()
    assert bench.phone.received[0].cards == 1
    assert 'reverse' not in bench.settings


def test_a_send_window_stays_open_and_locked_while_it_works(bench):
    window, sending, release = bench.phone_dialog(NOTES), threading.Event(), threading.Event()

    def blocked(path, on_step=lambda message: None):
        sending.set()
        release.wait(10)
        return phone.IMPORTED

    bench.phone.send_package = blocked
    bench.background = True
    click(window, 'Envoyer')
    bench.wait(sending.is_set)

    window.reject()
    window.load_decks()

    assert window.busy()
    assert window.progress.text() == 'Opération en cours : patientez avant de fermer.'
    assert not window.send_button.isEnabled() and not window.refresh_button.isEnabled()
    assert not window.busy_bar.isHidden()

    release.set()
    bench.wait(lambda: 'importée' in window.progress.text())

    assert not window.busy()
    assert window.send_button.isEnabled() and window.refresh_button.isEnabled()
    assert window.busy_bar.isHidden()


def test_the_ankiweb_window_asks_to_log_in_first(bench):
    window = bench.ankiweb_dialog(NOTES)

    assert window.windowTitle() == 'Envoyer vers AnkiWeb'
    assert window.summary.text() == '2 note(s) à envoyer vers votre compte AnkiWeb, directement depuis cet ordinateur.'
    assert window.account_status.text() == 'Non connecté.'
    assert not window.send_button.isEnabled()
    assert not window.username.isHidden() and not window.password.isHidden() and not window.login_button.isHidden()
    assert window.logout_button.isHidden()
    assert bench.ankiweb.calls == []

    click(window, 'Se connecter')

    assert window.progress.text() == "Saisissez l'adresse e-mail et le mot de passe du compte AnkiWeb."
    assert bench.ankiweb.calls == []


def test_logging_in_installs_the_libraries_keeps_the_session_and_lists_the_decks(bench):
    bench.ankiweb.installed = False
    window = bench.ankiweb_dialog(NOTES)
    window.username.setText(' lecteur@example.org ')
    window.password.setText('secret')

    click(window, 'Se connecter')

    assert bench.ankiweb.calls == [('install',), ('login', 'lecteur@example.org', 'secret', ''), ('decks', ACCOUNT)]
    assert bench.settings == {'ankiweb_user': 'lecteur@example.org', 'ankiweb_hkey': 'HKEY',
                              'ankiweb_endpoint': 'https://sync.example/'}
    assert window.password.text() == ''
    assert window.account_status.text() == 'Connecté en tant que lecteur@example.org.'
    assert window.progress.text() == '2 deck(s) dans la collection AnkiWeb.'
    assert choices(window.chooser.existing_deck) == ['Default', 'Anglais']
    assert window.chooser.existing_choice.text() == 'Ajouter à un deck existant du compte :'
    assert window.username.isHidden() and window.login_button.isHidden() and not window.logout_button.isHidden()
    assert window.send_button.isEnabled()


def test_it_does_not_install_the_libraries_twice_and_reports_refused_credentials(bench):
    window = bench.ankiweb_dialog(NOTES)
    window.username.setText('lecteur@example.org')
    window.password.setText('faux')

    window.password.returnPressed.emit()

    assert bench.ankiweb.calls == [('login', 'lecteur@example.org', 'faux', '')]
    assert window.progress.text() == 'Échec : AnkiWeb a refusé les identifiants. Reconnectez-vous.'
    assert 'ankiweb_hkey' not in bench.settings
    assert window.account_status.text() == 'Non connecté.'


def test_a_kept_session_lists_the_decks_when_the_window_opens(bench):
    log_in(bench)
    bench.settings['deck_name'] = 'Anglais'

    window = bench.ankiweb_dialog(NOTES)

    assert bench.ankiweb.calls == [('decks', ACCOUNT)]
    assert window.account_status.text() == 'Connecté en tant que lecteur@example.org.'
    assert window.chooser.deck_name() == 'Anglais' and window.chooser.existing_choice.isChecked()
    assert window.send_button.isEnabled()


def test_a_kept_session_that_no_longer_works_says_why(bench):
    log_in(bench)
    bench.ankiweb.error = AnkiWebError('Les bibliothèques Anki ne sont pas installées.')

    window = bench.ankiweb_dialog(NOTES)

    assert window.progress.text() == 'Échec : Les bibliothèques Anki ne sont pas installées.'
    assert choices(window.chooser.existing_deck) == []


def test_logging_out_forgets_the_session_and_the_local_copy(bench):
    log_in(bench)
    window = bench.ankiweb_dialog(NOTES)

    click(window, 'Se déconnecter')

    assert bench.settings['ankiweb_hkey'] == ''
    assert bench.settings['ankiweb_user'] == 'lecteur@example.org'
    assert bench.ankiweb.calls[-1] == ('forget',)
    assert window.account_status.text() == 'Non connecté.' and window.progress.text() == ''
    assert choices(window.chooser.existing_deck) == []
    assert not window.send_button.isEnabled() and not window.username.isHidden()


def test_it_sends_the_package_to_ankiweb_and_reports_what_was_added(bench):
    log_in(bench)
    window = bench.ankiweb_dialog(NOTES)
    window.chooser.new_choice.setChecked(True)
    window.chooser.new_deck.setText('Anglais::Dune')

    click(window, 'Envoyer')

    assert bench.ankiweb.calls[-1] == ('export', ACCOUNT, False, False, 'Anglais::Dune')
    assert [fields[0] for fields in bench.ankiweb.packages[0].notes] == ['stench', 'billow']
    assert bench.ankiweb.packages[0].cards == 4
    assert window.progress.text() == ('2 nouvelle(s) note(s) ajoutée(s) au deck « Anglais::Dune » sur AnkiWeb. '
                                      'Synchronisez AnkiDroid pour les recevoir.')
    assert (bench.settings['deck_name'], bench.settings['reverse']) == ('Anglais::Dune', True)
    assert window.chooser.existing_choice.isChecked() and window.chooser.deck_name() == 'Anglais::Dune'


def test_it_sends_the_recordings_and_replaces_the_cards_when_asked(bench, tmp_path):
    log_in(bench)
    bench.audio_sources['wiktionary'] = FakeAudio(tmp_path / 'audio', {'stench'})
    bench.ankiweb.outcome = {'added': 0, 'replaced': 2, 'recreated': 1, 'unchanged': 3}
    window = bench.ankiweb_dialog(NOTES, audio='wiktionary')
    window.replace.setChecked(True)

    click(window, 'Envoyer')

    assert bench.ankiweb.calls[-1] == ('export', ACCOUNT, True, True, 'Kindle vocabulary')
    assert bench.ankiweb.packages[0].media == ['kindle-en-stench.ogg']
    assert window.progress.text() == (
        '0 nouvelle(s) note(s) ajoutée(s) au deck « Kindle vocabulary » sur AnkiWeb. '
        '2 carte(s) déjà présente(s) remplacée(s) par la nouvelle version. '
        "Dont 1 d'un ancien type de note, recréée(s) sans leur historique. "
        '3 déjà présente(s), laissée(s) telle(s) quelle(s) : cochez « Remplacer les cartes déjà présentes » pour les mettre à jour. '
        'Synchronisez AnkiDroid pour les recevoir.'
    )


def test_it_does_not_ask_to_sync_when_nothing_changed_and_reports_failures(bench):
    log_in(bench)
    bench.ankiweb.outcome = {'added': 0, 'replaced': 0, 'recreated': 0, 'unchanged': 2}
    window = bench.ankiweb_dialog(NOTES)

    click(window, 'Envoyer')

    assert window.progress.text() == (
        '0 nouvelle(s) note(s) ajoutée(s) au deck « Kindle vocabulary » sur AnkiWeb. '
        '2 déjà présente(s), laissée(s) telle(s) quelle(s) : cochez « Remplacer les cartes déjà présentes » pour les mettre à jour.'
    )

    bench.ankiweb.error = AnkiWebError('AnkiWeb demande une synchronisation complète, qui écraserait un côté.')
    click(window, 'Envoyer')

    assert window.progress.text() == 'Échec : AnkiWeb demande une synchronisation complète, qui écraserait un côté.'


def test_an_idle_send_window_closes(bench):
    window, closed = bench.phone_dialog(NOTES), []
    window.rejected.connect(lambda: closed.append(True))

    click(window, 'Fermer')

    assert closed == [True]


def test_a_pronunciation_source_that_cannot_be_built_makes_the_send_fail_with_a_message(bench):
    bench.settings['wikimedia_contact'] = None
    window = bench.phone_dialog(NOTES, audio='wiktionary')

    click(window, 'Envoyer')

    assert window.progress.text() == "Échec : Erreur inattendue : 'NoneType' object has no attribute 'strip'"
    assert bench.phone.received == []

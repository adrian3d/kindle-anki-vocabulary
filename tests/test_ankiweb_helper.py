import io
import json
import sys
from types import SimpleNamespace

from calibre_plugins.kindle_vocab_anki import ankiweb_helper as helper
from calibre_plugins.kindle_vocab_anki import apkg
from calibre_plugins.kindle_vocab_anki.notes import Note

AUTH_MESSAGE = 'AnkiWeb a refusé les identifiants. Reconnectez-vous.'


def run(request, monkeypatch, capsys):
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps(request)))
    monkeypatch.setattr(sys, 'path', list(sys.path))
    helper.main()
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()], sys.path[0]


def test_it_answers_one_json_line_per_step_then_the_result(monkeypatch, capsys):
    def decks(request):
        helper.emit(step='Récupération de la collection AnkiWeb…')
        return {'decks': ['Défaut'], 'endpoint': request['endpoint']}

    monkeypatch.setattr(helper, 'ACTIONS', {'decks': decks})

    lines, first_path = run({'action': 'decks', 'endpoint': 'https://sync.example/', 'libraries': '/data/ankiweb/libs'},
                            monkeypatch, capsys)

    assert lines == [
        {'step': 'Récupération de la collection AnkiWeb…'},
        {'ok': True, 'decks': ['Défaut'], 'endpoint': 'https://sync.example/'},
    ]
    assert first_path == '/data/ankiweb/libs'


def test_it_answers_with_the_error_instead_of_crashing(monkeypatch, capsys):
    def failing(request):
        raise RuntimeError('collection verrouillée')

    monkeypatch.setattr(helper, 'ACTIONS', {'export': failing})

    assert run({'action': 'export'}, monkeypatch, capsys)[0] == [{'ok': False, 'error': 'collection verrouillée'}]
    assert run({'action': 'inconnue'}, monkeypatch, capsys)[0] == [{'ok': False, 'error': "'inconnue'"}]


def test_it_recognizes_refused_credentials_whatever_their_form():
    class SyncAuthError(Exception):
        pass

    by_kind = RuntimeError('invalid')
    by_kind.kind = SimpleNamespace(name='AUTH_FAILED')

    assert helper.describe(by_kind) == AUTH_MESSAGE
    assert helper.describe(SyncAuthError('')) == AUTH_MESSAGE
    assert helper.describe(RuntimeError('Authentication failed')) == AUTH_MESSAGE
    assert helper.describe(RuntimeError('disque plein')) == 'disque plein'
    assert helper.describe(ValueError()) == 'ValueError'


def test_it_logs_in_with_a_collection_of_its_own(tmp_path):
    path = helper.scratch_collection({'collection': str(tmp_path / 'mirror' / 'collection.anki2')})

    assert path == str(tmp_path / 'mirror' / 'collection.anki2.login')
    assert (tmp_path / 'mirror').is_dir()


def test_it_finds_the_notes_of_an_older_type_that_a_package_would_conflict_with(tmp_path):
    package, empty = tmp_path / 'deck.apkg', tmp_path / 'vide.apkg'
    apkg.write_apkg(package, 'Deck', [Note('en:stench', 'stench', 'puanteur'), Note('en:billow', 'billow', 'onduler')])
    apkg.write_apkg(empty, 'Deck', [])
    queries = []
    collection = SimpleNamespace(db=SimpleNamespace(list=lambda sql, *args: queries.append((sql, args)) or [7]))

    guids, notetype = helper.package_notes(package)

    assert (len(guids), notetype) == (2, apkg.MODEL_ID)
    assert helper.package_notes(empty) == ([], 0)
    assert helper.older_notes(collection, package) == [7]
    assert queries == [('SELECT id FROM notes WHERE guid IN (?,?) AND mid != ?', (*guids, apkg.MODEL_ID))]
    assert helper.older_notes(collection, empty) == [] and len(queries) == 1


def test_it_lists_the_decks_without_minding_the_case():
    decks = [SimpleNamespace(name=name) for name in ('english', 'Default', 'Anglais::Dune')]
    collection = SimpleNamespace(decks=SimpleNamespace(all_names_and_ids=lambda: decks))

    assert helper.deck_names(collection) == ['Anglais::Dune', 'Default', 'english']


def test_a_full_sync_closes_the_collection_and_opens_it_again():
    calls = []
    collection = SimpleNamespace(
        close_for_full_sync=lambda: calls.append('close'),
        full_upload_or_download=lambda **options: calls.append(options),
        reopen=lambda **options: calls.append(options),
    )

    helper.full_sync(collection, 'auth', upload=True)

    assert calls == ['close', {'auth': 'auth', 'server_usn': None, 'upload': True}, {'after_full_sync': True}]


def test_it_waits_for_the_media_to_be_synced(monkeypatch):
    statuses, calls = [True, True, False], []
    collection = SimpleNamespace(
        sync_media=lambda auth: calls.append(('sync', auth)),
        media_sync_status=lambda: SimpleNamespace(active=statuses.pop(0)),
    )
    monkeypatch.setattr(helper.time, 'sleep', lambda seconds: calls.append(('sleep', seconds)))

    helper.sync_media(collection, 'auth')

    assert calls == [('sync', 'auth'), ('sleep', 0.5), ('sleep', 0.5)]
    assert helper.N_('Ajout des cartes…') == 'Ajout des cartes…'

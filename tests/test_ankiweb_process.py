import io
import os
import platform
import sys
import zipfile
from pathlib import Path

import pytest

from calibre_plugins.kindle_vocab_anki import ankiweb, i18n
from calibre_plugins.kindle_vocab_anki.ankiweb import AnkiLibraries, AnkiWeb, AnkiWebError

ECHO = '''
import json, sys
request = json.loads(sys.stdin.read())
print('une ligne de journal qui se glisse dans la sortie')
print(json.dumps(['ni', 'réponse', 'ni', 'étape']))
print(json.dumps({'step': 'Ajout des cartes…'}), flush=True)
print(json.dumps({'ok': True, 'request': request}))
'''
REFUSED = '''
import json
print(json.dumps({'ok': False, 'error': 'AnkiWeb a refusé les identifiants. Reconnectez-vous.'}))
'''
CRASH = '''
import sys
sys.stderr.write('Traceback\\nModuleNotFoundError: No module named anki')
sys.exit(3)
'''


def make_client(directory, helper, interpreter=(sys.executable, '-I')):
    libraries = AnkiLibraries(directory / 'ankiweb' / 'libs')
    os.makedirs(libraries.path)
    Path(libraries.marker).write_text(ankiweb.RELEASE, encoding='utf-8')
    return AnkiWeb(directory / 'ankiweb', libraries, helper, list(interpreter))


def test_it_hands_the_request_to_the_helper_and_relays_its_steps(tmp_path):
    client, steps = make_client(tmp_path, ECHO), []
    package = str(tmp_path / 'deck.apkg')
    account = {'hkey': 'HKEY', 'endpoint': 'https://sync.example/'}
    common = {'collection': str(tmp_path / 'ankiweb' / 'mirror' / 'collection.anki2'), 'libraries': str(tmp_path / 'ankiweb' / 'libs')}

    exported = client.export(account, package, steps.append, media=True, replace=True, deck='Anglais')

    assert steps == ['Ajout des cartes…']
    assert exported['request'] == {**common, **account, 'action': 'export', 'package': package, 'media': True,
                                   'replace': True, 'deck': 'Anglais'}
    assert client.list_decks(account)['request'] == {**common, **account, 'action': 'decks'}
    assert client.login('lecteur@example.org', 'secret')['request'] == {
        **common, 'action': 'login', 'username': 'lecteur@example.org', 'password': 'secret', 'endpoint': ''}
    assert (tmp_path / 'ankiweb' / 'helper.py').read_text(encoding='utf-8') == ECHO


def test_it_translates_the_steps_and_errors_of_the_helper(tmp_path):
    i18n.set_language('en')
    try:
        steps = []
        make_client(tmp_path / 'a', ECHO).list_decks({'hkey': 'HKEY', 'endpoint': ''}, steps.append)

        assert steps == ['Adding the cards…']
        with pytest.raises(AnkiWebError, match='AnkiWeb rejected the credentials. Please log in again.'):
            make_client(tmp_path / 'b', REFUSED).login('lecteur@example.org', 'faux')
    finally:
        i18n.set_language('fr')


def test_it_reports_a_helper_that_stops_without_answering_or_cannot_start(tmp_path):
    with pytest.raises(AnkiWebError, match="arrêtée sans réponse : Traceback\nModuleNotFoundError: No module named anki"):
        make_client(tmp_path / 'a', CRASH).login('lecteur@example.org', 'secret')
    with pytest.raises(AnkiWebError, match='Lancement de la synchronisation impossible'):
        make_client(tmp_path / 'b', ECHO, [str(tmp_path / 'calibre-debug-absent')]).login('lecteur@example.org', 'secret')


def test_it_needs_the_libraries_of_the_current_release(tmp_path):
    client = make_client(tmp_path, ECHO)
    Path(client.libraries.marker).write_text('une ancienne version', encoding='utf-8')

    assert not client.libraries.is_installed()
    with pytest.raises(AnkiWebError, match='pas installées'):
        client.login('lecteur@example.org', 'secret')
    assert not (tmp_path / 'ankiweb' / 'helper.py').exists()


def test_forgetting_the_account_deletes_the_local_copy_of_the_collection(tmp_path):
    client = make_client(tmp_path, ECHO)
    os.makedirs(os.path.dirname(client.collection))
    Path(client.collection).write_text('collection')

    client.forget()
    client.forget()

    assert not (tmp_path / 'ankiweb' / 'mirror').exists()
    assert client.libraries.is_installed()


@pytest.mark.parametrize('system, machine, tag', [
    ('linux', 'x86_64', 'manylinux_2_35_x86_64'), ('linux', 'aarch64', 'manylinux_2_35_aarch64'),
    ('darwin', 'arm64', 'macosx_12_0_arm64'), ('darwin', 'x86_64', 'macosx_12_0_x86_64'),
    ('win32', 'AMD64', 'win_amd64'), ('win32', 'ARM64', 'win_arm64'),
])
def test_it_picks_the_anki_library_built_for_the_system(monkeypatch, system, machine, tag):
    monkeypatch.setattr(sys, 'platform', system)
    monkeypatch.setattr(platform, 'machine', lambda: machine)

    assert ankiweb.platform_tag() == tag
    assert f'anki-26.9.4-cp310-abi3-{tag}.whl' in ankiweb.SHA256


def test_it_explains_a_library_missing_for_the_system_or_damaged(tmp_path, fake_server):
    fake_server.queue(200, {'urls': [{'filename': 'anki-26.09.4.tar.gz', 'url': f'{fake_server.url}/files/source'}]})
    with pytest.raises(AnkiWebError, match='Aucune version de « anki » pour ce système'):
        AnkiLibraries(tmp_path / 'a', fake_server.url, {}).install()

    wheel = f'anki-26.09.4-{ankiweb.platform_tag()}.whl'
    fake_server.queue(200, {'urls': [{'filename': wheel, 'url': f'{fake_server.url}/files/{wheel}'}]})
    fake_server.queue(200, b'pas une archive')
    libraries = AnkiLibraries(tmp_path / 'b', fake_server.url, {wheel: ankiweb.hashlib.sha256(b'pas une archive').hexdigest()})
    with pytest.raises(AnkiWebError, match='Installation des bibliothèques Anki impossible'):
        libraries.install()
    assert not libraries.is_installed() and not os.path.exists(libraries.path + '.partial')


def test_a_new_installation_replaces_the_previous_libraries(tmp_path, fake_server):
    def wheel(module):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            archive.writestr(f'{module}/__init__.py', '')
        return buffer.getvalue()

    digests = {}
    for name, version in (ankiweb.ANKI, *ankiweb.PURE_PACKAGES):
        filename = f'{name}-{version}-{ankiweb.platform_tag() if (name, version) == ankiweb.ANKI else "none-any"}.whl'
        digests[filename] = ankiweb.hashlib.sha256(wheel(name)).hexdigest()
        fake_server.queue(200, {'urls': [{'filename': filename, 'url': f'{fake_server.url}/files/{filename}'}]})
        fake_server.queue(200, wheel(name))
    libraries = AnkiLibraries(tmp_path / 'libs', fake_server.url, digests)
    os.makedirs(os.path.join(libraries.path, 'ancienne'))

    libraries.install()

    assert libraries.is_installed()
    assert sorted(os.listdir(libraries.path)) == sorted(['.release', 'anki', *(name for name, version in ankiweb.PURE_PACKAGES)])


def test_it_installs_the_libraries_only_when_they_are_missing(tmp_path):
    class Libraries:
        def __init__(self, installed):
            self.installed, self.installs = installed, []

        def is_installed(self):
            return self.installed

        def install(self, on_step):
            self.installs.append(on_step)
            self.installed = True

    missing, present, steps = Libraries(False), Libraries(True), []

    AnkiWeb(tmp_path, missing, ECHO, [sys.executable]).ensure_libraries(steps.append)
    AnkiWeb(tmp_path, present, ECHO, [sys.executable]).ensure_libraries(steps.append)

    assert missing.installs == [steps.append] and present.installs == []

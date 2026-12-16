import pytest

from calibre_plugins.kindle_vocab_anki import kindle


def make_kindle(root):
    (root / 'documents').mkdir(parents=True)
    (root / 'documents' / 'My Clippings.txt').write_text('')
    return root


@pytest.fixture
def volumes(monkeypatch):
    mounted = {}
    monkeypatch.setattr(kindle.getpass, 'getuser', lambda: 'lectrice')
    monkeypatch.setattr(kindle.glob, 'glob', lambda pattern: mounted.get(pattern, []))
    return mounted


def test_it_finds_the_files_on_the_connected_kindle_first(tmp_path, volumes):
    connected, mounted = make_kindle(tmp_path / 'connected'), make_kindle(tmp_path / 'mounted')
    volumes['/run/media/lectrice/*'] = [str(mounted)]

    assert kindle.find_file(kindle.CLIPPINGS, str(connected)) == str(connected / 'documents' / 'My Clippings.txt')
    assert kindle.find_file(kindle.VOCAB_DB, str(connected)) == ''


def test_it_looks_at_the_mounted_volumes_of_each_system(tmp_path, volumes):
    device = make_kindle(tmp_path / 'Kindle')

    assert kindle.find_file(kindle.CLIPPINGS) == ''

    for pattern in ('/run/media/lectrice/*', '/media/lectrice/*', '/Volumes/*'):
        volumes.clear()
        volumes[pattern] = [str(tmp_path / 'Autre'), str(device)]
        assert kindle.find_file(kindle.CLIPPINGS) == str(device / 'documents' / 'My Clippings.txt')
        assert kindle.find_file(kindle.CLIPPINGS, str(tmp_path / 'débranchée')) == str(device / 'documents' / 'My Clippings.txt')

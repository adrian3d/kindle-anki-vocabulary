import json
import os
import sqlite3
import zipfile

import pytest

from calibre_plugins.kindle_vocab_anki.audio import AudioSource
from calibre_plugins.kindle_vocab_anki.notes import Note
from calibre_plugins.kindle_vocab_anki.packaging import Package

NOTES = [
    Note('en:stench', 'stench', 'puanteur', lang='en'),
    Note('en:billowing', 'billow', 'onduler', lang='en'),
    Note('passage:1', 'La peur tue.', '', passage=True, lang='fr'),
]


class Recordings(AudioSource):
    label = 'Studio'

    def __init__(self, directory, recorded):
        super().__init__(directory)
        self.recorded, self.asked = recorded, []

    def fetch(self, word, lang):
        self.asked.append((word, lang))
        if word not in self.recorded:
            return ''
        os.makedirs(self.directory, exist_ok=True)
        with open(self.path(f'{word}.ogg'), 'wb') as recording:
            recording.write(b'OggS')
        return f'{word}.ogg'


def read(path, tmp_path):
    with zipfile.ZipFile(path) as package:
        package.extract('collection.anki2', tmp_path)
        media = sorted(json.loads(package.read('media')).values())
    conn = sqlite3.connect(tmp_path / 'collection.anki2')
    audio = [fields.split('\x1f')[-1] for (fields,) in conn.execute('SELECT flds FROM notes ORDER BY id')]
    cards = conn.execute('SELECT COUNT(*) FROM cards').fetchone()[0]
    conn.close()
    return audio, cards, media


def test_a_package_without_audio_source_stays_silent(tmp_path):
    steps = []

    has_media = Package('Anglais', NOTES, reverse=False).write(tmp_path / 'deck.apkg', steps.append)

    assert has_media is False and steps == []
    assert read(tmp_path / 'deck.apkg', tmp_path) == (['', '', ''], 3, [])


def test_a_package_takes_the_recordings_of_its_audio_source_and_speech_synthesis_otherwise(tmp_path):
    source, steps = Recordings(tmp_path / 'audio', {'stench'}), []

    has_media = Package('Anglais', NOTES, True, source).write(tmp_path / 'deck.apkg', steps.append)

    assert has_media is True
    assert sorted(source.asked) == [('billow', 'en'), ('stench', 'en')]
    assert steps == ['Prononciations Studio : 1/2…', 'Prononciations Studio : 2/2…']
    assert read(tmp_path / 'deck.apkg', tmp_path) == (
        ['[sound:stench.ogg]', '[anki:tts lang=en_US]billow[/anki:tts]', ''], 6, ['stench.ogg'])


def test_a_package_reports_no_media_when_its_source_has_no_recording(tmp_path):
    source = Recordings(tmp_path / 'audio', set())

    assert Package('Anglais', NOTES, True, source).write(tmp_path / 'deck.apkg', lambda step: None) is False
    assert read(tmp_path / 'deck.apkg', tmp_path)[2] == []


def test_a_temporary_package_only_lives_while_it_is_used(tmp_path):
    seen = []

    def use(path, has_media):
        seen.append((path, has_media, os.path.exists(path), zipfile.is_zipfile(path)))
        return 'envoyé'

    def fail(path, has_media):
        seen.append((path, has_media, os.path.exists(path), True))
        raise RuntimeError('téléphone débranché')

    package = Package('Anglais', NOTES, True, Recordings(tmp_path / 'audio', {'stench'}))

    assert package.write_temporary(lambda step: None, use) == 'envoyé'
    with pytest.raises(RuntimeError, match='débranché'):
        package.write_temporary(lambda step: None, fail)
    assert [(has_media, existed, valid) for path, has_media, existed, valid in seen] == [(True, True, True)] * 2
    assert not any(os.path.exists(path) for path, *rest in seen)

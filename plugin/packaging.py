import os
import tempfile
from dataclasses import dataclass, replace

from calibre_plugins.kindle_vocab_anki import apkg
from calibre_plugins.kindle_vocab_anki.audio import AudioSource
from calibre_plugins.kindle_vocab_anki.i18n import _


@dataclass(frozen=True)
class Package:
    deck: str
    notes: list
    reverse: bool
    audio_source: AudioSource | None = None

    def write(self, path, on_step):
        if self.audio_source is None:
            apkg.write_apkg(path, self.deck, [replace(note, lang='', audio='') for note in self.notes], self.reverse)
            return False
        files = self.audio_source.fetch_all(
            ((note.word, note.lang) for note in self.notes if not note.passage),
            lambda done, total: on_step(_('Prononciations {source} : {done}/{total}…').format(
                source=self.audio_source.label, done=done, total=total)),
        )
        notes = [replace(note, audio=files.get((note.word, note.lang), '')) for note in self.notes]
        apkg.write_apkg(path, self.deck, notes, self.reverse, media_dir=self.audio_source.directory)
        return any(note.audio for note in notes)

    def write_temporary(self, on_step, use):
        handle, path = tempfile.mkstemp(suffix='.apkg')
        os.close(handle)
        try:
            has_media = self.write(path, on_step)
            return use(path, has_media)
        finally:
            os.remove(path)

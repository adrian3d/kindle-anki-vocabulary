import json
import os
import sqlite3
import sys
import tempfile
import time
import zipfile
from contextlib import closing
from types import SimpleNamespace

from qt.core import QApplication, QDialog, QLabel, QProgressDialog, QPushButton, Qt, QThread

from calibre_plugins.kindle_vocab_anki import audio, config, i18n, phone
from calibre_plugins.kindle_vocab_anki.errors import AnkiWebError
from calibre_plugins.kindle_vocab_anki.llm import Llm
from calibre_plugins.kindle_vocab_anki.services import Services
from calibre_plugins.kindle_vocab_anki.translators import Translator
from calibre_plugins.kindle_vocab_anki.ui.cards_dialog import CardsDialog
from calibre_plugins.kindle_vocab_anki.ui.config_widget import ConfigWidget
from calibre_plugins.kindle_vocab_anki.ui.export_bar import ExportBar
from calibre_plugins.kindle_vocab_anki.ui.highlights_tab import HighlightsTab
from calibre_plugins.kindle_vocab_anki.ui.main_dialog import MainDialog
from calibre_plugins.kindle_vocab_anki.ui.send_dialogs import AnkiWebDialog, DeckChooser, PhoneDialog
from calibre_plugins.kindle_vocab_anki.ui.vocab_tab import VocabTab

CHECKED, UNCHECKED = Qt.CheckState.Checked, Qt.CheckState.Unchecked


def column(table, header):
    return [table.horizontalHeaderItem(index).text() for index in range(table.columnCount())].index(header)


def rows(table, *headers):
    columns = [column(table, header) for header in headers]
    return [tuple(table.item(row, index).text() for index in columns) for row in range(table.rowCount())]


def cell(table, row, header):
    return table.item(row, column(table, header))


def row_of(table, header, text):
    return next(row for row in range(table.rowCount()) if cell(table, row, header).text() == text)


def checks(table):
    return [table.item(row, 0).checkState() == CHECKED for row in range(table.rowCount())]


def set_checked(table, row, checked):
    table.item(row, 0).setCheckState(CHECKED if checked else UNCHECKED)


def choices(combo):
    return [combo.itemText(index) for index in range(combo.count())]


def choose(combo, data):
    index = combo.findData(data)
    assert index >= 0, f'{data!r} absent de {choices(combo)}'
    combo.setCurrentIndex(index)


def click(widget, text):
    next(button for button in widget.findChildren(QPushButton) if button.text() == text).click()


def labels(widget):
    return [label.text() for label in widget.findChildren(QLabel)]


def read_package(path):
    with zipfile.ZipFile(path) as package, tempfile.TemporaryDirectory() as directory:
        package.extract('collection.anki2', directory)
        media = json.loads(package.read('media'))
        with closing(sqlite3.connect(os.path.join(directory, 'collection.anki2'))) as conn:
            decks = sorted(deck['name'] for deck in json.loads(conn.execute('SELECT decks FROM col').fetchone()[0]).values())
            notes = [fields.split('\x1f') for (fields,) in conn.execute('SELECT flds FROM notes ORDER BY id')]
            cards = conn.execute('SELECT COUNT(*) FROM cards').fetchone()[0]
    return SimpleNamespace(decks=decks, notes=notes, cards=cards, media=sorted(media.values()))


def write_vocab_db(path, count):
    conn = sqlite3.connect(path)
    conn.executescript(
        '''CREATE TABLE WORDS (id TEXT PRIMARY KEY, word TEXT, stem TEXT, lang TEXT, category INTEGER, timestamp INTEGER, profileid TEXT);
           CREATE TABLE LOOKUPS (id TEXT PRIMARY KEY, word_key TEXT, book_key TEXT, dict_key TEXT, pos TEXT, usage TEXT, timestamp INTEGER);
           CREATE TABLE BOOK_INFO (id TEXT PRIMARY KEY, asin TEXT, guid TEXT, lang TEXT, title TEXT, authors TEXT);
           INSERT INTO BOOK_INFO VALUES ('dune', 'A1', 'g1', 'en', 'Dune', 'Frank Herbert');'''
    )
    words = [f'word{index:03d}' for index in range(count)]
    conn.executemany("INSERT INTO WORDS VALUES (?, ?, ?, 'en', 0, 0, '')", [(f'en:{word}', word, word) for word in words])
    conn.executemany("INSERT INTO LOOKUPS VALUES (?, ?, 'dune', '', '', ?, ?)",
                     [(f'l{index}', f'en:{word}', f'A sentence with {word}.', 1_700_000_000_000 + index)
                      for index, word in enumerate(words)])
    conn.commit()
    conn.close()
    return path


class FakeTranslator(Translator):
    label = 'Faux'
    cache_id = 'fake'
    batch_size = 10

    def __init__(self, translations=None, failures=None, on_translate=None):
        self.translations, self.failures = dict(translations or {}), dict(failures or {})
        self.on_translate, self.calls = on_translate, []

    def translate(self, items, source, target):
        self.calls.append((source, target, [item.stem for item in items]))
        if self.on_translate:
            self.on_translate()
        if source in self.failures:
            raise self.failures[source]
        return {item.key: self.translations[item.stem] for item in items if item.stem in self.translations}


class FakeLlm(Llm):
    label = 'Faux'
    extraction_batch_size = 10

    def __init__(self, cards=None, error=None, cache_id='fake-llm'):
        self.cards, self.error, self.cache_id, self.calls = dict(cards or {}), error, cache_id, []

    def complete_json(self, system, user, schema, effort=None):
        passages = json.loads(user)
        self.calls.append([entry['passage'] for entry in passages])
        if self.error:
            raise self.error
        return {'cards': [
            {'passage_id': entry['id'], 'language': 'en', 'note': '', **card}
            for entry in passages for card in self.cards.get(entry['passage'], [])
        ]}


class FakeAudio(audio.AudioSource):
    label = 'Wiktionary'

    def __init__(self, directory, recorded=(), error=None):
        super().__init__(directory)
        self.recorded, self.error, self.asked = set(recorded), error, []

    def fetch(self, word, lang):
        self.asked.append((word, lang))
        if self.error:
            raise self.error
        if word not in self.recorded:
            return ''
        os.makedirs(self.directory, exist_ok=True)
        filename = f'kindle-{lang}-{word}.ogg'
        with open(self.path(filename), 'wb') as recording:
            recording.write(b'OggS-' + word.encode('utf-8'))
        return filename


class FakePhone:
    serial = 'SERIAL'

    def __init__(self, decks=('Default', 'Anglais'), outcome=phone.IMPORTED, error=None):
        self.decks, self.outcome, self.error, self.received = list(decks), outcome, error, []

    def list_decks(self):
        return list(self.decks)

    def send_package(self, path, on_step=lambda message: None):
        on_step('Copie du paquet sur le téléphone…')
        if self.error:
            raise self.error
        self.received.append(read_package(path))
        return self.outcome


class FakeAnkiWeb:
    def __init__(self):
        self.installed, self.decks, self.calls, self.packages = True, ['Default', 'Anglais'], [], []
        self.outcome = {'added': 2, 'replaced': 0, 'recreated': 0, 'unchanged': 0}
        self.error = None

    def ensure_libraries(self, on_step=lambda message: None):
        if self.installed:
            return
        on_step('Téléchargement des bibliothèques Anki (1/8)…')
        self.calls.append(('install',))
        self.installed = True

    def login(self, username, password, endpoint=''):
        self.calls.append(('login', username, password, endpoint))
        if password != 'secret':
            raise AnkiWebError('AnkiWeb a refusé les identifiants. Reconnectez-vous.')
        return {'ok': True, 'hkey': 'HKEY', 'endpoint': 'https://sync.example/'}

    def list_decks(self, account, on_step=lambda message: None):
        on_step('Récupération de la collection AnkiWeb…')
        self.calls.append(('decks', dict(account)))
        if self.error:
            raise self.error
        return {'ok': True, 'decks': list(self.decks), 'endpoint': account['endpoint'] or 'https://sync.example/'}

    def export(self, account, package, on_step=lambda message: None, media=False, replace=False, deck=''):
        on_step('Ajout des cartes…')
        self.calls.append(('export', dict(account), media, replace, deck))
        if self.error:
            raise self.error
        self.packages.append(read_package(package))
        return {'ok': True, **self.outcome, 'endpoint': account['endpoint'], 'decks': sorted({*self.decks, deck})}

    def forget(self):
        self.calls.append(('forget',))


class BenchServices(Services):
    def __init__(self, settings, data_dir, bench):
        super().__init__(settings, data_dir)
        self.bench = bench

    def translator(self, key):
        return self.bench.translators.get(key) or super().translator(key)

    def llm(self, key):
        return self.bench.llms.get(key) or super().llm(key)

    def audio_source(self, key):
        return self.bench.audio_sources.get(key) or super().audio_source(key)

    def ankiweb(self):
        return self.bench.ankiweb

    def connect_phone(self):
        if self.bench.phone_error:
            raise self.bench.phone_error
        return self.bench.phone


class Workbench:
    def __init__(self, root, desk, monkeypatch):
        self.desk, self.background = desk, False
        self.settings = config.prefs
        self.settings.clear()
        self.translators, self.llms, self.audio_sources = {}, {}, {}
        self.ankiweb, self.phone, self.phone_error = FakeAnkiWeb(), FakePhone(), None
        self.steps, self.progress, self.widgets, self.threads = [], [], [], []

        monkeypatch.setattr(config, 'config_dir', str(root))
        self.services = BenchServices(self.settings, config.data_dir(), self)
        monkeypatch.setattr(QDialog, 'exec', lambda window: desk.opened.append(window) or 0)
        # Sans crochet, PyQt interrompt tout le processus dès qu'un slot lève une exception.
        self.slot_errors = []
        monkeypatch.setattr(sys, 'excepthook', lambda kind, error, traceback: self.slot_errors.append(error))
        self._record_progress(monkeypatch)
        self._run_workers_inline(monkeypatch)

    def _record_progress(self, monkeypatch):
        set_label, set_value = QProgressDialog.setLabelText, QProgressDialog.setValue
        monkeypatch.setattr(QProgressDialog, 'setLabelText', lambda window, text: (self.steps.append(text), set_label(window, text))[1])
        monkeypatch.setattr(QProgressDialog, 'setValue', lambda window, value: (self.progress.append(value), set_value(window, value))[1])

    def _run_workers_inline(self, monkeypatch):
        start = QThread.start

        def run(thread, *args):
            if not self.background:
                return thread.run()
            self.threads.append(thread)
            return start(thread, *args)

        monkeypatch.setattr(QThread, 'start', run)

    @property
    def cache(self):
        return self.services.cache

    def keep(self, widget):
        self.widgets.append(widget)
        return widget

    def vocab_tab(self, path=''):
        return self.keep(VocabTab(str(path), self.services))

    def highlights_tab(self, path=''):
        return self.keep(HighlightsTab(str(path), self.services))

    def cards_dialog(self, cards):
        return self.keep(CardsDialog(None, self.services, cards))

    def export_bar(self, collect_notes, **options):
        return self.keep(ExportBar(collect_notes, self.services, **options))

    def deck_chooser(self, existing_label):
        return self.keep(DeckChooser(existing_label, self.settings))

    def phone_dialog(self, notes, skipped=0, reverse_allowed=True, audio=''):
        return self.keep(PhoneDialog(None, self.services, notes, skipped, reverse_allowed, self._audio_source(audio)))

    def ankiweb_dialog(self, notes, skipped=0, reverse_allowed=True, audio=''):
        return self.keep(AnkiWebDialog(None, self.services, notes, skipped, reverse_allowed, self._audio_source(audio)))

    def _audio_source(self, key):
        return self.services.audio_source(key) if key else None

    def main_dialog(self, vocab_db='', clippings='', plugin=None):
        return self.keep(MainDialog(None, self.services, str(vocab_db), str(clippings), plugin))

    def config_widget(self):
        return self.keep(ConfigWidget(self.settings, config.apply_language))

    def plugin(self):
        return sys.modules['calibre_plugins.kindle_vocab_anki'].KindleVocabAnkiPlugin()

    def wait(self, condition, timeout=10):
        deadline = time.monotonic() + timeout
        while not condition():
            assert time.monotonic() < deadline, 'condition jamais remplie'
            QApplication.processEvents()
            time.sleep(0.01)

    def close(self):
        for thread in self.threads:
            thread.wait()
        QApplication.processEvents()
        for widget in self.widgets:
            widget.close()
            widget.deleteLater()
        QApplication.processEvents()
        i18n.set_language('fr')
        if self.slot_errors:
            raise self.slot_errors[0]

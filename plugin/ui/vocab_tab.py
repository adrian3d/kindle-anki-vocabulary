import sqlite3

from calibre.gui2 import error_dialog, info_dialog
from qt.core import QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, Qt, QVBoxLayout, QWidget

from calibre_plugins.kindle_vocab_anki import vocab
from calibre_plugins.kindle_vocab_anki.errors import TranslationError
from calibre_plugins.kindle_vocab_anki.glossary import Glossary
from calibre_plugins.kindle_vocab_anki.i18n import N_, _
from calibre_plugins.kindle_vocab_anki.languages import localized_languages, localized_name
from calibre_plugins.kindle_vocab_anki.translators import TranslationRun
from calibre_plugins.kindle_vocab_anki.ui.export_bar import ExportBar
from calibre_plugins.kindle_vocab_anki.ui.widgets import (
    KEY_ROLE, READ_ONLY, DateRange, RowChecker, SourceRow, accepts_cost, busy_cursor, fill_combo, make_cell,
    make_check_buttons, make_check_cell, make_choice, make_progress, make_table,
)
from calibre_plugins.kindle_vocab_anki.ui.workers import Worker

COL_CHECK, COL_WORD, COL_STEM, COL_TRANSLATION, COL_DATE, COL_BOOK, COL_USAGE = range(7)
VOCAB_COLUMNS = ('', N_('Mot'), N_('Forme de base'), N_('Traduction'), N_('Ajouté le'), N_('Livre'), N_('Phrase'))


class VocabTab(QWidget):
    def __init__(self, path, services):
        super().__init__()
        self.services, self.settings, self.glossary = services, services.settings, Glossary(services.cache)
        self.conn, self.filling, self.worker = None, False, None

        self.source = SourceRow('vocab.db', 'kindle-vocab-anki-db', (_('Base de vocabulaire Kindle'), ['db']), path)
        self.source.changed.connect(self.load)

        self.language, self.book, self.dates, self.search = QComboBox(), QComboBox(), DateRange(), QLineEdit()
        self.book.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.book.setMinimumContentsLength(30)
        self.search.setPlaceholderText(_('Rechercher un mot'))
        self.search.setClearButtonEnabled(True)
        self.language.currentIndexChanged.connect(self.on_language_changed)
        self.book.currentIndexChanged.connect(self.refresh)
        self.dates.changed.connect(self.refresh)
        self.search.textChanged.connect(self.refresh)

        filters = QHBoxLayout()
        for widget, stretch in ((self.language, 0), (self.book, 1), (self.dates, 0), (self.search, 1)):
            filters.addWidget(widget, stretch)

        self.table = make_table(VOCAB_COLUMNS, COL_USAGE)
        self.table.setColumnWidth(COL_TRANSLATION, 240)
        self.table.setColumnWidth(COL_BOOK, 160)
        self.table.itemChanged.connect(self.on_item_changed)
        self.row_checker = RowChecker(self.table, COL_CHECK, lambda: self.filling, self.update_count)

        self.count = QLabel('')
        selection = QHBoxLayout()
        for button in make_check_buttons(self.row_checker):
            selection.addWidget(button)
        selection.addWidget(self.count, 1)

        self.target = make_choice(((code, name) for name, code in localized_languages()), self.settings['target_lang'])
        self.provider = make_choice(
            ((provider.key, _(provider.label)) for provider in services.translators.values()), self.settings['provider'])
        self.target.currentIndexChanged.connect(self.on_target_changed)
        self.provider.currentIndexChanged.connect(self.apply_cached_translations)
        self.replace = QCheckBox(_('Remplacer les traductions existantes'))
        translate = QPushButton(_('Traduire les mots cochés'))
        translate.clicked.connect(self.translate)

        translation = QHBoxLayout()
        for widget in (QLabel(_('Traduire vers')), self.target, QLabel(_('avec')), self.provider, self.replace):
            translation.addWidget(widget)
        translation.addStretch(1)
        translation.addWidget(translate)

        self.export_bar = ExportBar(self.collect_notes, services)

        layout = QVBoxLayout(self)
        layout.addWidget(self.source)
        layout.addLayout(filters)
        layout.addWidget(self.table, 1)
        layout.addLayout(selection)
        layout.addLayout(translation)
        layout.addWidget(self.export_bar)

        if path:
            self.load(path)

    def load(self, path):
        try:
            with busy_cursor():
                conn = vocab.open_db(path)
                languages = vocab.list_languages(conn)
        except sqlite3.Error as error:
            error_dialog(self, _('Vocabulaire Kindle'), _('Impossible de lire {path} : {error}').format(path=path, error=error), show=True)
            return
        self.conn = conn
        self.settings['vocab_db'] = path
        fill_combo(self.language, _('Toutes les langues'),
                   [(lang, f'{localized_name(lang)} ({count})') for lang, count in languages])
        self.on_language_changed()

    def on_language_changed(self):
        if self.conn is None:
            return
        books = vocab.list_books(self.conn, self.language.currentData())
        fill_combo(self.book, _('Tous les livres'), [(title, f'{title} ({count})') for title, count in books])
        self.refresh()

    def refresh(self):
        if self.conn is None:
            return
        start, end = self.dates.bounds()
        words = vocab.list_words(self.conn, vocab.Filters(self.language.currentData(), self.book.currentData(), start, end))
        needle = self.search.text().strip().lower()
        if needle:
            words = [word for word in words if needle in word.word.lower() or needle in word.stem.lower()]
        if words:
            self.dates.set_span(min(word.added for word in words).date(), max(word.added for word in words).date())

        self.glossary.show(words)
        self.filling = True
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(words))
        for row, word in enumerate(words):
            self.table.setItem(row, COL_CHECK, make_check_cell(word.key))
            self.table.setItem(row, COL_WORD, make_cell(word.word))
            self.table.setItem(row, COL_STEM, make_cell(word.stem))
            self.table.setItem(row, COL_TRANSLATION, make_cell('', READ_ONLY | Qt.ItemFlag.ItemIsEditable))
            self.table.setItem(row, COL_DATE, make_cell(word.added.strftime('%Y-%m-%d')))
            self.table.setItem(row, COL_BOOK, make_cell(word.book))
            self.table.setItem(row, COL_USAGE, make_cell(word.usage))
        self.table.setSortingEnabled(True)
        self.table.resizeColumnToContents(COL_CHECK)
        self.filling = False
        self.apply_cached_translations()

    def on_target_changed(self):
        self.glossary.forget_translations()
        self.apply_cached_translations()

    def apply_cached_translations(self):
        self.glossary.fill_from_cache(self.services.translator(self.provider.currentData()), self.target.currentData())
        self.show_translations()

    def show_translations(self):
        self.filling = True
        for row in range(self.table.rowCount()):
            key = self.table.item(row, COL_CHECK).data(KEY_ROLE)
            self.table.item(row, COL_TRANSLATION).setText(self.glossary.translation(key))
        self.filling = False
        self.update_count()

    def on_item_changed(self, item):
        if self.filling:
            return
        if item.column() == COL_TRANSLATION:
            key = self.table.item(item.row(), COL_CHECK).data(KEY_ROLE)
            self.glossary.set_translation(key, item.text().strip())
        self.update_count()

    def checked_words(self):
        return [
            self.glossary.words[self.table.item(row, COL_CHECK).data(KEY_ROLE)]
            for row in range(self.table.rowCount())
            if self.table.item(row, COL_CHECK).checkState() == Qt.CheckState.Checked
        ]

    def update_count(self):
        checked = self.checked_words()
        self.count.setText(_('{checked} mot(s) coché(s) sur {total}, dont {translated} traduit(s)').format(
            checked=len(checked), total=len(self.glossary.words), translated=self.glossary.count_translated(checked)))

    def translate(self):
        target, provider = self.target.currentData(), self.provider.currentData()
        words = self.glossary.to_translate(self.checked_words(), target, self.replace.isChecked())
        if not words:
            info_dialog(self, _('Vocabulaire Kindle'), _('Aucun mot coché à traduire.'), show=True)
            return
        question = _('{count} mots vont être envoyés à {service}, un service payant. Continuer ?').format(
            count=len(words), service=self.provider.currentText())
        if not accepts_cost(self, _('Vocabulaire Kindle'), self.services.translators[provider], len(words), question):
            return

        progress = make_progress(self, _('Traduction en cours…'), len(words))
        run = TranslationRun(self.services.translator(provider), self.services.cache, target)
        self.worker = Worker(lambda feedback: run.translate(words, feedback.progress, feedback.step, feedback.cancelled),
                             (TranslationError,))
        self.worker.progress.connect(lambda done, _total: progress.setValue(done))
        self.worker.step.connect(progress.setLabelText)
        self.worker.done.connect(lambda _result, error: self.on_translated(progress, run.translated, error))
        progress.canceled.connect(self.worker.cancel)
        self.worker.start()

    def on_translated(self, progress, translated, error):
        progress.reset()
        self.glossary.record(translated)
        # Les lots réussis avant une erreur sont déjà en cache : on les récupère de là.
        self.apply_cached_translations()
        self.settings['target_lang'], self.settings['provider'] = self.target.currentData(), self.provider.currentData()
        if error:
            error_dialog(self, _('Vocabulaire Kindle'), error, show=True)

    def collect_notes(self):
        return self.glossary.notes(self.checked_words())

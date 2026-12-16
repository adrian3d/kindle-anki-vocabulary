from calibre.gui2 import choose_save_file, error_dialog, info_dialog
from qt.core import QApplication, QCheckBox, QComboBox, QGroupBox, QHBoxLayout, QLabel, QPushButton, Qt, QVBoxLayout, QWidget

from calibre_plugins.kindle_vocab_anki import clippings, flashcards
from calibre_plugins.kindle_vocab_anki.errors import TranslationError
from calibre_plugins.kindle_vocab_anki.i18n import N_, _
from calibre_plugins.kindle_vocab_anki.languages import language_name, localized_languages
from calibre_plugins.kindle_vocab_anki.notes import make_quote_note, make_tag
from calibre_plugins.kindle_vocab_anki.ui.cards_dialog import CardsDialog
from calibre_plugins.kindle_vocab_anki.ui.export_bar import ExportBar
from calibre_plugins.kindle_vocab_anki.ui.widgets import (
    KEY_ROLE, DateRange, RowChecker, SourceRow, accepts_cost, busy_cursor, fill_combo, make_cell, make_check_buttons,
    make_check_cell, make_choice, make_progress, make_table,
)
from calibre_plugins.kindle_vocab_anki.ui.workers import Worker

HIGHLIGHT_COLUMNS = ('', N_('Date'), N_('Livre'), N_('Référence'), N_('Texte'), N_('Note'))
HIGHLIGHT_CHECK, HIGHLIGHT_TEXT = 0, 4


class HighlightsTab(QWidget):
    def __init__(self, path, services):
        super().__init__()
        self.services, self.settings = services, services.settings
        self.passages, self.visible, self.worker, self.filling = [], [], None, False

        self.source = SourceRow('My Clippings.txt', 'kindle-vocab-anki-clippings', (_('Surlignages Kindle'), ['txt']), path)
        self.source.changed.connect(self.load)
        self.book, self.dates = QComboBox(), DateRange()
        self.book.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.book.setMinimumContentsLength(30)
        self.book.currentIndexChanged.connect(self.refresh)
        self.dates.changed.connect(self.refresh)
        filters = QHBoxLayout()
        filters.addWidget(self.book, 1)
        filters.addWidget(self.dates)

        self.table = make_table(HIGHLIGHT_COLUMNS, HIGHLIGHT_TEXT)
        self.table.setColumnWidth(2, 160)
        self.table.setColumnWidth(3, 190)
        self.table.setColumnWidth(5, 180)
        self.table.itemChanged.connect(lambda _item: self.update_count())
        self.row_checker = RowChecker(self.table, HIGHLIGHT_CHECK, lambda: self.filling, self.update_count)

        self.count = QLabel('')
        check_all, uncheck_all = make_check_buttons(self.row_checker)
        copy, export = QPushButton(_('Copier en Markdown')), QPushButton(_('Exporter en Markdown…'))
        copy.clicked.connect(self.copy)
        export.clicked.connect(self.export)
        actions = QHBoxLayout()
        for widget, stretch in ((check_all, 0), (uncheck_all, 0), (self.count, 1), (copy, 0), (export, 0)):
            actions.addWidget(widget, stretch)

        self.export_bar = ExportBar(self.collect_notes, services, reverse_allowed=False, audio_allowed=False)

        self.target = make_choice(((code, name) for name, code in localized_languages()), self.settings['target_lang'])
        self.provider = make_choice(
            ((provider.key, _(provider.label)) for provider in services.llms.values()), self.settings['extract_provider'])
        self.refresh_cards = QCheckBox(_('Réanalyser les passages déjà analysés'))
        extract = QPushButton(_('Extraire vocabulaire et tournures…'))
        extract.clicked.connect(self.extract)
        ai_row = QHBoxLayout()
        for widget in (QLabel(_('Flashcards par IA : ma langue')), self.target, QLabel(_('avec')), self.provider, self.refresh_cards):
            ai_row.addWidget(widget)
        ai_row.addStretch(1)
        ai_row.addWidget(extract)

        layout = QVBoxLayout(self)
        layout.addWidget(self.source)
        layout.addLayout(filters)
        layout.addWidget(self.table, 1)
        layout.addLayout(actions)
        layout.addLayout(ai_row)
        citations = QGroupBox(_('Cartes citation des passages cochés : le passage au recto, la référence et le livre au verso'))
        citations.setLayout(QVBoxLayout())
        citations.layout().addWidget(self.export_bar)
        layout.addWidget(citations)

        if path:
            self.load(path)

    def load(self, path):
        try:
            with busy_cursor():
                self.passages = clippings.read(path)
        except (OSError, UnicodeDecodeError) as error:
            error_dialog(self, _('Surlignages Kindle'), _('Impossible de lire {path} : {error}').format(path=path, error=error), show=True)
            return
        self.settings['clippings'] = path
        fill_combo(self.book, _('Tous les livres'),
                   [(title, f'{title} ({count})') for title, count in clippings.list_books(self.passages)])
        self.refresh()

    def refresh(self):
        start, end = self.dates.bounds()
        self.visible = clippings.filter_passages(self.passages, self.book.currentData(), start, end)
        if self.visible:
            self.dates.set_span(min(p.date for p in self.visible).date(), max(p.date for p in self.visible).date())

        self.filling = True
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(self.visible))
        for row, passage in enumerate(self.visible):
            self.table.setItem(row, HIGHLIGHT_CHECK, make_check_cell(row))
            cells = (passage.date.strftime('%Y-%m-%d'), passage.book, passage.reference,
                     passage.text or '', ' / '.join(passage.notes))
            for column, text in enumerate(cells, start=1):
                self.table.setItem(row, column, make_cell(text))
        self.table.setSortingEnabled(True)
        self.table.resizeColumnToContents(HIGHLIGHT_CHECK)
        self.filling = False
        self.update_count()

    def selected(self):
        checked = [
            self.table.item(row, HIGHLIGHT_CHECK).data(KEY_ROLE)
            for row in range(self.table.rowCount())
            if self.table.item(row, HIGHLIGHT_CHECK).checkState() == Qt.CheckState.Checked
        ]
        return [self.visible[index] for index in sorted(checked)]

    def update_count(self):
        if not self.filling:
            self.count.setText(_('{checked} passage(s) coché(s) sur {shown} affiché(s), {total} au total').format(
                checked=len(self.selected()), shown=len(self.visible), total=len(self.passages)))

    def collect_notes(self):
        selected = self.selected()
        notes = [make_quote_note(passage) for passage in selected if passage.text]
        return notes, len(selected) - len(notes)

    def extract(self):
        passages = [passage for passage in self.selected() if passage.text]
        provider, target = self.provider.currentData(), self.target.currentData()
        if not passages:
            error_dialog(self, _('Surlignages Kindle'), _('Aucun surlignage coché.'), show=True)
            return
        question = _('{count} passages vont être envoyés à {service}, un service payant. Continuer ?').format(
            count=len(passages), service=self.provider.currentText())
        if not accepts_cost(self, _('Surlignages Kindle'), self.services.llms[provider], len(passages), question):
            return

        progress = make_progress(self, _('Analyse des surlignages…'), len(passages))
        llm, cache, refresh = self.services.llm(provider), self.services.cache, self.refresh_cards.isChecked()
        self.worker = Worker(lambda feedback: flashcards.extract_flashcards(
            llm, passages, target, language_name(target), cache, feedback.progress, feedback.cancelled, refresh),
            (TranslationError,))

        def on_progress(done, total):
            progress.setValue(done)
            progress.setLabelText(_('Analyse des surlignages : {done}/{total} passage(s)…').format(done=done, total=total))

        self.worker.progress.connect(on_progress)
        self.worker.done.connect(lambda cards, error: self.on_extracted(progress, cards, error))
        progress.canceled.connect(self.worker.cancel)
        self.worker.start()

    def on_extracted(self, progress, cards, error):
        progress.reset()
        self.settings['target_lang'], self.settings['extract_provider'] = self.target.currentData(), self.provider.currentData()
        if error:
            error_dialog(self, _('Surlignages Kindle'), error, show=True)
            return
        if not cards:
            info_dialog(self, _('Surlignages Kindle'), _('Le modèle n\'a rien trouvé à mettre en carte dans ces passages.'), show=True)
            return
        CardsDialog(self, self.services, cards).exec()

    def copy(self):
        selected = self.selected()
        QApplication.clipboard().setText(clippings.to_markdown(selected))
        self.count.setText(_('{count} passage(s) copié(s) dans le presse-papiers').format(count=len(selected)))

    def export(self):
        selected = self.selected()
        if not selected:
            error_dialog(self, _('Surlignages Kindle'), _('Aucun surlignage coché.'), show=True)
            return
        name = make_tag(self.book.currentData() or 'surlignages-kindle') or 'surlignages-kindle'
        path = choose_save_file(self, 'kindle-vocab-anki-markdown', _('Exporter les surlignages'),
                                filters=[('Markdown', ['md'])], initial_filename=f'{name}.md')
        if not path:
            return
        try:
            with open(path, 'w', encoding='utf-8') as file:
                file.write(clippings.to_markdown(selected))
        except OSError as error:
            error_dialog(self, _('Surlignages Kindle'), _('Écriture impossible : {error}').format(error=error), show=True)
            return
        info_dialog(self, _('Surlignages Kindle'), _('{count} passage(s) exporté(s) dans {path}.').format(count=len(selected), path=path), show=True)

from qt.core import QDialog, QLabel, Qt, QVBoxLayout

from calibre_plugins.kindle_vocab_anki.flashcards import KIND_LABELS
from calibre_plugins.kindle_vocab_anki.i18n import N_, _
from calibre_plugins.kindle_vocab_anki.notes import make_flashcard_note
from calibre_plugins.kindle_vocab_anki.ui.export_bar import ExportBar
from calibre_plugins.kindle_vocab_anki.ui.widgets import (
    KEY_ROLE, READ_ONLY, SELECTION_HINT, RowChecker, make_cell, make_check_cell, make_close_buttons, make_table,
)

CARD_COLUMNS = ('', N_('Type'), N_('Recto'), N_('Verso'), N_('Remarque'), N_('Passage'))
CARD_CHECK, CARD_KIND, CARD_FRONT, CARD_BACK, CARD_NOTE, CARD_SENTENCE = range(6)


class CardsDialog(QDialog):
    def __init__(self, parent, services, cards):
        super().__init__(parent)
        self.cards = cards
        self.setWindowTitle(_('Flashcards extraites des surlignages'))
        self.resize(1100, 640)

        self.table = make_table(CARD_COLUMNS, CARD_SENTENCE)
        for column, width in ((CARD_FRONT, 220), (CARD_BACK, 220), (CARD_NOTE, 260)):
            self.table.setColumnWidth(column, width)
        self.table.setRowCount(len(cards))
        editable = READ_ONLY | Qt.ItemFlag.ItemIsEditable
        for row, card in enumerate(cards):
            self.table.setItem(row, CARD_CHECK, make_check_cell(row))
            self.table.setItem(row, CARD_KIND, make_cell(_(KIND_LABELS[card.kind])))
            self.table.setItem(row, CARD_FRONT, make_cell(card.front, editable))
            self.table.setItem(row, CARD_BACK, make_cell(card.back, editable))
            self.table.setItem(row, CARD_NOTE, make_cell(card.note, editable))
            self.table.setItem(row, CARD_SENTENCE, make_cell(card.sentence))
        self.table.resizeColumnToContents(CARD_CHECK)
        self.table.setSortingEnabled(True)
        self.row_checker = RowChecker(self.table, CARD_CHECK, lambda: False, lambda: None)

        vocabulary = sum(1 for card in cards if card.kind == 'vocabulary')
        summary = QLabel(_('{count} carte(s) : {vocabulary} de vocabulaire, {expressions} tournure(s). '
                           'Décochez celles à écarter ; recto, verso et remarque sont modifiables.').format(
            count=len(cards), vocabulary=vocabulary, expressions=len(cards) - vocabulary))
        summary.setToolTip(_(SELECTION_HINT))

        self.export_bar = ExportBar(lambda: (self.notes(), 0), services)
        buttons = make_close_buttons()
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(summary)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.export_bar)
        layout.addWidget(buttons)

    def notes(self):
        notes = []
        for row in range(self.table.rowCount()):
            check = self.table.item(row, CARD_CHECK)
            front, back = self.table.item(row, CARD_FRONT).text().strip(), self.table.item(row, CARD_BACK).text().strip()
            if check.checkState() != Qt.CheckState.Checked or not front or not back:
                continue
            card = self.cards[check.data(KEY_ROLE)]
            notes.append(make_flashcard_note(card, front, back, self.table.item(row, CARD_NOTE).text().strip()))
        return notes

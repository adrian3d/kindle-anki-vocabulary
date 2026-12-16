from contextlib import contextmanager
from datetime import date, timedelta

from calibre.gui2 import choose_files, question_dialog
from qt.core import (
    QApplication, QCheckBox, QComboBox, QDate, QDateEdit, QDialogButtonBox, QEvent, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMenu, QObject, QProgressDialog, QPushButton, Qt, QTableWidget, QTableWidgetItem, QToolButton, QWidget,
    pyqtSignal,
)

from calibre_plugins.kindle_vocab_anki.i18n import N_, _

READ_ONLY = Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled
KEY_ROLE = Qt.ItemDataRole.UserRole
CONFIRMATION_THRESHOLD = 200


class SourceRow(QWidget):
    changed = pyqtSignal(str)

    def __init__(self, label, dialog_name, file_filter, path):
        super().__init__()
        self.dialog_name, self.file_filter = dialog_name, file_filter
        self.path = QLineEdit(path)
        self.path.setReadOnly(True)
        self.path.setPlaceholderText(_('Branchez la Kindle ou choisissez le fichier'))
        browse = QPushButton(_('Parcourir…'))
        browse.clicked.connect(self.browse)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel(label))
        layout.addWidget(self.path, 1)
        layout.addWidget(browse)

    def browse(self):
        files = choose_files(self, self.dialog_name, _('Choisir le fichier'), filters=[self.file_filter], select_only_single_file=True)
        if files:
            self.path.setText(files[0])
            self.changed.emit(files[0])


class DateRange(QWidget):
    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.latest, self.calendars = None, []
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.start_enabled, self.start = self._add_bound(layout, _('Du'))
        self.end_enabled, self.end = self._add_bound(layout, _('Au'))

        periods = QMenu(self)
        for label, start in (
            (N_('Aujourd\'hui'), lambda today: today),
            (N_('7 derniers jours'), lambda today: today - timedelta(days=6)),
            (N_('30 derniers jours'), lambda today: today - timedelta(days=29)),
            (N_('Cette année'), lambda today: today.replace(month=1, day=1)),
            (N_('Toutes les dates'), lambda today: None),
        ):
            periods.addAction(_(label)).triggered.connect(lambda _checked=False, start=start: self.set_bounds(start(date.today()), None))
        period = QToolButton()
        period.setText(_('Période'))
        period.setMenu(periods)
        period.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        layout.addWidget(period)

    def _add_bound(self, layout, label):
        enabled, edit = QCheckBox(label), QDateEdit(QDate.currentDate())
        edit.setCalendarPopup(True)
        edit.setDisplayFormat('dd/MM/yyyy')
        calendar = edit.calendarWidget()
        calendar.installEventFilter(self)
        self.calendars.append((calendar, enabled))
        enabled.toggled.connect(lambda _checked: self.changed.emit())
        edit.dateChanged.connect(lambda _date: self._on_date_changed(enabled))
        layout.addWidget(enabled)
        layout.addWidget(edit)
        return enabled, edit

    def _on_date_changed(self, enabled):
        if enabled.isChecked():
            self.changed.emit()
        else:
            enabled.setChecked(True)

    def eventFilter(self, watched, event):
        # Le calendrier s'ouvre sur la date du champ, souvent le premier surlignage, des années plus tôt.
        if event.type() == QEvent.Type.Show and self.latest:
            for calendar, enabled in self.calendars:
                if calendar is watched and not enabled.isChecked():
                    calendar.setCurrentPage(self.latest.year, self.latest.month)
        return False

    def set_bounds(self, start, end):
        for enabled, edit, value in ((self.start_enabled, self.start, start), (self.end_enabled, self.end, end)):
            enabled.blockSignals(True)
            edit.blockSignals(True)
            enabled.setChecked(value is not None)
            if value is not None:
                edit.setDate(QDate(value.year, value.month, value.day))
            enabled.blockSignals(False)
            edit.blockSignals(False)
        self.changed.emit()

    def bounds(self):
        return (
            self.start.date().toPyDate() if self.start_enabled.isChecked() else None,
            self.end.date().toPyDate() if self.end_enabled.isChecked() else None,
        )

    def set_span(self, first, last):
        self.latest = last
        for enabled, edit, value in ((self.start_enabled, self.start, first), (self.end_enabled, self.end, last)):
            if value and not enabled.isChecked():
                edit.blockSignals(True)
                edit.setDate(QDate(value.year, value.month, value.day))
                edit.blockSignals(False)


def make_table(columns, stretch_column):
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels([_(column) for column in columns])
    table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    table.setAlternatingRowColors(True)
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    table.horizontalHeader().setSectionResizeMode(stretch_column, QHeaderView.ResizeMode.Stretch)
    return table


class RowChecker(QObject):
    def __init__(self, table, column, is_filling, on_changed):
        super().__init__(table)
        self.table, self.column, self.is_filling, self.on_changed = table, column, is_filling, on_changed
        self.anchor, self.applying = None, False
        table.installEventFilter(self)
        table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        table.customContextMenuRequested.connect(self.show_menu)
        table.itemChanged.connect(self.on_item_changed)

    def selected_rows(self):
        return sorted({index.row() for index in self.table.selectionModel().selectedRows()})

    def is_checked(self, row):
        return self.table.item(row, self.column).checkState() == Qt.CheckState.Checked

    def set_rows(self, rows, checked):
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self.applying = True
        self.table.blockSignals(True)
        try:
            for row in rows:
                self.table.item(row, self.column).setCheckState(state)
        finally:
            self.table.blockSignals(False)
            self.applying = False
        self.table.viewport().update()
        self.on_changed()

    def set_all(self, checked):
        self.set_rows(range(self.table.rowCount()), checked)

    def toggle_selection(self):
        rows = self.selected_rows()
        if rows:
            self.set_rows(rows, not all(self.is_checked(row) for row in rows))

    def on_item_changed(self, item):
        if self.applying or self.is_filling() or item.column() != self.column:
            return
        row = item.row()
        shift = QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier
        if shift and self.anchor is not None and self.anchor < self.table.rowCount():
            low, high = sorted((self.anchor, row))
            self.set_rows(range(low, high + 1), item.checkState() == Qt.CheckState.Checked)
        self.anchor = row

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Space \
                and self.table.state() != QTableWidget.State.EditingState:
            self.toggle_selection()
            return True
        return False

    def show_menu(self, position):
        rows = self.selected_rows()
        menu = QMenu(self.table)
        for label, checked in ((N_('Cocher les lignes sélectionnées'), True), (N_('Décocher les lignes sélectionnées'), False)):
            action = menu.addAction(_(label))
            action.setEnabled(bool(rows))
            action.triggered.connect(lambda _checked=False, checked=checked: self.set_rows(rows, checked))
        menu.exec(self.table.viewport().mapToGlobal(position))


SELECTION_HINT = N_('Maj+clic sur une case coche ou décoche toute la plage. Espace, ou le clic droit, coche ou décoche '
                    'les lignes sélectionnées (Maj, Ctrl, Ctrl+A).')


def make_check_buttons(row_checker):
    buttons = []
    for label, checked in ((N_('Tout cocher'), True), (N_('Tout décocher'), False)):
        button = QPushButton(_(label))
        button.setToolTip(_(SELECTION_HINT))
        button.clicked.connect(lambda _clicked=False, checked=checked: row_checker.set_all(checked))
        buttons.append(button)
    return buttons


@contextmanager
def busy_cursor():
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        yield
    finally:
        QApplication.restoreOverrideCursor()


def make_close_buttons():
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    # Qt traduit ses boutons standard dans la langue de calibre, qui peut différer de celle choisie pour le plugin.
    buttons.button(QDialogButtonBox.StandardButton.Close).setText(_('Fermer'))
    return buttons


def make_cell(text, flags=READ_ONLY):
    cell = QTableWidgetItem(text)
    cell.setFlags(flags)
    cell.setToolTip(text)
    return cell


def make_check_cell(key):
    cell = QTableWidgetItem()
    cell.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
    cell.setCheckState(Qt.CheckState.Checked)
    cell.setData(KEY_ROLE, key)
    return cell


def fill_combo(combo, all_label, entries):
    current = combo.currentData()
    combo.blockSignals(True)
    combo.clear()
    combo.addItem(all_label, None)
    for value, label in entries:
        combo.addItem(label, value)
    combo.setCurrentIndex(max(combo.findData(current), 0))
    combo.blockSignals(False)




def make_choice(entries, chosen):
    combo = QComboBox()
    for value, label in entries:
        combo.addItem(label, value)
    combo.setCurrentIndex(max(combo.findData(chosen), 0))
    return combo


def make_progress(parent, label, total=0):
    # Sans total, la tâche ne s'annule pas et la barre défile en continu.
    progress = QProgressDialog(label, _('Annuler') if total else '', 0, total, parent)
    if not total:
        progress.setCancelButton(None)
    progress.setWindowModality(Qt.WindowModality.WindowModal)
    progress.setMinimumDuration(0)
    if total:
        progress.setValue(0)
    return progress


def accepts_cost(parent, title, provider, count, question):
    return not provider.paid or count <= CONFIRMATION_THRESHOLD or question_dialog(parent, title, question)

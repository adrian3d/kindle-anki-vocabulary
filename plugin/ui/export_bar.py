from calibre.gui2 import choose_save_file, error_dialog, info_dialog
from qt.core import QCheckBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QWidget

from calibre_plugins.kindle_vocab_anki import apkg
from calibre_plugins.kindle_vocab_anki.i18n import N_, _
from calibre_plugins.kindle_vocab_anki.packaging import Package
from calibre_plugins.kindle_vocab_anki.ui.send_dialogs import SEND_DIALOGS
from calibre_plugins.kindle_vocab_anki.ui.widgets import make_choice, make_progress
from calibre_plugins.kindle_vocab_anki.ui.workers import Worker

EXPORT_FORMATS = (('apkg', N_('Paquet Anki (.apkg)')), ('csv', N_('CSV pour Anki (.csv)')))


class ExportBar(QWidget):
    def __init__(self, collect_notes, services, reverse_allowed=True, audio_allowed=True):
        super().__init__()
        self.collect_notes, self.services, self.settings, self.worker = collect_notes, services, services.settings, None
        self.reverse_allowed, self.audio_allowed = reverse_allowed, audio_allowed
        self.deck = QLineEdit(self.settings['deck_name'])
        self.format = make_choice(((key, _(label)) for key, label in EXPORT_FORMATS), self.settings['export_format'])
        self.reverse = QCheckBox(_('Cartes dans les deux sens'))
        self.reverse.setChecked(self.settings['reverse'] and reverse_allowed)
        self.reverse.setVisible(reverse_allowed)
        self.reverse.setToolTip(_('Paquet .apkg uniquement : en CSV, le sens des cartes dépend du type de note choisi dans Anki.'))
        self.audio = QCheckBox(_('Prononciation'))
        self.audio.setChecked(self.settings['audio'] and audio_allowed)
        self.audio.setVisible(audio_allowed)
        self.audio.setToolTip(_('Paquet .apkg, téléphone et AnkiWeb : son de la source choisie quand elle en fournit '
                                'un, sinon voix de synthèse de l\'appareil qui affiche la carte.'))
        self.audio_provider = make_choice(
            ((provider.key, _(provider.label)) for provider in services.audio_sources.values()), self.settings['audio_provider'])
        self.audio_provider.setVisible(audio_allowed)
        self.audio_provider.setToolTip(_('Wiktionnaire : enregistrements de voix humaines, quand il en existe. Ollama : '
                                         'voix du modèle audio choisi dans les préférences.'))
        self.audio.toggled.connect(self.audio_provider.setEnabled)
        self.audio_provider.setEnabled(self.audio.isChecked())
        self.format.currentIndexChanged.connect(self.on_format_changed)
        self.on_format_changed()
        export = QPushButton(_('Exporter…'))
        export.clicked.connect(self.export)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        widgets = ((QLabel(_('Exporter dans un fichier : deck')), 0), (self.deck, 1), (self.format, 0), (self.reverse, 0),
                   (self.audio, 0), (self.audio_provider, 0), (export, 0))
        for widget, stretch in widgets:
            layout.addWidget(widget, stretch)
        for dialog_class in SEND_DIALOGS:
            layout.addWidget(self.make_send_button(dialog_class))

    def make_send_button(self, dialog_class):
        button = QPushButton(_(dialog_class.button_label))
        button.setToolTip(_(dialog_class.button_tooltip))
        button.clicked.connect(lambda _clicked=False: self.open_send_dialog(dialog_class))
        return button

    def on_format_changed(self):
        self.reverse.setEnabled(self.format.currentData() == 'apkg')

    def export(self):
        (notes, skipped), deck, file_format = self.collect_notes(), self.deck.text().strip(), self.format.currentData()
        if not notes or not deck:
            error_dialog(self, _('Export Anki'),
                         _('Rien à exporter : il faut un nom de deck et au moins une ligne cochée exportable.'), show=True)
            return
        path = choose_save_file(self, f'kindle-vocab-anki-export-{file_format}', _('Exporter pour Anki'),
                                filters=[(self.format.currentText(), [file_format])],
                                initial_filename=f'{deck}.{file_format}')
        if not path:
            return
        if file_format == 'csv':
            self.export_csv(path, deck, notes, skipped)
        else:
            self.export_package(path, deck, notes, skipped)

    def export_csv(self, path, deck, notes, skipped):
        try:
            apkg.write_csv(path, deck, notes)
        except OSError as error:
            error_dialog(self, _('Export Anki'), _('Écriture impossible : {error}').format(error=error), show=True)
            return
        self.on_exported(path, deck, 'csv', len(notes), skipped)

    def export_package(self, path, deck, notes, skipped):
        progress = make_progress(self, _('Préparation du paquet…'))
        package = Package(deck, notes, self.reverse.isChecked(), self.chosen_audio_source())
        self.worker = Worker(lambda feedback: package.write(path, feedback.step))
        self.worker.step.connect(progress.setLabelText)
        self.worker.done.connect(lambda _result, error: self.on_package_written(progress, error, path, deck, len(notes), skipped))
        self.worker.start()

    def on_package_written(self, progress, error, path, deck, count, skipped):
        progress.reset()
        if error:
            error_dialog(self, _('Export Anki'), _('Écriture impossible : {error}').format(error=error), show=True)
            return
        self.on_exported(path, deck, 'apkg', count, skipped)

    def on_exported(self, path, deck, file_format, count, skipped):
        self.settings['deck_name'], self.settings['export_format'] = deck, file_format
        self.remember_options()
        message = _('{count} note(s) exportée(s) dans {path}.').format(count=count, path=path)
        if skipped:
            message += '\n' + _('{count} ligne(s) cochée(s) sans contenu exportable ont été ignorée(s).').format(count=skipped)
        info_dialog(self, _('Export Anki'), message, show=True)

    def remember_options(self):
        if self.reverse_allowed:
            self.settings['reverse'] = self.reverse.isChecked()
        self.remember_audio()

    def remember_audio(self):
        if self.audio_allowed:
            self.settings['audio'] = self.audio.isChecked()
            self.settings['audio_provider'] = self.audio_provider.currentData()

    def chosen_audio_provider(self):
        return self.audio_provider.currentData() if self.audio.isChecked() else ''

    def chosen_audio_source(self):
        provider = self.chosen_audio_provider()
        return self.services.audio_source(provider) if provider else None

    def open_send_dialog(self, dialog_class):
        notes, skipped = self.collect_notes()
        if not notes:
            error_dialog(self, _(dialog_class.title), _('Rien à envoyer : cochez au moins une ligne exportable.'), show=True)
            return
        self.remember_audio()
        dialog_class(self, self.services, notes, skipped, self.reverse_allowed, self.chosen_audio_source()).exec()

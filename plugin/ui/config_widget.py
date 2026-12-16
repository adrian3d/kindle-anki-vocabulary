from qt.core import QApplication, QComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, Qt, QWidget

from calibre_plugins.kindle_vocab_anki.errors import TranslationError
from calibre_plugins.kindle_vocab_anki.i18n import N_, _
from calibre_plugins.kindle_vocab_anki.llm import DEFAULT_CLAUDE_MODEL, OLLAMA_URL, list_ollama_models
from calibre_plugins.kindle_vocab_anki.ui.widgets import make_choice

LANGUAGE_CHOICES = (
    ('auto', N_('Comme calibre')),
    ('fr', 'Français'),
    ('en', 'English'),
)


class ConfigWidget(QWidget):
    def __init__(self, settings, on_saved):
        super().__init__()
        self.settings, self.on_saved = settings, on_saved
        layout = QFormLayout(self)

        self.language = make_choice(((key, _(label)) for key, label in LANGUAGE_CHOICES), settings['language'])
        self.claude_api_key = self._secret(settings['claude_api_key'])
        self.claude_model = QLineEdit(settings['claude_model'])
        self.deepl_api_key = self._secret(settings['deepl_api_key'])
        self.ollama_url = QLineEdit(settings['ollama_url'])
        self.ollama_model = self._model_choice(settings['ollama_model'])
        self.ollama_audio_model = self._model_choice(settings['ollama_audio_model'])
        self.ollama_status = QLabel('')
        self.wikimedia_contact = QLineEdit(settings['wikimedia_contact'])
        self.wikimedia_contact.setPlaceholderText(_('Adresse e-mail ou page web'))

        refresh = QPushButton(_('Lister les modèles'))
        refresh.clicked.connect(self.refresh_ollama_models)
        ollama_row = QHBoxLayout()
        ollama_row.addWidget(self.ollama_model, 1)
        ollama_row.addWidget(refresh)

        layout.addRow(_('Langue du plugin'), self.language)
        language_help = QLabel(_('Prise en compte à la prochaine ouverture de la fenêtre ; le bouton de la barre '
                                 'd\'outils change au redémarrage de calibre.'))
        language_help.setWordWrap(True)
        layout.addRow('', language_help)
        layout.addRow(_('Clé d\'API Claude'), self.claude_api_key)
        layout.addRow(_('Modèle Claude'), self.claude_model)
        layout.addRow(_('Clé d\'API DeepL'), self.deepl_api_key)
        layout.addRow(_('Adresse d\'Ollama'), self.ollama_url)
        layout.addRow(_('Modèle Ollama (texte)'), ollama_row)
        layout.addRow(_('Modèle Ollama (audio)'), self.ollama_audio_model)
        audio_model_help = QLabel(_('Pour les prononciations avec Ollama : un modèle de synthèse vocale, comme phonon.'))
        audio_model_help.setWordWrap(True)
        layout.addRow('', audio_model_help)
        layout.addRow('', self.ollama_status)
        layout.addRow(_('Contact pour Wikimedia'), self.wikimedia_contact)
        contact_help = QLabel(_('Les prononciations viennent de Wikimedia, qui refuse souvent les téléchargements des '
                                'programmes sans contact : ce contact est joint à chaque requête.'))
        contact_help.setWordWrap(True)
        layout.addRow('', contact_help)
        layout.addRow(QLabel(_('Les clés sont enregistrées en clair dans le dossier de configuration de calibre.')))

    @staticmethod
    def _model_choice(value):
        field = QComboBox()
        field.setEditable(True)
        field.setCurrentText(value)
        return field

    @staticmethod
    def _secret(value):
        field = QLineEdit(value)
        field.setEchoMode(QLineEdit.EchoMode.Password)
        return field

    def refresh_ollama_models(self):
        self.ollama_status.setText(_('Recherche des modèles…'))
        self.ollama_status.repaint()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            models = list_ollama_models(self.ollama_url.text().strip())
        except TranslationError as error:
            self.ollama_status.setText(str(error))
            return
        finally:
            QApplication.restoreOverrideCursor()
        for field in (self.ollama_model, self.ollama_audio_model):
            current = field.currentText()
            field.clear()
            field.addItems(models)
            field.setCurrentText(current)
        if not self.ollama_model.currentText() and models:
            self.ollama_model.setCurrentText(models[0])
        self.ollama_status.setText(_('{count} modèle(s) installé(s)').format(count=len(models)))

    def save_settings(self):
        self.settings['claude_api_key'] = self.claude_api_key.text().strip()
        self.settings['claude_model'] = self.claude_model.text().strip() or DEFAULT_CLAUDE_MODEL
        self.settings['deepl_api_key'] = self.deepl_api_key.text().strip()
        self.settings['ollama_url'] = self.ollama_url.text().strip() or OLLAMA_URL
        self.settings['ollama_model'] = self.ollama_model.currentText().strip()
        self.settings['ollama_audio_model'] = self.ollama_audio_model.currentText().strip()
        self.settings['wikimedia_contact'] = self.wikimedia_contact.text().strip()
        self.settings['language'] = self.language.currentData()
        self.on_saved()

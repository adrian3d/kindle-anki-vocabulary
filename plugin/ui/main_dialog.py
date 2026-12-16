from qt.core import QDialog, QDialogButtonBox, QTabWidget, QVBoxLayout

from calibre_plugins.kindle_vocab_anki.i18n import _
from calibre_plugins.kindle_vocab_anki.ui.highlights_tab import HighlightsTab
from calibre_plugins.kindle_vocab_anki.ui.vocab_tab import VocabTab
from calibre_plugins.kindle_vocab_anki.ui.widgets import make_close_buttons


class MainDialog(QDialog):
    def __init__(self, parent, services, vocab_db, clippings_path, plugin=None):
        super().__init__(parent)
        self.plugin = plugin
        self.setWindowTitle(_('Vocabulaire et surlignages Kindle'))
        self.resize(1150, 720)

        self.vocab_tab, self.highlights_tab = VocabTab(vocab_db, services), HighlightsTab(clippings_path, services)
        tabs = QTabWidget()
        tabs.addTab(self.vocab_tab, _('Vocabulaire'))
        tabs.addTab(self.highlights_tab, _('Surlignages'))

        buttons = make_close_buttons()
        buttons.rejected.connect(self.reject)
        if plugin is not None:
            preferences = buttons.addButton(_('Préférences…'), QDialogButtonBox.ButtonRole.ActionRole)
            preferences.clicked.connect(self.configure)

        layout = QVBoxLayout(self)
        layout.addWidget(tabs, 1)
        layout.addWidget(buttons)

    def configure(self):
        self.plugin.do_user_config(parent=self)
        self.vocab_tab.apply_cached_translations()

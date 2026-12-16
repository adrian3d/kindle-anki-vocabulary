from calibre.gui2.actions import InterfaceAction
from qt.core import QIcon

from calibre_plugins.kindle_vocab_anki import kindle
from calibre_plugins.kindle_vocab_anki.config import data_dir, prefs
from calibre_plugins.kindle_vocab_anki.i18n import _
from calibre_plugins.kindle_vocab_anki.services import Services
from calibre_plugins.kindle_vocab_anki.ui.main_dialog import MainDialog


class KindleVocabAction(InterfaceAction):
    name = 'Kindle Vocab to Anki'
    action_spec = (_('Vocabulaire Kindle'), None, _('Vocabulaire et surlignages de la Kindle vers Anki et Markdown'), None)

    def genesis(self):
        self.qaction.setIcon(QIcon.ic('dictionary.png'))
        self.qaction.triggered.connect(self.show_dialog)

    def show_dialog(self):
        device_root = getattr(self.gui.device_manager.connected_device, '_main_prefix', None)
        vocab_db = kindle.find_file(kindle.VOCAB_DB, device_root) or prefs['vocab_db']
        clippings = kindle.find_file(kindle.CLIPPINGS, device_root) or prefs['clippings']
        MainDialog(self.gui, Services(prefs, data_dir()), vocab_db, clippings, self.interface_action_base_plugin).exec()

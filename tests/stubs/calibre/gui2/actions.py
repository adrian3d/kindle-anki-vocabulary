from qt.core import QAction


class InterfaceAction:
    def __init__(self, gui, site_customization=None):
        self.gui = gui
        self.qaction = QAction()
        self.interface_action_base_plugin = None

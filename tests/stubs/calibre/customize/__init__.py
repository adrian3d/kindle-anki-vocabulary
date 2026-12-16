class InterfaceActionBase:
    def __init__(self):
        self.edit_config = lambda widget: None
        self.configured_from = []

    def do_user_config(self, parent=None):
        widget = self.config_widget()
        self.edit_config(widget)
        self.save_settings(widget)
        self.configured_from.append(parent)
        return True

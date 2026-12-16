import os
import tempfile

config_dir = os.path.join(tempfile.gettempdir(), 'kindle-vocab-anki-tests')


class JSONConfig(dict):
    def __init__(self, rel_path_to_cf_file):
        super().__init__()
        self.defaults = {}

    def __getitem__(self, key):
        try:
            return super().__getitem__(key)
        except KeyError:
            return self.defaults.get(key)

    def get(self, key, default=None):
        try:
            return super().__getitem__(key)
        except KeyError:
            return self.defaults.get(key, default)

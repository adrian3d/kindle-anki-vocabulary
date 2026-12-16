class PluginError(Exception):
    # Son message s'adresse à l'utilisateur : l'interface l'affiche tel quel.
    pass


class TranslationError(PluginError):
    pass


class SpeechError(PluginError):
    pass


class PhoneError(PluginError):
    pass


class AnkiWebError(PluginError):
    pass

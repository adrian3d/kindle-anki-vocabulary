from calibre_plugins.kindle_vocab_anki.i18n import language_label

LANGUAGES = {
    'fr': 'French', 'en': 'English', 'es': 'Spanish', 'de': 'German', 'it': 'Italian',
    'pt': 'Portuguese', 'nl': 'Dutch', 'sv': 'Swedish', 'no': 'Norwegian', 'da': 'Danish',
    'fi': 'Finnish', 'pl': 'Polish', 'ru': 'Russian', 'el': 'Greek', 'tr': 'Turkish',
    'ja': 'Japanese', 'zh': 'Chinese', 'ca': 'Catalan', 'la': 'Latin',
}


def language_name(code):
    return LANGUAGES.get(code, code)


def localized_name(code):
    return language_label(language_name(code))


def localized_languages():
    return sorted((language_label(name), code) for code, name in LANGUAGES.items())

import os

from calibre.utils.config import JSONConfig, config_dir

from calibre_plugins.kindle_vocab_anki import i18n
from calibre_plugins.kindle_vocab_anki.llm import DEFAULT_CLAUDE_MODEL, OLLAMA_URL

prefs = JSONConfig('plugins/kindle_vocab_anki')
prefs.defaults['target_lang'] = 'fr'
prefs.defaults['provider'] = 'wiktionary'
prefs.defaults['extract_provider'] = 'claude'
prefs.defaults['deck_name'] = 'Kindle vocabulary'
prefs.defaults['reverse'] = True
prefs.defaults['audio'] = True
prefs.defaults['audio_provider'] = 'wiktionary'
prefs.defaults['wikimedia_contact'] = ''
prefs.defaults['export_format'] = 'apkg'
prefs.defaults['ankiweb_user'] = ''
prefs.defaults['ankiweb_hkey'] = ''
prefs.defaults['ankiweb_endpoint'] = ''
prefs.defaults['claude_api_key'] = ''
prefs.defaults['claude_model'] = DEFAULT_CLAUDE_MODEL
prefs.defaults['deepl_api_key'] = ''
prefs.defaults['ollama_url'] = OLLAMA_URL
prefs.defaults['ollama_model'] = ''
prefs.defaults['ollama_audio_model'] = ''
prefs.defaults['vocab_db'] = ''
prefs.defaults['clippings'] = ''
prefs.defaults['language'] = 'auto'


def apply_language():
    from calibre.utils.localization import get_lang

    i18n.set_language(i18n.resolve(prefs['language'], get_lang()))


apply_language()


def data_dir():
    return os.path.join(config_dir, 'plugins', 'kindle_vocab_anki')

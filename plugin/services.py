import inspect
import os
import shutil
import sys
from dataclasses import dataclass
from typing import Callable

from calibre_plugins.kindle_vocab_anki import ankiweb_helper, phone
from calibre_plugins.kindle_vocab_anki.ankiweb import AnkiLibraries, AnkiWeb
from calibre_plugins.kindle_vocab_anki.audio import OllamaSpeech, Pronunciations
from calibre_plugins.kindle_vocab_anki.cache import TranslationCache
from calibre_plugins.kindle_vocab_anki.i18n import N_
from calibre_plugins.kindle_vocab_anki.llm import ClaudeLlm, OllamaLlm
from calibre_plugins.kindle_vocab_anki.packaging import Package
from calibre_plugins.kindle_vocab_anki.translators import (
    DeepLTranslator, LlmTranslator, RetryingLlmTranslator, WiktionaryTranslator,
)


@dataclass(frozen=True)
class Provider:
    key: str
    label: str
    make: Callable
    paid: bool = False


def catalog(*providers):
    return {provider.key: provider for provider in providers}


def make_claude(services):
    return ClaudeLlm(services.settings['claude_api_key'].strip(), services.settings['claude_model'].strip())


def make_ollama(services):
    return OllamaLlm(services.settings['ollama_model'].strip(), services.settings['ollama_url'].strip())


def make_recordings(services):
    return Pronunciations(services.path('audio'), services.cache, contact=services.settings['wikimedia_contact'].strip())


def make_speech(services):
    settings = services.settings
    return OllamaSpeech(services.path('audio'), settings['ollama_audio_model'].strip(), settings['ollama_url'].strip())


# Un fournisseur de plus se déclare ici : l'interface le propose et le construit sans autre changement.
TRANSLATORS = catalog(
    Provider('wiktionary', N_('Wiktionnaire (hors ligne)'), lambda services: WiktionaryTranslator(services.path('dictionaries'))),
    Provider('deepl', 'DeepL', lambda services: DeepLTranslator(services.settings['deepl_api_key'].strip()), paid=True),
    Provider('claude', 'Claude', lambda services: LlmTranslator(make_claude(services)), paid=True),
    Provider('ollama', N_('Ollama (local)'), lambda services: RetryingLlmTranslator(make_ollama(services))),
)
LLMS = catalog(
    Provider('claude', 'Claude', make_claude, paid=True),
    Provider('ollama', N_('Ollama (local)'), make_ollama),
)
AUDIO_SOURCES = catalog(
    Provider('wiktionary', N_('Wiktionnaire'), make_recordings),
    Provider('ollama', N_('Ollama (local)'), make_speech),
)


class Services:
    translators, llms, audio_sources = TRANSLATORS, LLMS, AUDIO_SOURCES

    def __init__(self, settings, data_dir):
        self.settings, self.data_dir = settings, str(data_dir)
        os.makedirs(self.data_dir, exist_ok=True)
        self.cache = TranslationCache(self.path('translations.sqlite3'))

    def path(self, name):
        return os.path.join(self.data_dir, name)

    def translator(self, key):
        return self.translators[key].make(self)

    def llm(self, key):
        return self.llms[key].make(self)

    def audio_source(self, key):
        return self.audio_sources[key].make(self)

    def package(self, deck, notes, reverse, audio_provider=''):
        return Package(deck, notes, reverse, self.audio_source(audio_provider) if audio_provider else None)

    def ankiweb(self):
        directory = self.path('ankiweb')
        libraries = AnkiLibraries(os.path.join(directory, 'libs'))
        return AnkiWeb(directory, libraries, inspect.getsource(ankiweb_helper), [find_calibre_debug(), '-e'])

    def connect_phone(self):
        return phone.connect()


def find_calibre_debug():
    # Le Python de calibre exécute la synchronisation : aucun autre interpréteur n'est requis sur la machine.
    name = 'calibre-debug.exe' if sys.platform == 'win32' else 'calibre-debug'
    directories = (getattr(sys, 'executables_location', ''), os.path.dirname(sys.executable), os.path.dirname(sys.argv[0]))
    for directory in directories:
        path = os.path.join(directory, name)
        if directory and os.path.isfile(path):
            return path
    return shutil.which('calibre-debug') or name

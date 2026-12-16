import os
import sys
from pathlib import Path

import pytest

from calibre_plugins.kindle_vocab_anki import audio, config, phone, services
from calibre_plugins.kindle_vocab_anki.llm import ClaudeLlm, OllamaLlm
from calibre_plugins.kindle_vocab_anki.notes import Note
from calibre_plugins.kindle_vocab_anki.services import Provider, Services, catalog
from calibre_plugins.kindle_vocab_anki.translators import (
    DeepLTranslator, Item, LlmTranslator, RetryingLlmTranslator, Translator, WiktionaryTranslator, translate_all,
)

PLUGIN = Path(__file__).resolve().parent.parent / 'plugin'


def make_services(tmp_path, **settings):
    return Services({**config.prefs.defaults, **settings}, tmp_path)


def test_the_catalogs_list_what_the_interface_offers(tmp_path):
    offered = make_services(tmp_path)

    assert [(provider.key, provider.label, provider.paid) for provider in offered.translators.values()] == [
        ('wiktionary', 'Wiktionnaire (hors ligne)', False), ('deepl', 'DeepL', True), ('claude', 'Claude', True),
        ('ollama', 'Ollama (local)', False),
    ]
    assert [(provider.key, provider.label, provider.paid) for provider in offered.llms.values()] == [
        ('claude', 'Claude', True), ('ollama', 'Ollama (local)', False),
    ]
    assert [(provider.key, provider.label) for provider in offered.audio_sources.values()] == [
        ('wiktionary', 'Wiktionnaire'), ('ollama', 'Ollama (local)'),
    ]


def test_each_translation_source_is_built_from_its_settings(tmp_path):
    built = make_services(tmp_path, claude_api_key=' sk-test ', claude_model=' claude-haiku-5-5 ', deepl_api_key=' key:fx ',
                          ollama_model=' gemma3 ', ollama_url=' http://ollama.test:11434/ ')

    claude, deepl, ollama, wiktionary = (built.translator(key) for key in ('claude', 'deepl', 'ollama', 'wiktionary'))

    assert type(claude) is LlmTranslator and isinstance(claude.llm, ClaudeLlm)
    assert (claude.llm.api_key, claude.llm.model) == ('sk-test', 'claude-haiku-5-5')
    assert (claude.label, claude.cache_id, claude.batch_size, claude.contextual) == ('Claude', 'claude:claude-haiku-5-5', 40, True)
    assert isinstance(deepl, DeepLTranslator)
    assert (deepl.api_key, deepl.base_url, deepl.cache_id, deepl.batch_size) == ('key:fx', 'https://api-free.deepl.com', 'deepl', 1)
    assert type(ollama) is RetryingLlmTranslator and isinstance(ollama.llm, OllamaLlm)
    assert (ollama.llm.model, ollama.llm.base_url) == ('gemma3', 'http://ollama.test:11434')
    assert (ollama.label, ollama.cache_id, ollama.batch_size) == ('Ollama', 'ollama:gemma3', 10)
    assert isinstance(wiktionary, WiktionaryTranslator)
    assert (wiktionary.dictionaries_dir, wiktionary.cache_id, wiktionary.contextual) == (
        str(tmp_path / 'dictionaries'), 'wiktionary', False)


def test_the_language_models_also_extract_flashcards(tmp_path):
    built = make_services(tmp_path, claude_api_key=' sk-test ', ollama_model=' gemma3 ')

    claude, ollama = built.llm('claude'), built.llm('ollama')

    assert (type(claude), claude.api_key, claude.model, claude.extraction_batch_size) == (ClaudeLlm, 'sk-test', 'claude-opus-5-5', 10)
    assert (type(ollama), ollama.model, ollama.base_url, ollama.extraction_batch_size) == (
        OllamaLlm, 'gemma3', 'http://localhost:11434', 2)
    with pytest.raises(KeyError):
        built.llm('deepl')


def test_each_pronunciation_source_is_built_from_its_settings(tmp_path):
    built = make_services(tmp_path, wikimedia_contact=' lecteur@example.org ', ollama_audio_model=' phonon ',
                          ollama_url=' http://ollama.test:11434/ ')

    recordings, speech = built.audio_source('wiktionary'), built.audio_source('ollama')

    assert isinstance(recordings, audio.Pronunciations)
    assert recordings.user_agent == 'KindleVocabAnki/1.0 (lecteur@example.org)'
    assert recordings.cache is built.cache
    assert isinstance(speech, audio.OllamaSpeech)
    assert (speech.model, speech.base_url) == ('phonon', 'http://ollama.test:11434')
    assert recordings.directory == speech.directory == str(tmp_path / 'audio')


def test_the_cache_lives_in_the_data_folder_which_is_created_on_first_use(tmp_path):
    built = make_services(tmp_path / 'plugins' / 'kindle_vocab_anki')

    built.cache.put('deepl', 'en', 'fr', 'stench', '', 'puanteur')

    assert built.cache.path == str(tmp_path / 'plugins' / 'kindle_vocab_anki' / 'translations.sqlite3')
    assert make_services(tmp_path / 'plugins' / 'kindle_vocab_anki').cache.get('deepl', 'en', 'fr', 'stench') == 'puanteur'


def test_a_source_added_to_a_catalog_is_built_like_the_others(tmp_path):
    class Echo(Translator):
        cache_id = 'echo'

        def translate(self, items, source, target):
            return {item.key: item.stem[::-1] for item in items}

    class Extended(Services):
        translators = catalog(*Services.translators.values(), Provider('echo', 'Écho', lambda services: Echo()))

    extended = Extended(dict(config.prefs.defaults), tmp_path)
    items = [Item('en:stench', 'stench', 'stench', '')]

    assert list(extended.translators) == ['wiktionary', 'deepl', 'claude', 'ollama', 'echo']
    assert translate_all(extended.translator('echo'), items, 'en', 'fr', extended.cache) == {'en:stench': 'hcnets'}
    assert 'echo' not in Services.translators


def test_ankiweb_runs_its_helper_with_the_python_of_calibre(tmp_path, monkeypatch):
    (tmp_path / 'calibre-debug').write_text('')
    monkeypatch.setattr(sys, 'executables_location', str(tmp_path), raising=False)

    client = make_services(tmp_path / 'data').ankiweb()

    assert client.interpreter == [str(tmp_path / 'calibre-debug'), '-e']
    assert client.helper_source == (PLUGIN / 'ankiweb_helper.py').read_text(encoding='utf-8')
    assert client.directory == str(tmp_path / 'data' / 'ankiweb')
    assert client.libraries.path == str(tmp_path / 'data' / 'ankiweb' / 'libs')
    assert client.collection == str(tmp_path / 'data' / 'ankiweb' / 'mirror' / 'collection.anki2')


def test_the_phone_is_reached_through_adb(tmp_path, monkeypatch):
    monkeypatch.setattr(phone, 'connect', lambda: 'le téléphone')

    assert make_services(tmp_path).connect_phone() == 'le téléphone'


def test_calibre_debug_is_looked_up_next_to_calibre_then_on_the_path(tmp_path, monkeypatch):
    beside_calibre, beside_python, on_path = tmp_path / 'calibre', tmp_path / 'python', tmp_path / 'bin'
    for folder in (beside_calibre, beside_python, on_path):
        folder.mkdir()
        (folder / 'calibre-debug').write_text('#!/bin/sh\n')
        (folder / 'calibre-debug').chmod(0o755)
    monkeypatch.setattr(sys, 'platform', 'linux')
    monkeypatch.setattr(sys, 'executables_location', str(beside_calibre), raising=False)
    monkeypatch.setattr(sys, 'executable', str(beside_python / 'python3'))
    monkeypatch.setattr(sys, 'argv', [str(tmp_path / 'ailleurs' / 'calibre')])
    monkeypatch.setenv('PATH', str(on_path))

    assert services.find_calibre_debug() == str(beside_calibre / 'calibre-debug')

    monkeypatch.setattr(sys, 'executables_location', '')
    assert services.find_calibre_debug() == str(beside_python / 'calibre-debug')

    monkeypatch.setattr(sys, 'executable', str(tmp_path / 'ailleurs' / 'python3'))
    assert services.find_calibre_debug() == str(on_path / 'calibre-debug')

    monkeypatch.setenv('PATH', str(tmp_path / 'ailleurs'))
    assert services.find_calibre_debug() == 'calibre-debug'

    (beside_calibre / 'calibre-debug.exe').write_text('')
    monkeypatch.setattr(sys, 'executables_location', str(beside_calibre))
    monkeypatch.setattr(sys, 'platform', 'win32')
    assert services.find_calibre_debug() == str(beside_calibre / 'calibre-debug.exe')
    assert os.path.isfile(services.find_calibre_debug())


def test_a_package_gets_the_pronunciations_of_the_chosen_source_or_none(tmp_path):
    built = make_services(tmp_path, ollama_audio_model='phonon')
    notes = [Note('en:stench', 'stench', 'puanteur')]

    silent, spoken = built.package('Anglais', notes, False), built.package('Anglais', notes, True, 'ollama')

    assert (silent.deck, silent.notes, silent.reverse, silent.audio_source) == ('Anglais', notes, False, None)
    assert isinstance(spoken.audio_source, audio.OllamaSpeech) and spoken.reverse

import os
import sys
from pathlib import Path

import pytest

pytest.importorskip('PyQt6.QtWidgets')

import calibre.utils.localization

from calibre_plugins.kindle_vocab_anki import audio, config, i18n, translators
from workbench import choices, choose, click

PLUGIN = Path(__file__).resolve().parent.parent / 'plugin'


def test_the_settings_start_with_working_defaults(bench):
    assert {key: bench.settings[key] for key in ('target_lang', 'provider', 'extract_provider', 'deck_name', 'reverse',
                                                 'audio', 'audio_provider', 'export_format', 'language')} == {
        'target_lang': 'fr', 'provider': 'wiktionary', 'extract_provider': 'claude', 'deck_name': 'Kindle vocabulary',
        'reverse': True, 'audio': True, 'audio_provider': 'wiktionary', 'export_format': 'apkg', 'language': 'auto',
    }
    assert (bench.settings['claude_model'], bench.settings['ollama_url']) == ('claude-opus-5-5', 'http://localhost:11434')
    assert [bench.settings[key] for key in ('claude_api_key', 'deepl_api_key', 'ollama_model', 'ollama_audio_model',
                                             'wikimedia_contact', 'ankiweb_user', 'ankiweb_hkey', 'ankiweb_endpoint',
                                             'vocab_db', 'clippings')] == [''] * 10


def test_the_data_folder_is_created_in_the_configuration_of_calibre(bench, tmp_path):
    folder = config.data_dir()

    assert folder == str(tmp_path / 'calibre' / 'plugins' / 'kindle_vocab_anki')
    assert os.path.isdir(folder)
    assert config.make_cache().path == os.path.join(folder, 'translations.sqlite3')


def test_each_translation_source_is_built_from_its_settings(bench):
    bench.settings.update(claude_api_key=' sk-test ', claude_model=' claude-haiku-5-5 ', deepl_api_key=' key:fx ',
                          ollama_model=' gemma3 ', ollama_url=' http://ollama.test:11434/ ')

    claude, deepl, ollama, wiktionary = (config.make_translator(key) for key in ('claude', 'deepl', 'ollama', 'wiktionary'))

    assert isinstance(claude, translators.ClaudeTranslator)
    assert (claude.api_key, claude.model, claude.cache_id) == ('sk-test', 'claude-haiku-5-5', 'claude:claude-haiku-5-5')
    assert isinstance(deepl, translators.DeepLTranslator)
    assert (deepl.api_key, deepl.base_url) == ('key:fx', 'https://api-free.deepl.com')
    assert isinstance(ollama, translators.OllamaTranslator)
    assert (ollama.model, ollama.base_url, ollama.cache_id) == ('gemma3', 'http://ollama.test:11434', 'ollama:gemma3')
    assert isinstance(wiktionary, translators.WiktionaryTranslator)
    assert wiktionary.dictionaries_dir == os.path.join(config.data_dir(), 'dictionaries')


def test_each_pronunciation_source_is_built_from_its_settings(bench):
    bench.settings.update(wikimedia_contact=' lecteur@example.org ', ollama_audio_model=' phonon ',
                          ollama_url=' http://ollama.test:11434/ ')

    recordings, speech = config.make_pronunciations('wiktionary'), config.make_pronunciations('ollama')

    assert isinstance(recordings, audio.Pronunciations)
    assert recordings.user_agent == 'KindleVocabAnki/1.0 (lecteur@example.org)'
    assert isinstance(speech, audio.OllamaSpeech)
    assert (speech.model, speech.base_url) == ('phonon', 'http://ollama.test:11434')
    assert recordings.directory == speech.directory == os.path.join(config.data_dir(), 'audio')


def test_ankiweb_runs_its_helper_with_the_python_of_calibre(bench, tmp_path, monkeypatch):
    (tmp_path / 'calibre-debug').write_text('')
    monkeypatch.setattr(sys, 'executables_location', str(tmp_path), raising=False)

    client = config.make_ankiweb()

    assert client.interpreter == [str(tmp_path / 'calibre-debug'), '-e']
    assert client.helper_source == (PLUGIN / 'ankiweb_helper.py').read_text(encoding='utf-8')
    assert client.directory == os.path.join(config.data_dir(), 'ankiweb')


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

    assert config.find_calibre_debug() == str(beside_calibre / 'calibre-debug')

    monkeypatch.setattr(sys, 'executables_location', '')
    assert config.find_calibre_debug() == str(beside_python / 'calibre-debug')

    monkeypatch.setattr(sys, 'executable', str(tmp_path / 'ailleurs' / 'python3'))
    assert config.find_calibre_debug() == str(on_path / 'calibre-debug')

    monkeypatch.setenv('PATH', str(tmp_path / 'ailleurs'))
    assert config.find_calibre_debug() == 'calibre-debug'

    (beside_calibre / 'calibre-debug.exe').write_text('')
    monkeypatch.setattr(sys, 'executables_location', str(beside_calibre))
    monkeypatch.setattr(sys, 'platform', 'win32')
    assert config.find_calibre_debug() == str(beside_calibre / 'calibre-debug.exe')


def test_the_plugin_follows_the_language_of_calibre_unless_one_is_chosen(bench, monkeypatch):
    monkeypatch.setattr(calibre.utils.localization, 'interface_language', 'de')

    config.apply_language()
    assert i18n._('Fermer') == 'Close'

    bench.settings['language'] = 'fr'
    config.apply_language()
    assert i18n._('Fermer') == 'Fermer'

    bench.settings['language'] = 'en'
    config.apply_language()
    assert i18n._('Fermer') == 'Close'


def test_the_preferences_show_the_current_settings(bench):
    bench.settings.update(claude_api_key='sk-test', deepl_api_key='key:fx', ollama_model='gemma3', ollama_audio_model='phonon',
                          wikimedia_contact='lecteur@example.org', language='en')

    widget = bench.config_widget()

    assert choices(widget.language) == ['Comme calibre', 'Français', 'English']
    assert widget.language.currentData() == 'en'
    assert (widget.claude_api_key.text(), widget.claude_model.text(), widget.deepl_api_key.text()) == (
        'sk-test', 'claude-opus-5-5', 'key:fx')
    assert (widget.ollama_url.text(), widget.ollama_model.currentText(), widget.ollama_audio_model.currentText()) == (
        'http://localhost:11434', 'gemma3', 'phonon')
    assert widget.wikimedia_contact.text() == 'lecteur@example.org'
    assert widget.claude_api_key.echoMode() == widget.deepl_api_key.echoMode() == widget.claude_api_key.EchoMode.Password


def test_saving_the_preferences_trims_them_restores_defaults_and_applies_the_language(bench):
    widget = bench.config_widget()
    widget.claude_api_key.setText(' sk-test ')
    widget.claude_model.setText('  ')
    widget.deepl_api_key.setText(' key:fx ')
    widget.ollama_url.setText('  ')
    widget.ollama_model.setCurrentText(' gemma3 ')
    widget.ollama_audio_model.setCurrentText(' phonon ')
    widget.wikimedia_contact.setText(' lecteur@example.org ')
    choose(widget.language, 'en')

    widget.save_settings()

    assert bench.settings == {
        'claude_api_key': 'sk-test', 'claude_model': 'claude-opus-5-5', 'deepl_api_key': 'key:fx',
        'ollama_url': 'http://localhost:11434', 'ollama_model': 'gemma3', 'ollama_audio_model': 'phonon',
        'wikimedia_contact': 'lecteur@example.org', 'language': 'en',
    }
    assert i18n._('Fermer') == 'Close'


def test_the_preferences_list_the_models_installed_in_ollama(bench, fake_server):
    fake_server.queue(200, {'models': [{'name': 'phonon:latest'}, {'name': 'gemma3:4b'}]})
    widget = bench.config_widget()
    widget.ollama_url.setText(f' {fake_server.url} ')
    widget.ollama_audio_model.setCurrentText('phonon:latest')

    click(widget, 'Lister les modèles')

    assert fake_server.requests[0]['path'] == '/api/tags'
    assert choices(widget.ollama_model) == choices(widget.ollama_audio_model) == ['gemma3:4b', 'phonon:latest']
    assert (widget.ollama_model.currentText(), widget.ollama_audio_model.currentText()) == ('gemma3:4b', 'phonon:latest')
    assert widget.ollama_status.text() == '2 modèle(s) installé(s)'


def test_the_preferences_say_when_ollama_cannot_be_reached(bench):
    widget = bench.config_widget()
    widget.ollama_url.setText('http://127.0.0.1:9')
    widget.ollama_model.setCurrentText('gemma3')

    click(widget, 'Lister les modèles')

    assert widget.ollama_status.text().startswith('Ollama : connexion impossible à http://127.0.0.1:9/api/tags')
    assert widget.ollama_model.currentText() == 'gemma3'

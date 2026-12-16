import calibre.utils.localization
import pytest

from calibre_plugins.kindle_vocab_anki import config, i18n


@pytest.fixture
def prefs():
    config.prefs.clear()
    yield config.prefs
    config.prefs.clear()
    i18n.set_language('fr')


def test_the_settings_start_with_working_defaults(prefs):
    assert {key: prefs[key] for key in ('target_lang', 'provider', 'extract_provider', 'deck_name', 'reverse', 'audio',
                                         'audio_provider', 'export_format', 'language')} == {
        'target_lang': 'fr', 'provider': 'wiktionary', 'extract_provider': 'claude', 'deck_name': 'Kindle vocabulary',
        'reverse': True, 'audio': True, 'audio_provider': 'wiktionary', 'export_format': 'apkg', 'language': 'auto',
    }
    assert (prefs['claude_model'], prefs['ollama_url']) == ('claude-opus-5-5', 'http://localhost:11434')
    assert [prefs[key] for key in ('claude_api_key', 'deepl_api_key', 'ollama_model', 'ollama_audio_model',
                                   'wikimedia_contact', 'ankiweb_user', 'ankiweb_hkey', 'ankiweb_endpoint',
                                   'vocab_db', 'clippings')] == [''] * 10


def test_the_data_folder_sits_in_the_configuration_of_calibre(tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'config_dir', str(tmp_path / 'calibre'))

    assert config.data_dir() == str(tmp_path / 'calibre' / 'plugins' / 'kindle_vocab_anki')


def test_the_plugin_follows_the_language_of_calibre_unless_one_is_chosen(prefs, monkeypatch):
    monkeypatch.setattr(calibre.utils.localization, 'interface_language', 'de')

    config.apply_language()
    assert i18n._('Fermer') == 'Close'

    prefs['language'] = 'fr'
    config.apply_language()
    assert i18n._('Fermer') == 'Fermer'

    prefs['language'] = 'en'
    config.apply_language()
    assert i18n._('Fermer') == 'Close'

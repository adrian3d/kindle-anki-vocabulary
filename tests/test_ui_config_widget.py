import pytest

pytest.importorskip('PyQt6.QtWidgets')

from calibre_plugins.kindle_vocab_anki import i18n
from workbench import choices, choose, click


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

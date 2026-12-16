import json
from abc import ABC, abstractmethod

from calibre_plugins.kindle_vocab_anki.errors import TranslationError
from calibre_plugins.kindle_vocab_anki.i18n import _
from calibre_plugins.kindle_vocab_anki.webservice import request_json

ANTHROPIC_URL = 'https://api.anthropic.com'
ANTHROPIC_VERSION = '2026-10-21'
ANTHROPIC_FALLBACK_BETA = 'server-side-fallback-2026-07-01'
MODELS_WITH_SERVER_FALLBACK = {'claude-opus-5-5', 'claude-sonnet-5-5', 'claude-fable-5-2', 'claude-fable-5-1'}
DEFAULT_CLAUDE_MODEL = 'claude-opus-5-5'

OLLAMA_URL = 'http://localhost:11434'


class Llm(ABC):
    label = ''
    cache_id = ''
    translation_batch_size = 1
    extraction_batch_size = 1

    @abstractmethod
    def complete_json(self, system, user, schema, effort=None):
        raise NotImplementedError


class ClaudeLlm(Llm):
    label = 'Claude'
    translation_batch_size = 40
    extraction_batch_size = 10

    def __init__(self, api_key, model=DEFAULT_CLAUDE_MODEL, base_url=ANTHROPIC_URL):
        self.api_key = api_key
        self.model = model or DEFAULT_CLAUDE_MODEL
        self.base_url = base_url.rstrip('/')
        self.cache_id = f'claude:{self.model}'

    def complete_json(self, system, user, schema, effort='low'):
        if not self.api_key:
            raise TranslationError(_('Claude : clé d\'API manquante (Préférences du plugin)'))

        headers = {'x-api-key': self.api_key, 'anthropic-version': ANTHROPIC_VERSION}
        payload = {
            'model': self.model,
            'max_tokens': 16000,
            'system': system,
            'output_config': {'effort': effort, 'format': {'type': 'json_schema', 'schema': schema}},
            'messages': [{'role': 'user', 'content': user}],
        }
        if self.model in MODELS_WITH_SERVER_FALLBACK:
            headers['anthropic-beta'] = ANTHROPIC_FALLBACK_BETA
            payload['fallbacks'] = 'default'

        response = request_json(f'{self.base_url}/v1/messages', payload, headers, timeout=300, label=self.label)

        stop_reason = response.get('stop_reason')
        if stop_reason == 'refusal':
            raise TranslationError(_('Claude : requête refusée par le modèle'))
        if stop_reason == 'max_tokens':
            raise TranslationError(_('Claude : réponse tronquée, réduisez la sélection'))

        text = next((block['text'] for block in response.get('content', []) if block.get('type') == 'text'), '')
        return _parse_json(text, self.label)


class OllamaLlm(Llm):
    label = 'Ollama'
    translation_batch_size = 10
    extraction_batch_size = 2

    def __init__(self, model, base_url=OLLAMA_URL):
        self.model = model
        self.base_url = (base_url or OLLAMA_URL).rstrip('/')
        self.cache_id = f'ollama:{model}'

    def complete_json(self, system, user, schema, effort=None):
        if not self.model:
            raise TranslationError(_('Ollama : aucun modèle choisi (Préférences du plugin)'))

        response = request_json(
            f'{self.base_url}/api/chat',
            {
                'model': self.model,
                'stream': False,
                'format': schema,
                'options': {'temperature': 0},
                'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}],
            },
            timeout=600,
            label=self.label,
        )
        return _parse_json(response.get('message', {}).get('content', ''), self.label)


def list_ollama_models(base_url=OLLAMA_URL):
    response = request_json(f'{(base_url or OLLAMA_URL).rstrip("/")}/api/tags', timeout=5, label='Ollama')
    return sorted(model['name'] for model in response.get('models', []))


def _parse_json(raw_json, label):
    try:
        parsed = json.loads(raw_json)
    except (json.JSONDecodeError, TypeError) as error:
        raise TranslationError(_('{service} : réponse JSON inattendue').format(service=_(label))) from error
    if not isinstance(parsed, dict):
        raise TranslationError(_('{service} : réponse JSON inattendue').format(service=_(label)))
    return parsed

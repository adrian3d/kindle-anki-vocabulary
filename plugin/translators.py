import json
import os
import sqlite3
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from contextlib import closing
from dataclasses import dataclass

from calibre_plugins.kindle_vocab_anki.errors import TranslationError
from calibre_plugins.kindle_vocab_anki.i18n import N_, _
from calibre_plugins.kindle_vocab_anki.languages import language_name, localized_name
from calibre_plugins.kindle_vocab_anki.llm import Llm
from calibre_plugins.kindle_vocab_anki.webservice import request_json

DEEPL_FREE_URL = 'https://api-free.deepl.com'
DEEPL_PRO_URL = 'https://api.deepl.com'
DEEPL_TARGET_VARIANTS = {'en': 'EN-GB', 'pt': 'PT-PT'}

WIKDICT_URL = 'https://download.wikdict.com/dictionaries/sqlite/2'
WIKTIONARY_MAX_SENSES = 5

TRANSLATIONS_SCHEMA = {
    'type': 'object',
    'properties': {
        'translations': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {'id': {'type': 'integer'}, 'translation': {'type': 'string'}},
                'required': ['id', 'translation'],
                'additionalProperties': False,
            },
        }
    },
    'required': ['translations'],
    'additionalProperties': False,
}


@dataclass(frozen=True)
class Item:
    key: str
    word: str
    stem: str
    usage: str


class Translator(ABC):
    label = ''
    cache_id = ''
    # Une traduction contextuelle dépend de la phrase : le cache la garde avec elle.
    contextual = True
    batch_size = 1

    # Ce dont le traducteur a besoin avant de traduire, comme un dictionnaire à télécharger.
    def prepare(self, source, target, on_step):
        pass

    @abstractmethod
    def translate(self, items, source, target):
        raise NotImplementedError


class LlmTranslator(Translator):
    def __init__(self, llm: Llm):
        self.llm, self.label, self.cache_id, self.batch_size = llm, llm.label, llm.cache_id, llm.translation_batch_size

    def translate(self, items, source, target):
        response = self.llm.complete_json(_llm_instructions(source, target), _llm_items(items), TRANSLATIONS_SCHEMA)
        return _map_llm_translations(items, response)


class RetryingLlmTranslator(LlmTranslator):
    def translate(self, items, source, target):
        result = super().translate(items, source, target)
        missing = [item for item in items if item.key not in result]
        if len(items) > 1:
            # Les petits modèles locaux ne rendent souvent qu'une partie d'un lot.
            if len(missing) > len(items) / 2:
                self.batch_size = 1
            for item in missing:
                result.update(super().translate([item], source, target))
        return result


class DeepLTranslator(Translator):
    label = 'DeepL'
    cache_id = 'deepl'
    # Le paramètre « context » vaut pour toute la requête : un mot par appel pour garder sa phrase.
    batch_size = 1

    def __init__(self, api_key, base_url=None):
        self.api_key = api_key
        self.base_url = (base_url or (DEEPL_FREE_URL if api_key.endswith(':fx') else DEEPL_PRO_URL)).rstrip('/')

    def translate(self, items, source, target):
        if not self.api_key:
            raise TranslationError(_('DeepL : clé d\'API manquante (Préférences du plugin)'))

        result = {}
        for item in items:
            payload = {
                'text': [item.stem],
                'source_lang': source.upper(),
                'target_lang': DEEPL_TARGET_VARIANTS.get(target, target.upper()),
            }
            if item.usage:
                payload['context'] = item.usage
            response = request_json(
                f'{self.base_url}/v2/translate',
                payload,
                {'Authorization': f'DeepL-Auth-Key {self.api_key}'},
                label=self.label,
            )
            translation = (response.get('translations') or [{}])[0].get('text', '').strip()
            if translation:
                result[item.key] = translation
        return result


class WiktionaryTranslator(Translator):
    label = N_('Wiktionnaire')
    cache_id = 'wiktionary'
    contextual = False
    batch_size = 200

    def __init__(self, dictionaries_dir, base_url=WIKDICT_URL):
        self.dictionaries_dir = str(dictionaries_dir)
        self.base_url = base_url.rstrip('/')

    def dictionary_path(self, source, target):
        return os.path.join(self.dictionaries_dir, f'{source}-{target}.sqlite3')

    def prepare(self, source, target, on_step):
        if os.path.exists(self.dictionary_path(source, target)):
            return
        on_step(_('Téléchargement du dictionnaire {source} → {target}…').format(
            source=localized_name(source), target=localized_name(target)))
        self.download(source, target)

    def translate(self, items, source, target):
        path = self.dictionary_path(source, target)
        if not os.path.exists(path):
            self.download(source, target)

        result = {}
        with closing(sqlite3.connect(f'file:{path}?mode=ro', uri=True)) as conn:
            for item in items:
                translation = self._lookup(conn, item)
                if translation:
                    result[item.key] = translation
        return result

    def download(self, source, target):
        path = self.dictionary_path(source, target)
        url = f'{self.base_url}/{source}-{target}.sqlite3'
        os.makedirs(self.dictionaries_dir, exist_ok=True)
        partial_path = path + '.part'
        try:
            with urllib.request.urlopen(url, timeout=120) as response, open(partial_path, 'wb') as output:
                while chunk := response.read(1 << 16):
                    output.write(chunk)
        except urllib.error.HTTPError as error:
            _remove(partial_path)
            if error.code == 404:
                raise TranslationError(_('Wiktionnaire : pas de dictionnaire {source} → {target}').format(
                    source=language_name(source), target=language_name(target))) from error
            raise TranslationError(_('Wiktionnaire : téléchargement impossible (HTTP {code})').format(code=error.code)) from error
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as error:
            _remove(partial_path)
            raise TranslationError(_('Wiktionnaire : téléchargement impossible ({error})').format(error=error)) from error
        os.replace(partial_path, path)

    @staticmethod
    def _lookup(conn, item):
        candidates = dict.fromkeys([item.stem, item.stem.lower(), item.word, item.word.lower()])
        for candidate in candidates:
            row = conn.execute(
                'SELECT trans_list FROM simple_translation WHERE written_rep = ? ORDER BY rel_importance DESC',
                (candidate,),
            ).fetchone()
            if row and row[0]:
                return ', '.join(row[0].split(' | ')[:WIKTIONARY_MAX_SENSES])
        return None


class TranslationRun:
    def __init__(self, translator: Translator, cache, target):
        self.translator, self.cache, self.target = translator, cache, target
        # Reste lisible après une erreur : les langues déjà traduites sont acquises.
        self.translated = {}

    def translate(self, words, on_progress, on_step, should_cancel):
        groups, offset = {}, 0
        for word in words:
            groups.setdefault(word.lang, []).append(Item(word.key, word.word, word.stem, word.usage))

        for lang, items in groups.items():
            self.translator.prepare(lang, self.target, on_step)
            on_step(_('Traduction en cours…'))
            self.translated.update(translate_all(
                self.translator, items, lang, self.target, self.cache,
                lambda done, _total, offset=offset: on_progress(offset + done, len(words)), should_cancel,
            ))
            offset += len(items)


def translate_all(translator, items, source, target, cache, on_progress=None, should_cancel=None):
    result, missing = {}, []
    for item in items:
        cached = cache.get(translator.cache_id, source, target, item.stem, _cache_context(translator, item))
        if cached:
            result[item.key] = cached
        else:
            missing.append(item)

    done = len(result)
    _notify(on_progress, done, len(items))

    while missing:
        if should_cancel and should_cancel():
            break
        batch, missing = missing[:translator.batch_size], missing[translator.batch_size:]
        translated = translator.translate(batch, source, target)
        for item in batch:
            if item.key in translated:
                cache.put(translator.cache_id, source, target, item.stem, _cache_context(translator, item), translated[item.key])
        result.update(translated)
        done += len(batch)
        _notify(on_progress, done, len(items))

    return result


def _llm_instructions(source, target):
    return (
        f'You are a bilingual lexicographer writing flashcards for a {language_name(target)} speaker '
        f'who is learning {language_name(source)} by reading books.\n'
        f'Each item has a word as it appears in a sentence, its dictionary form (lemma) and that sentence. '
        f'Give the {language_name(target)} translation of the lemma in the sense it has in that sentence.\n'
        'Write one to three short equivalents separated by commas, most fitting first. '
        'Translate the lemma, not the inflected form: infinitive for verbs, singular for nouns. '
        'No explanations, no quotes, no trailing period. '
        'Return one translation per item, keeping the item ids.'
    )


def _llm_items(items):
    return json.dumps(
        [{'id': index, 'word': item.word, 'lemma': item.stem, 'sentence': item.usage} for index, item in enumerate(items)],
        ensure_ascii=False,
    )


def _map_llm_translations(items, response):
    result = {}
    for entry in response.get('translations') or []:
        index, translation = entry.get('id'), (entry.get('translation') or '').strip()
        if isinstance(index, int) and 0 <= index < len(items) and translation:
            result[items[index].key] = translation
    return result


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _cache_context(translator, item):
    return item.usage if translator.contextual else ''


def _notify(on_progress, done, total):
    if on_progress:
        on_progress(done, total)

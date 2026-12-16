from datetime import datetime
from types import SimpleNamespace

import pytest

from calibre_plugins.kindle_vocab_anki.cache import TranslationCache
from calibre_plugins.kindle_vocab_anki.glossary import Glossary
from calibre_plugins.kindle_vocab_anki.vocab import Word

DEEPL = SimpleNamespace(cache_id='deepl', contextual=True)
WIKTIONARY = SimpleNamespace(cache_id='wiktionary', contextual=False)


def word(key, stem, usage, book='Dune'):
    lang, text = key.split(':')
    return Word(key, text, stem, lang, usage, book, 'Frank Herbert', datetime(2026, 11, 18), 1)


STENCH = word('en:stench', 'stench', 'A stench rose from the cave.')
BILLOWING = word('en:billowing', 'billow', 'his black kefta billowing around him', 'Siege and Storm')
BANQUISE = word('fr:banquise', 'banquise', 'La banquise craquait.', 'Vers le Pôle')


@pytest.fixture
def glossary(tmp_path):
    glossary = Glossary(TranslationCache(tmp_path / 'cache.sqlite3'))
    glossary.show([STENCH, BILLOWING, BANQUISE])
    return glossary


def test_it_takes_from_the_cache_the_translations_of_the_source_for_the_sentence(glossary):
    glossary.cache.put('deepl', 'en', 'fr', 'stench', STENCH.usage, 'puanteur')
    glossary.cache.put('deepl', 'en', 'fr', 'billow', 'another sentence', 'onduler')
    glossary.cache.put('deepl', 'en', 'de', 'billow', BILLOWING.usage, 'wogen')
    glossary.cache.put('wiktionary', 'en', 'fr', 'billow', '', 'ondoyer')

    glossary.fill_from_cache(DEEPL, 'fr')

    assert glossary.translations == {'en:stench': 'puanteur'}

    glossary.fill_from_cache(WIKTIONARY, 'fr')

    assert glossary.translations == {'en:stench': 'puanteur', 'en:billowing': 'ondoyer'}
    assert (glossary.translation('en:billowing'), glossary.translation('fr:banquise')) == ('ondoyer', '')


def test_the_cache_never_replaces_a_translation_already_shown(glossary):
    glossary.cache.put('wiktionary', 'en', 'fr', 'stench', '', 'puanteur')
    glossary.set_translation('en:stench', 'odeur')

    glossary.fill_from_cache(WIKTIONARY, 'fr')

    assert glossary.translation('en:stench') == 'odeur'


def test_it_lists_the_words_still_to_translate(glossary):
    glossary.record({'en:stench': 'puanteur'})
    words = [STENCH, BILLOWING, BANQUISE]

    assert glossary.to_translate(words, 'fr', replace=False) == [BILLOWING]
    assert glossary.to_translate(words, 'fr', replace=True) == [STENCH, BILLOWING]
    assert glossary.to_translate(words, 'de', replace=False) == [BILLOWING, BANQUISE]
    assert glossary.to_translate([], 'fr', replace=True) == []


def test_it_makes_a_note_of_each_translated_word_and_counts_the_others(glossary):
    glossary.record({'en:stench': 'puanteur', 'en:billowing': ''})

    notes, skipped = glossary.notes([STENCH, BILLOWING, BANQUISE])

    assert [(note.key, note.word, note.translation) for note in notes] == [('en:stench', 'stench', 'puanteur')]
    assert skipped == 2
    assert glossary.count_translated([STENCH, BILLOWING, BANQUISE]) == 1


def test_translations_outlive_a_change_of_filter_but_not_a_change_of_language(glossary):
    glossary.record({'en:stench': 'puanteur'})

    glossary.show([BANQUISE])

    assert list(glossary.words) == ['fr:banquise']
    assert glossary.translation('en:stench') == 'puanteur'

    glossary.forget_translations()

    assert glossary.translations == {}

from calibre_plugins.kindle_vocab_anki.cache import TranslationCache


def test_it_keeps_a_translation_per_source_language_pair_word_and_sentence(tmp_path):
    cache = TranslationCache(tmp_path / 'cache.sqlite3')

    cache.put('deepl', 'en', 'fr', 'stench', 'A stench rose from the cave.', 'puanteur')
    cache.put('deepl', 'en', 'fr', 'stench', '', 'odeur')
    cache.put('wiktionary', 'en', 'fr', 'stench', '', 'relent')

    assert cache.get('deepl', 'en', 'fr', 'stench', 'A stench rose from the cave.') == 'puanteur'
    assert cache.get('deepl', 'en', 'fr', 'stench') == 'odeur'
    assert cache.get('wiktionary', 'en', 'fr', 'stench') == 'relent'
    assert cache.get('deepl', 'en', 'fr', 'stench', 'Another sentence.') is None
    assert cache.get('deepl', 'en', 'de', 'stench') is None
    assert cache.get('deepl', 'fr', 'fr', 'stench') is None
    assert cache.get('deepl', 'en', 'fr', 'billow') is None


def test_a_new_translation_replaces_the_previous_one_and_survives_a_restart(tmp_path):
    cache = TranslationCache(tmp_path / 'cache.sqlite3')
    cache.put('deepl', 'en', 'fr', 'stench', 'A stench rose.', 'odeur')

    cache.put('deepl', 'en', 'fr', 'stench', 'A stench rose.', 'puanteur')

    assert TranslationCache(tmp_path / 'cache.sqlite3').get('deepl', 'en', 'fr', 'stench', 'A stench rose.') == 'puanteur'


def test_it_loads_a_language_pair_at_once_by_word_and_sentence(tmp_path):
    cache = TranslationCache(tmp_path / 'cache.sqlite3')
    cache.put('deepl', 'en', 'fr', 'stench', 'A stench rose.', 'puanteur')
    cache.put('deepl', 'en', 'fr', 'billow', '', 'onduler')
    cache.put('deepl', 'en', 'de', 'stench', '', 'Gestank')

    assert cache.load('deepl', 'en', 'fr') == {
        ('stench', cache.context_key('A stench rose.')): 'puanteur',
        ('billow', ''): 'onduler',
    }
    assert cache.load('claude', 'en', 'fr') == {}
    assert cache.context_key('') == '' and len(cache.context_key('A stench rose.')) == 40

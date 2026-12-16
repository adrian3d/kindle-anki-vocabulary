from calibre_plugins.kindle_vocab_anki.notes import make_vocabulary_note


class Glossary:
    def __init__(self, cache):
        self.cache, self.words, self.translations = cache, {}, {}

    def show(self, words):
        self.words = {word.key: word for word in words}

    def forget_translations(self):
        self.translations.clear()

    def fill_from_cache(self, translator, target):
        for lang in {word.lang for word in self.words.values()}:
            cached = self.cache.load(translator.cache_id, lang, target)
            for word in self.words.values():
                context = self.cache.context_key(word.usage) if translator.contextual else ''
                if word.lang == lang and (word.stem, context) in cached:
                    self.translations.setdefault(word.key, cached[(word.stem, context)])

    def translation(self, key):
        return self.translations.get(key, '')

    def set_translation(self, key, translation):
        self.translations[key] = translation

    def record(self, translated):
        self.translations.update(translated)

    def to_translate(self, words, target, replace):
        return [word for word in words if word.lang != target and (replace or not self.translations.get(word.key))]

    def count_translated(self, words):
        return sum(1 for word in words if self.translations.get(word.key))

    def notes(self, words):
        notes = [make_vocabulary_note(word, self.translations[word.key]) for word in words if self.translations.get(word.key)]
        return notes, len(words) - len(notes)

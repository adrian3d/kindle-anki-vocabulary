import hashlib
import re
from dataclasses import dataclass, field

from calibre_plugins.kindle_vocab_anki.flashcards import KIND_LABELS


@dataclass(frozen=True)
class Note:
    key: str
    word: str
    translation: str
    sentence: str = ''
    highlight: str = ''
    book: str = ''
    tags: tuple = field(default_factory=tuple)
    note: str = ''
    passage: bool = False
    lang: str = ''
    audio: str = ''


def make_tag(text):
    return re.sub(r'[^\w-]+', '-', text.strip().lower()).strip('-')[:60]


def make_vocabulary_note(word, translation):
    return Note(word.key, word.stem, translation, word.usage, word.word, word.book,
                ('kindle', word.lang, make_tag(word.book)), lang=word.lang)


def make_quote_note(passage):
    return Note(
        'passage:' + hashlib.sha1(passage.text.encode('utf-8')).hexdigest(), passage.text, '',
        book=passage.book, tags=('kindle', 'surlignage', make_tag(passage.book)),
        note=' — '.join([*passage.notes, passage.reference]), passage=True,
    )


def make_flashcard_note(card, front, back, remark):
    return Note(
        f'highlight:{front.lower()}', front, back, card.sentence, card.excerpt, card.book,
        # L'étiquette garde le libellé français, quelle que soit la langue de l'interface : elle ne change pas d'un export à l'autre.
        ('kindle', 'surlignage', KIND_LABELS[card.kind].lower(), make_tag(card.book)),
        remark, lang=card.language,
    )

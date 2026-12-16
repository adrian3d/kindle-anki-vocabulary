import hashlib
import json
import re
from dataclasses import asdict, dataclass

from calibre_plugins.kindle_vocab_anki.i18n import N_

KINDS = ('vocabulary', 'expression')
KIND_LABELS = {'vocabulary': N_('Vocabulaire'), 'expression': N_('Tournure')}
MAX_CARDS_PER_PASSAGE = 5
# Le prompt demande 6 mots au plus : la marge garde les tournures longues mais légitimes.
MAX_FRONT_WORDS = 8
PLACEHOLDERS = {'somebody', 'someone', 'something', "somebody's", "someone's", "one's", 'oneself'}

SCHEMA = {
    'type': 'object',
    'properties': {
        'cards': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {
                    'passage_id': {'type': 'integer'},
                    'language': {'type': 'string'},
                    'kind': {'type': 'string', 'enum': list(KINDS)},
                    'excerpt': {'type': 'string'},
                    'front': {'type': 'string'},
                    'back': {'type': 'string'},
                    'note': {'type': 'string'},
                },
                'required': ['passage_id', 'language', 'kind', 'excerpt', 'front', 'back', 'note'],
                'additionalProperties': False,
            },
        }
    },
    'required': ['cards'],
    'additionalProperties': False,
}


@dataclass(frozen=True)
class Flashcard:
    kind: str
    excerpt: str
    front: str
    back: str
    note: str
    sentence: str
    book: str
    language: str = ''


def instructions(language):
    return (
        f'You write flashcards that help a native {language} speaker learn the language of the passages below. '
        'They read novels and essays at an upper-intermediate level and highlighted these passages. A card is worth '
        'making only when memorizing its front teaches them something they will meet again when reading, or can reuse '
        'when they speak or write that language.\n'
        'Each passage is a Kindle highlight: it may start or end in the middle of a sentence. Only work on words whose '
        'meaning is clear from the passage; skip a cut-off fragment at its edges.\n'
        f'Pick at most {MAX_CARDS_PER_PASSAGE} cards per passage, often fewer, none when nothing qualifies:\n'
        '- "vocabulary": an uncommon, literary or precise word, or a phrasal verb, that a reader at this level may not '
        'know.\n'
        '- "expression": an idiom, a collocation, or a reusable turn of phrase or sentence pattern '
        '(for example "so much as", "it took everything in me not to ...", "all he did was ...").\n'
        'Skip:\n'
        '- what an upper-intermediate reader already knows (for example "claim", "order dinner", '
        '"less than a week later", "who is it for?");\n'
        '- literal phrases made of words a card could teach one by one: make the card for the precise word instead. '
        'From "he rummaged through the cluttered drawer", make "rummage through" and "cluttered", not '
        '"rummage through the cluttered drawer";\n'
        '- proper nouns (people, places, ships, creatures) and words invented by the author;\n'
        '- whole sentences or clauses, and any card that contains another one.\n'
        'For each card:\n'
        '- "language": the ISO 639-1 code of the language of the passage, for example "en".\n'
        '- "excerpt": the words the card is about, copied character for character from the passage. Take the whole '
        'unit: never cut an idiom or a collocation in the middle, never stop before the noun of a verb or an adjective.\n'
        '- "front": what the learner will memorize: the excerpt rewritten as a dictionary entry, still in the language '
        'of the passage. Never translate it: every word comes from the excerpt or is a placeholder. Lowercase except '
        'proper nouns, at most 6 words. For a word, its dictionary form (infinitive, singular). For an expression, the '
        'base form of the verb, with "somebody", "something", "one\'s" or "..." in place of the subject (even a name), '
        'the pronouns and the other variable parts, for example "haul somebody back". Keep negations and every word '
        'that changes the meaning. No grammatical label such as "(verb)".\n'
        f'- "back": what a fluent translator would write in {language} for this sense: one to three natural and '
        'complete equivalents, separated by commas, not a word-for-word gloss. Use "..." only where the front has it.\n'
        f'- "note": one short sentence in {language} that helps the learner use the front correctly: its nuance against '
        'a more common synonym, its register, or the preposition or object it takes. An empty string when there is '
        'nothing such to say; never just name the category ("idiom", "common expression").\n'
        f'"back" and "note" are written in {language}, never in the language of the passage; "excerpt" and "front" '
        f'stay in the language of the passage. Ignore passages already written in {language}. Keep the passage ids.\n'
        'Example: from "I couldn\'t bring myself to look at him, so I bit back a retort and stalked out of the hall.", '
        'good cards are excerpt "couldn\'t bring myself to" with front "can\'t bring oneself to ...", excerpt '
        '"bit back a retort" with front "bite back a retort", and excerpt "stalked out" with front "stalk out"; '
        '"look at him" is too basic. Bad fronts: "I bit back a retort" (keeps the subject and the tense), '
        '"can\'t bring" (cuts the pattern), "so I bit back a retort and stalked out of the hall" (a whole clause), '
        'or a translated front.'
    )


class _KnownCards:
    def __init__(self, cache, llm, language, target):
        self.cache, self.target = cache, target
        self.provider = f'extract:{llm.cache_id}:{_digest(instructions(language))[:12]}'

    def get(self, passage):
        cached = self.cache.get(self.provider, '', self.target, _digest(passage.text))
        if cached is None:
            return None
        # Le titre vient du passage et non du cache : il a pu être nettoyé depuis l'analyse.
        return [Flashcard(**{**card, 'book': passage.book}) for card in json.loads(cached)]

    def put(self, passage, cards):
        self.cache.put(self.provider, '', self.target, _digest(passage.text), '', json.dumps([asdict(card) for card in cards]))


def extract_flashcards(llm, passages, target, language, cache, on_progress=None, should_cancel=None, refresh=False):
    passages = [passage for passage in passages if passage.text]
    known = _KnownCards(cache, llm, language, target)
    cards_by_passage = {} if refresh else {
        index: cards for index, passage in enumerate(passages) if (cards := known.get(passage)) is not None
    }
    missing = [index for index in range(len(passages)) if index not in cards_by_passage]
    done = len(passages) - len(missing)
    _notify(on_progress, done, len(passages))

    for start in range(0, len(missing), llm.extraction_batch_size):
        if should_cancel and should_cancel():
            break
        batch = {index: passages[index] for index in missing[start:start + llm.extraction_batch_size]}
        extracted = _ask(llm, language, batch)
        for index, cards in extracted.items():
            known.put(batch[index], cards)
        cards_by_passage.update(extracted)
        done += len(batch)
        _notify(on_progress, done, len(passages))

    return _without_overlaps(cards_by_passage)


def _ask(llm, language, batch):
    user = json.dumps([{'id': index, 'passage': passage.text} for index, passage in batch.items()], ensure_ascii=False)
    response = llm.complete_json(instructions(language), user, SCHEMA, effort='medium')

    extracted = {index: [] for index in batch}
    for entry in response.get('cards') or []:
        index = entry.get('passage_id')
        card = _make_card(entry, batch[index]) if index in extracted else None
        if card and len(extracted[index]) < MAX_CARDS_PER_PASSAGE:
            extracted[index].append(card)
    return extracted


def _without_overlaps(cards_by_passage):
    kept = []
    for index in sorted(cards_by_passage):
        for card in cards_by_passage[index]:
            if not any(_overlaps(card, other) for other in kept):
                kept.append(card)
    return kept


def _overlaps(card, other):
    if card.front.lower() == other.front.lower():
        return True
    excerpt, other_excerpt = f' {" ".join(_words(card.excerpt))} ', f' {" ".join(_words(other.excerpt))} '
    return excerpt in other_excerpt or other_excerpt in excerpt


def _make_card(entry, passage):
    excerpt, front, back = ((entry.get(key) or '').strip() for key in ('excerpt', 'front', 'back'))
    if not excerpt or not front or not back or entry.get('kind') not in KINDS:
        return None
    # Un modèle de traduction traduit aussi le recto : un extrait absent du passage trahit une carte inventée.
    if _normalize(excerpt) not in _normalize(passage.text):
        return None
    front = re.sub(r'\s*\([^()]*\)', '', front).strip() or front
    # Le début d'un chapitre en petites capitales arrive en majuscules dans les surlignages.
    if front.isupper():
        front = front.lower()
    if (len(_words(front)) > MAX_FRONT_WORDS or not _comes_from(front, excerpt) or _is_cut_off(back, front)
            or _is_untranslated(front, back)):
        return None
    language = (entry.get('language') or '').strip().lower()[:2]
    return Flashcard(entry['kind'], excerpt, front, back, (entry.get('note') or '').strip(), passage.text, passage.book,
                     language if language.isalpha() else '')


def _comes_from(front, excerpt):
    content = [word for word in _words(front) if len(word) >= 3 and word not in PLACEHOLDERS]
    excerpt_words = _words(excerpt)
    if not content:
        return True
    # Un verbe irrégulier ne garde souvent que sa première lettre (brought → bring, fought → fight).
    if len(content) == 1:
        return any(word[0] == content[0][0] for word in excerpt_words)
    starts = {word[:3] for word in excerpt_words}
    shared = sum(word[:3] in starts for word in content)
    return shared * 2 >= len(content)


def _is_untranslated(front, back):
    return _normalize(front) in (_normalize(part) for part in back.split(','))


def _is_cut_off(back, front):
    return _has_ellipsis(back) and not _has_ellipsis(front)


def _has_ellipsis(text):
    return '...' in text or '…' in text


def _words(text):
    return re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)*", _normalize(text))


def _normalize(text):
    return ' '.join(text.replace('’', "'").replace('‘', "'").split()).casefold()


def _digest(text):
    return hashlib.sha1(text.encode('utf-8')).hexdigest()


def _notify(on_progress, done, total):
    if on_progress:
        on_progress(done, total)

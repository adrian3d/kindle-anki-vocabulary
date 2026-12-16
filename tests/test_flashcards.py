import json
from dataclasses import dataclass

from calibre_plugins.kindle_vocab_anki import flashcards
from calibre_plugins.kindle_vocab_anki.cache import TranslationCache
from calibre_plugins.kindle_vocab_anki.translators import ClaudeTranslator, OllamaTranslator


@dataclass
class Passage:
    text: str | None
    book: str = 'Siege and Storm'


PASSAGES = [
    Passage('If you so much as raise your hands, Ivan will end the tracker.'),
    Passage(None),
    Passage('I willed the dizziness away, shook her off, then stumbled.'),
    Passage('La banquise craquait.', 'Vers le Pôle'),
]


class FakeLlm:
    cache_id = 'fake'
    extraction_batch_size = 2

    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def complete_json(self, system, user, schema, effort=None):
        self.calls.append({'system': system, 'user': json.loads(user), 'schema': schema, 'effort': effort})
        return self.answers.pop(0)


def card(passage_id, kind, front, back, note='', excerpt=None, language='en'):
    return {'passage_id': passage_id, 'language': language, 'kind': kind, 'excerpt': front if excerpt is None else excerpt,
            'front': front, 'back': back, 'note': note}


def test_it_extracts_cards_per_passage_and_keeps_their_sentence(tmp_path):
    llm = FakeLlm([
        {'cards': [
            card(0, 'expression', 'so much as', 'ne serait-ce que', 'Renforce une condition.'),
            card(1, 'vocabulary', 'dizziness', 'vertige', language='EN-gb'),
            card(1, 'vocabulary', 'to stumble', 'trébucher', excerpt='stumbled'),
        ]},
        {'cards': []},
    ])
    progress = []

    cards = flashcards.extract_flashcards(
        llm, PASSAGES, 'fr', 'French', TranslationCache(tmp_path / 'cache.sqlite3'), lambda done, total: progress.append((done, total)),
    )

    assert [(c.kind, c.front, c.back, c.note) for c in cards] == [
        ('expression', 'so much as', 'ne serait-ce que', 'Renforce une condition.'),
        ('vocabulary', 'dizziness', 'vertige', ''),
        ('vocabulary', 'to stumble', 'trébucher', ''),
    ]
    assert cards[1].sentence == 'I willed the dizziness away, shook her off, then stumbled.'
    assert cards[2].excerpt == 'stumbled'
    assert [c.language for c in cards] == ['en', 'en', 'en']
    assert cards[0].book == 'Siege and Storm'
    assert progress == [(0, 3), (2, 3), (3, 3)]
    assert [entry['id'] for entry in llm.calls[0]['user']] == [0, 1]
    assert llm.calls[1]['user'] == [{'id': 2, 'passage': 'La banquise craquait.'}]
    assert llm.calls[0]['effort'] == 'medium'
    assert 'native French speaker' in llm.calls[0]['system']


def test_it_drops_invalid_duplicate_and_excess_cards(tmp_path):
    llm = FakeLlm([{'cards': [
        card(0, 'vocabulary', 'Stench', 'puanteur'),
        card(0, 'vocabulary', 'stench', 'odeur'),
        card(0, 'grammar', 'x', 'y'),
        card(0, 'vocabulary', '', 'vide'),
        card(9, 'vocabulary', 'ghost', 'fantôme'),
        *[card(0, 'vocabulary', word, 'mot') for word in ['wafting', 'rotting', 'damp', 'cellar', 'keep', 'old']],
    ]}])
    passage = Passage('free of that rotting stench wafting from the damp cellar of the old keep')

    cards = flashcards.extract_flashcards(llm, [passage], 'fr', 'French', TranslationCache(tmp_path / 'c.sqlite3'))

    assert [c.front for c in cards] == ['Stench', 'wafting', 'rotting', 'damp']


def test_it_drops_cards_whose_excerpt_is_not_in_the_passage(tmp_path):
    llm = FakeLlm([{'cards': [
        card(0, 'vocabulary', 'tirer péniblement', 'inspirer profondément', excerpt='tirer péniblement'),
        card(0, 'expression', 'draw in a sharp breath', 'inspirer brusquement', excerpt='DREW IN  a sharp breath'),
        card(0, 'expression', "can't help ...", 'ne pas pouvoir s’empêcher de', excerpt="couldn't help"),
    ]}])

    cards = flashcards.extract_flashcards(
        llm, [Passage('I drew in a sharp breath and couldn’t help but laugh.')], 'fr', 'French', TranslationCache(tmp_path / 'c.sqlite3'),
    )

    assert [c.front for c in cards] == ['draw in a sharp breath', "can't help ..."]


def test_it_asks_again_on_refresh_and_keeps_the_new_cards(tmp_path):
    cache = TranslationCache(tmp_path / 'cache.sqlite3')
    flashcards.extract_flashcards(FakeLlm([{'cards': [card(0, 'expression', 'so much as', 'ne serait-ce que')]}]),
                                  PASSAGES[:1], 'fr', 'French', cache)

    refreshed = FakeLlm([{'cards': [card(0, 'vocabulary', 'tracker', 'pisteur')]}])
    first = flashcards.extract_flashcards(refreshed, PASSAGES[:1], 'fr', 'French', cache, refresh=True)
    second = flashcards.extract_flashcards(FakeLlm([]), PASSAGES[:1], 'fr', 'French', cache)

    assert len(refreshed.calls) == 1
    assert [c.front for c in first] == [c.front for c in second] == ['tracker']


def test_it_asks_again_when_the_prompt_changes(tmp_path, monkeypatch):
    cache = TranslationCache(tmp_path / 'cache.sqlite3')
    answer = {'cards': [card(0, 'expression', 'so much as', 'ne serait-ce que')]}
    flashcards.extract_flashcards(FakeLlm([answer]), PASSAGES[:1], 'fr', 'French', cache)
    monkeypatch.setattr(flashcards, 'instructions', lambda language: f'New prompt for {language}')

    again = FakeLlm([answer])
    flashcards.extract_flashcards(again, PASSAGES[:1], 'fr', 'French', cache)

    assert len(again.calls) == 1


def test_it_never_asks_twice_for_the_same_passage_and_stops_on_cancel(tmp_path):
    cache = TranslationCache(tmp_path / 'cache.sqlite3')
    answer = {'cards': [card(0, 'expression', 'so much as', 'ne serait-ce que')]}
    first = FakeLlm([answer])
    flashcards.extract_flashcards(first, PASSAGES[:1], 'fr', 'French', cache)

    second = FakeLlm([{'cards': []}])
    cards = flashcards.extract_flashcards(second, PASSAGES, 'fr', 'French', cache, should_cancel=lambda: bool(second.calls))

    assert [c.front for c in cards] == ['so much as']
    assert [[entry['id'] for entry in call['user']] for call in second.calls] == [[1, 2]]


def test_claude_and_ollama_serve_the_extraction_schema(fake_server, tmp_path):
    answer = json.dumps({'cards': [card(0, 'vocabulary', 'stench', 'puanteur')]})
    fake_server.queue(200, {'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': answer}]})
    fake_server.queue(200, {'message': {'content': answer}})
    passages = [Passage('free of that rotting stench')]

    claude = flashcards.extract_flashcards(ClaudeTranslator('sk', base_url=fake_server.url), passages, 'fr', 'French', TranslationCache(tmp_path / 'a.sqlite3'))
    ollama = flashcards.extract_flashcards(OllamaTranslator('gemma', fake_server.url), passages, 'fr', 'French', TranslationCache(tmp_path / 'b.sqlite3'))

    assert claude == ollama
    assert claude[0].front == 'stench'
    assert fake_server.requests[0]['body']['output_config'] == {'effort': 'medium', 'format': {'type': 'json_schema', 'schema': flashcards.SCHEMA}}
    assert fake_server.requests[1]['body']['format'] == flashcards.SCHEMA


def test_it_drops_translated_fronts_but_keeps_reshaped_and_irregular_ones(tmp_path):
    llm = FakeLlm([{'cards': [
        card(0, 'expression', 'fermer la porte', 'fermer la porte derrière soi', excerpt='closing the door behind him'),
        card(0, 'expression', 'plier et déplier les plis', 'plier et déplier', excerpt='pleating and unpleating the folds'),
        card(0, 'expression', 'close the door behind somebody', 'fermer la porte derrière soi', excerpt='closing the door behind him'),
        card(0, 'vocabulary', 'pleat', 'plisser', excerpt='pleating'),
        card(0, 'vocabulary', 'bring', 'apporter', excerpt='brought'),
    ]}])
    passage = Passage('She brought tea, pleating and unpleating the folds of her kefta, closing the door behind him.')

    cards = flashcards.extract_flashcards(llm, [passage], 'fr', 'French', TranslationCache(tmp_path / 'c.sqlite3'))

    assert [c.front for c in cards] == ['close the door behind somebody', 'pleat', 'bring']


def test_it_drops_long_fronts_and_cut_off_backs_and_lowers_capitals(tmp_path):
    passage = Passage("LESS THAN A WEEK LATER, he might have been threatening to carve me up. I've kept my end of the "
                      "bargain. She's still unharmed. But perhaps that isn't")
    llm = FakeLlm([{'cards': [
        card(0, 'expression', "I've kept my end of the bargain. She's still unharmed. But perhaps that isn't", 'promesse tenue'),
        card(0, 'expression', 'carve somebody up', 'menacer de me...', excerpt='carve me up'),
        card(0, 'expression', 'LESS THAN A WEEK LATER', "moins d'une semaine plus tard"),
        card(0, 'expression', "keep one's end of the bargain", 'tenir parole', excerpt="kept my end of the bargain"),
    ]}])

    cards = flashcards.extract_flashcards(llm, [passage], 'fr', 'French', TranslationCache(tmp_path / 'c.sqlite3'))

    assert [(c.front, c.excerpt) for c in cards] == [
        ('less than a week later', 'LESS THAN A WEEK LATER'),
        ("keep one's end of the bargain", 'kept my end of the bargain'),
    ]


def test_it_drops_untranslated_cards_and_translated_single_words(tmp_path):
    llm = FakeLlm([{'cards': [
        card(0, 'vocabulary', 'ramener', 'ramener', excerpt='hauling me back'),
        card(0, 'vocabulary', 'silhouette', 'contour, silhouette'),
        card(0, 'vocabulary', 'fight (verb)', 'se battre', excerpt='fought'),
    ]}])
    passage = Passage('Ivan was hauling me back while they fought, a silhouette against the hatch.')

    cards = flashcards.extract_flashcards(llm, [passage], 'fr', 'French', TranslationCache(tmp_path / 'c.sqlite3'))

    assert [c.front for c in cards] == ['fight']


def test_it_keeps_one_card_per_excerpt_even_across_passages(tmp_path):
    llm = FakeLlm([{'cards': [
        card(0, 'expression', "keep one's end of the bargain", 'tenir parole', excerpt='kept my end of the bargain'),
        card(0, 'expression', 'haul somebody back', 'ramener de force', excerpt='hauling me back'),
        card(0, 'vocabulary', 'haul back', 'ramener', excerpt='hauling me back'),
        card(1, 'expression', "keep one's end", 'respecter', excerpt='kept my end'),
        card(1, 'vocabulary', 'bargain', 'marché'),
    ]}])
    passages = [Passage("I've kept my end of the bargain, Ivan said, hauling me back."), Passage("I've kept my end. A bargain")]

    cards = flashcards.extract_flashcards(llm, passages, 'fr', 'French', TranslationCache(tmp_path / 'c.sqlite3'))

    assert [c.front for c in cards] == ["keep one's end of the bargain", 'haul somebody back']


def test_cached_cards_take_the_current_book_title(tmp_path):
    cache = TranslationCache(tmp_path / 'cache.sqlite3')
    answer = {'cards': [card(0, 'expression', 'so much as', 'ne serait-ce que')]}
    flashcards.extract_flashcards(FakeLlm([answer]), [Passage(PASSAGES[0].text, 'Siege_and_Storm')], 'fr', 'French', cache)

    cards = flashcards.extract_flashcards(FakeLlm([]), PASSAGES[:1], 'fr', 'French', cache)

    assert cards[0].book == 'Siege and Storm'


def test_it_asks_nothing_when_cancelled_before_the_first_batch(tmp_path):
    llm, progress = FakeLlm([]), []

    cards = flashcards.extract_flashcards(llm, PASSAGES, 'fr', 'French', TranslationCache(tmp_path / 'c.sqlite3'),
                                          lambda done, total: progress.append((done, total)), should_cancel=lambda: True)

    assert cards == [] and llm.calls == [] and progress == [(0, 3)]


def test_it_keeps_a_front_made_of_short_words_only(tmp_path):
    llm = FakeLlm([{'cards': [card(0, 'expression', 'go on', 'continuer', excerpt='went on')]}])

    cards = flashcards.extract_flashcards(llm, [Passage('She went on as if nothing had happened.')], 'fr', 'French',
                                          TranslationCache(tmp_path / 'c.sqlite3'))

    assert [(c.front, c.excerpt) for c in cards] == [('go on', 'went on')]

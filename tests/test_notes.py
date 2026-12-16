import hashlib
from datetime import datetime

from calibre_plugins.kindle_vocab_anki import i18n
from calibre_plugins.kindle_vocab_anki.clippings import Passage
from calibre_plugins.kindle_vocab_anki.flashcards import Flashcard
from calibre_plugins.kindle_vocab_anki.notes import Note, make_flashcard_note, make_quote_note, make_tag, make_vocabulary_note
from calibre_plugins.kindle_vocab_anki.vocab import Word


def test_a_looked_up_word_becomes_a_card_of_its_dictionary_form():
    word = Word('en:billowing', 'billowing', 'billow', 'en', 'his black kefta billowing around him',
                'Siege and Storm', 'Leigh Bardugo', datetime(2026, 11, 18), 1)

    assert make_vocabulary_note(word, 'onduler') == Note(
        'en:billowing', 'billow', 'onduler', 'his black kefta billowing around him', 'billowing', 'Siege and Storm',
        ('kindle', 'en', 'siege-and-storm'), lang='en',
    )


def test_a_highlight_becomes_a_quote_card_with_its_notes_and_reference():
    passage = Passage('Dune (Frank Herbert)', '12', 2787, 2788, datetime(2025, 12, 31, 10, 31), "La peur tue l'esprit.", ['À relire'])

    assert make_quote_note(passage) == Note(
        'passage:' + hashlib.sha1("La peur tue l'esprit.".encode('utf-8')).hexdigest(), "La peur tue l'esprit.", '',
        book='Dune (Frank Herbert)', tags=('kindle', 'surlignage', 'dune-frank-herbert'),
        note='À relire — p. 12 · emp. 2787-2788 · 31/12/2025', passage=True,
    )


def test_an_extracted_flashcard_keeps_its_passage_and_takes_the_reviewed_texts():
    card = Flashcard('expression', 'so much as', 'so much as', 'ne serait-ce que', 'Renforce.',
                     'If you so much as raise your hands.', 'Siege and Storm', 'en')

    assert make_flashcard_note(card, 'So Much As', 'pour peu que', 'soutenu') == Note(
        'highlight:so much as', 'So Much As', 'pour peu que', 'If you so much as raise your hands.', 'so much as',
        'Siege and Storm', ('kindle', 'surlignage', 'tournure', 'siege-and-storm'), 'soutenu', lang='en',
    )


def test_the_tags_do_not_follow_the_language_of_the_interface():
    card = Flashcard('vocabulary', 'stench', 'stench', 'puanteur', '', 'that rotting stench', 'Dune')
    i18n.set_language('en')
    try:
        tags = make_flashcard_note(card, 'stench', 'puanteur', '').tags
    finally:
        i18n.set_language('fr')

    assert tags == ('kindle', 'surlignage', 'vocabulaire', 'dune')


def test_a_tag_is_made_of_lowercase_words_joined_by_dashes():
    assert make_tag('Siege and Storm (Leigh Bardugo)') == 'siege-and-storm-leigh-bardugo'
    assert make_tag('  Vers le Pôle !  ') == 'vers-le-pôle'
    assert make_tag('x' * 80) == 'x' * 60
    assert make_tag('…') == ''

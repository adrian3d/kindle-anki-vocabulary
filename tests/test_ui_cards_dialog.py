import pytest

pytest.importorskip('PyQt6.QtWidgets')

from qt.core import Qt

from calibre_plugins.kindle_vocab_anki import i18n
from calibre_plugins.kindle_vocab_anki.flashcards import Flashcard
from workbench import cell, column, labels, rows, set_checked

SIEGE = 'Siege and Storm (Leigh Bardugo)'
CARDS = [
    Flashcard('expression', 'so much as', 'so much as', 'ne serait-ce que', 'Renforce une condition.',
              'If you so much as raise your hands.', SIEGE, 'en'),
    Flashcard('vocabulary', 'stumbled', 'stumble', 'trébucher', '', 'I shook her off, then stumbled.', SIEGE, 'en'),
    Flashcard('vocabulary', 'craquait', 'craquer', 'to crack', '', 'La banquise craquait.', 'Vers le Pôle'),
]


def summary(notes):
    return [(note.key, note.word, note.translation, note.sentence, note.highlight, note.book, note.tags, note.note, note.lang)
            for note in notes]


def test_it_shows_the_extracted_cards_for_review(bench):
    review = bench.cards_dialog(CARDS)

    assert rows(review.table, 'Type', 'Recto', 'Verso', 'Remarque', 'Passage') == [
        ('Tournure', 'so much as', 'ne serait-ce que', 'Renforce une condition.', 'If you so much as raise your hands.'),
        ('Vocabulaire', 'stumble', 'trébucher', '', 'I shook her off, then stumbled.'),
        ('Vocabulaire', 'craquer', 'to crack', '', 'La banquise craquait.'),
    ]
    assert ('3 carte(s) : 2 de vocabulaire, 1 tournure(s). Décochez celles à écarter ; recto, verso et remarque sont '
            'modifiables.') in labels(review)
    assert cell(review.table, 0, 'Recto').flags() & Qt.ItemFlag.ItemIsEditable
    assert not cell(review.table, 0, 'Passage').flags() & Qt.ItemFlag.ItemIsEditable


def test_it_makes_a_note_of_each_checked_card(bench):
    review = bench.cards_dialog(CARDS)

    assert summary(review.notes()) == [
        ('highlight:so much as', 'so much as', 'ne serait-ce que', 'If you so much as raise your hands.', 'so much as',
         SIEGE, ('kindle', 'surlignage', 'tournure', 'siege-and-storm-leigh-bardugo'), 'Renforce une condition.', 'en'),
        ('highlight:stumble', 'stumble', 'trébucher', 'I shook her off, then stumbled.', 'stumbled',
         SIEGE, ('kindle', 'surlignage', 'vocabulaire', 'siege-and-storm-leigh-bardugo'), '', 'en'),
        ('highlight:craquer', 'craquer', 'to crack', 'La banquise craquait.', 'craquait',
         'Vers le Pôle', ('kindle', 'surlignage', 'vocabulaire', 'vers-le-pôle'), '', ''),
    ]
    assert review.export_bar.collect_notes() == (review.notes(), 0)
    assert not review.export_bar.reverse.isHidden() and not review.export_bar.audio.isHidden()


def test_it_exports_the_cards_as_edited_and_leaves_out_the_unchecked_or_emptied_ones(bench):
    review = bench.cards_dialog(CARDS)

    set_checked(review.table, 0, False)
    cell(review.table, 1, 'Recto').setText(' Stumble over ')
    cell(review.table, 1, 'Verso').setText(' buter sur ')
    cell(review.table, 1, 'Remarque').setText(' familier ')
    cell(review.table, 2, 'Verso').setText('  ')

    assert summary(review.notes()) == [
        ('highlight:stumble over', 'Stumble over', 'buter sur', 'I shook her off, then stumbled.', 'stumbled',
         SIEGE, ('kindle', 'surlignage', 'vocabulaire', 'siege-and-storm-leigh-bardugo'), 'familier', 'en'),
    ]


def test_each_card_keeps_its_passage_when_the_table_is_sorted(bench):
    review = bench.cards_dialog(CARDS)

    review.table.sortItems(column(review.table, 'Recto'), Qt.SortOrder.AscendingOrder)

    assert [(note.word, note.book, note.highlight) for note in review.notes()] == [
        ('craquer', 'Vers le Pôle', 'craquait'), ('so much as', SIEGE, 'so much as'), ('stumble', SIEGE, 'stumbled'),
    ]


def test_the_kind_is_shown_in_the_interface_language_but_tagged_in_french(bench):
    i18n.set_language('en')

    review = bench.cards_dialog(CARDS)

    assert [kind for (kind,) in rows(review.table, 'Type')] == ['Expression', 'Vocabulary', 'Vocabulary']
    assert [note.tags[2] for note in review.notes()] == ['tournure', 'vocabulaire', 'vocabulaire']

# Kindle Vocab to Anki

**English** · [Français](README.fr.md)

A [calibre](https://calibre-ebook.com/) plugin that turns the vocabulary and highlights of a Kindle into
[Anki](https://apps.ankiweb.net/) cards.

It reads two files from the e-reader:

- `system/vocabulary/vocab.db`: the words looked up in the dictionary, with the sentence they appear in;
- `documents/My Clippings.txt`: highlights and notes.

## Features

**Vocabulary tab**

- filters by language, book, date range and search; sortable columns;
- translation of the checked words into the language of your choice, from four sources;
- translations can be edited by hand and are cached.

**Highlights tab**

- filters by book and date range, selection with checkboxes;
- copy or export as Markdown;
- "quote" cards: the passage on the front, the book, the note and the reference on the back;
- AI extraction of interesting vocabulary and turns of phrase, with a review before export; every analyzed passage
  is cached, and the "Analyze already analyzed passages again" box forces a new analysis.

**Exports**

| Destination | Details |
|---|---|
| `.apkg` file | Anki package with its own note type, cards in one direction or both |
| `.csv` file | Text that Anki can import, with deck, tags and an ID that prevents duplicates |
| Phone (USB) | Copied with `adb`, then the import is confirmed automatically in AnkiDroid |
| AnkiWeb | Added straight to the online collection, without going through the phone |

Every note has a stable ID: exporting the same words again does not create duplicates.

**Pronunciation**

With the "Pronunciation" box, every word (or AI-extracted flashcard) gets a sound, from the source chosen next to
the box:

| Source | Sound |
|---|---|
| Wiktionary | A [Wiktionary](https://en.wiktionary.org/) recording when one exists (human voice, American accent preferred) |
| Ollama | The voice of the "Ollama model (audio)" set in the preferences, a text-to-speech model such as `phonon` |

When the source has no sound, the card keeps the text-to-speech voice of the device showing it. Sounds are made
once, then cached. The sound plays on the front of the word → translation card and on the back of the reverse card.

Ollama's text-to-speech models need Ollama 0.40.11 or later, and for now only run on Apple Silicon Macs (as of
November 2026).

The sound goes through the `.apkg`, the phone and AnkiWeb, not through the CSV. Cards with sound use the
"Kindle vocabulary (audio)" note type: cards already imported with the old type get no sound.

## Translation sources

| Source | Setting | Notes |
|---|---|---|
| Wiktionary | none | Offline, [WikDict](https://www.wikdict.com/) dictionaries downloaded on demand; ignores the sentence |
| DeepL | API key | One call per word, the sentence is used as context |
| Claude | API key | In batches, translates the word in the sense it has in the sentence |
| Ollama | address and model | Local; falls back to one word at a time when the model cannot handle batches |

Extracting flashcards from highlights needs a language model: Claude or Ollama.
With Ollama, use a general-purpose model (gemma3, qwen3…): a translation model such as translategemma also
translates the front of the cards.

## Installation

You need calibre 7 or later, and nothing else.

1. Download the `kindle-vocab-anki-vX.Y.Z.zip` file from the
   [latest release](https://github.com/adrian3d/kindle-anki-vocabulary/releases/latest), without unzipping it.
2. In calibre: Preferences → Plugins → "Load plugin from file", choose that file and accept the security warning.
3. Restart calibre.
4. If the "Kindle Vocabulary" button does not show up, add it: Preferences → Toolbars & menus → The main toolbar.

The ZIP offered by GitHub's "Code" button cannot be installed as is: the plugin sits in a subfolder.

### From source

```bash
git clone https://github.com/adrian3d/kindle-anki-vocabulary.git
cd kindle-anki-vocabulary
calibre-customize -b plugin
```

### Publishing a release

Update `version` in `plugin/__init__.py`, add a `## vX.Y.Z` section at the top of `CHANGELOG.md`, then push a tag
with the same number:

```bash
git tag v1.0.1 && git push origin v1.0.1
```

GitHub Actions then runs the tests, builds the installable file and publishes the release, with the changelog
section as its description.

## Usage

1. Plug in the Kindle: both files are detected. Otherwise, pick them with "Browse…".
2. Filter, check the rows you want, translate.
3. Export to a file, to the phone or to AnkiWeb.

API keys, the Claude model, the Ollama server and its two models (text and audio) are set in "Preferences…", at the
bottom of the window.

The plugin speaks French when calibre is in French, English otherwise. The "Plugin language" preference forces one
or the other; it applies the next time the window opens, and to the toolbar button after calibre restarts.
The "Contact for Wikimedia" (email address or web page) is sent with pronunciation downloads: without it, Wikimedia
refuses many of them and the text-to-speech voice takes over.

### Sending to the phone

You need `adb` on the computer, USB debugging enabled on the phone and AnkiDroid installed. The send window lists
the phone's decks and lets you create a new one. If an AnkiDroid screen is not recognized, the import stays open on
the phone for you to confirm by hand.

### Sending to AnkiWeb

On first use, the plugin downloads the official Anki libraries from PyPI (about 12 MB) into its data folder and runs
them with calibre's Python: there is nothing else to install. Every archive is checked against a hash stored in the
plugin.

The password is not kept; only the session token is. If AnkiWeb asks for a full sync, which would overwrite one
side, nothing is sent.

A card already on AnkiWeb is left unchanged, unless the "Replace cards already there" box is checked: it then takes
the content being sent (translation, sentence, sound) and moves to the chosen deck, keeping its review history. A
card sent by an earlier version of the plugin, with the old note type without sound, is deleted and created again,
and loses its history.

When recordings are sent, the collection's media are synced too. The first time, the relay copy downloads all the
account's media: sending can then take a while.

## Stored data

In calibre's configuration folder, under `plugins/`:

- `kindle_vocab_anki.json`: settings, API keys and AnkiWeb token, **in plain text**;
- `kindle_vocab_anki/`: translation cache, dictionaries, pronunciations, Anki libraries and the relay copy of the
  collection.

## Development

The whole plugin can be tested outside calibre, interface included:

```bash
uv run --no-project --with pytest --with anki --with PyQt6 pytest tests
```

The tests load the plugin under the name calibre gives it, `calibre_plugins.kindle_vocab_anki`. calibre's API is
replaced by stand-ins (`tests/stubs`) and the interface runs on a real Qt, without a screen. Without PyQt6, the
interface tests are skipped; without the `anki` library, so are the AnkiWeb tests, which start its sync server.
After a change, `calibre-customize -b plugin` reinstalls the plugin.

Interface texts are written in French in the code, wrapped in `_()` (or `N_()` for a constant translated when
displayed), and their English translation lives in `plugin/i18n.py`. A test fails if a text has no translation, or
if a translation no longer has a text.

## Known limitations

- Only the English format of `My Clippings.txt` is recognized.
- Tested on Linux, where calibre uses the system Python; the Windows and macOS builds have not been tried.
- Sending to the phone depends on AnkiDroid's import screens and may need a manual confirmation.

import pytest

pytest.importorskip('PyQt6.QtWidgets')

from calibre_plugins.kindle_vocab_anki.errors import AnkiWebError, PhoneError, SpeechError, TranslationError
from calibre_plugins.kindle_vocab_anki.ui.workers import Worker


def run(job):
    worker, events = Worker(job), []
    worker.progress.connect(lambda done, total: events.append(('progress', done, total)))
    worker.step.connect(lambda message: events.append(('step', message)))
    worker.done.connect(lambda result, error: events.append(('done', result, error)))
    worker.run()
    return events


def test_a_job_reports_its_progress_and_steps_then_its_result(qapp):
    def job(feedback):
        feedback.step('Copie…')
        feedback.progress(1, 2)
        return {'added': 2}

    assert run(job) == [('step', 'Copie…'), ('progress', 1, 2), ('done', {'added': 2}, '')]


@pytest.mark.parametrize('error', [
    PhoneError('Aucun téléphone détecté'),
    AnkiWebError('AnkiWeb a refusé les identifiants'), SpeechError('Ollama : aucun modèle audio choisi'),
    PermissionError('disque protégé en écriture'),
])
def test_an_error_written_for_the_user_is_reported_as_it_is(qapp, error):
    def job(feedback):
        raise error

    assert run(job) == [('done', None, str(error))]


def test_any_other_error_is_reported_as_unexpected(qapp):
    def job(feedback):
        raise KeyError('hkey')

    def translating(feedback):
        raise TranslationError('Claude : requête refusée par le modèle')

    assert run(job) == [('done', None, "Erreur inattendue : 'hkey'")]
    assert run(translating) == [('done', None, 'Erreur inattendue : Claude : requête refusée par le modèle')]


def test_a_job_sees_that_it_was_cancelled(qapp):
    seen = []

    def job(feedback):
        seen.append(feedback.cancelled())
        worker.cancel()
        seen.append(feedback.cancelled())

    worker = Worker(job)
    worker.run()

    assert seen == [False, True]


def test_a_job_can_narrow_the_errors_shown_as_they_are(qapp):
    def job(feedback):
        raise PermissionError('disque protégé en écriture')

    worker, events = Worker(job, (TranslationError,)), []
    worker.done.connect(lambda result, error: events.append(error))
    worker.run()

    assert events == ['Erreur inattendue : disque protégé en écriture']

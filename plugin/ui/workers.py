from dataclasses import dataclass
from typing import Callable

from qt.core import QThread, pyqtSignal

from calibre_plugins.kindle_vocab_anki.errors import PluginError
from calibre_plugins.kindle_vocab_anki.i18n import _

# Les erreurs dont le message s'adresse tel quel à l'utilisateur ; toute autre est signalée comme inattendue.
USER_ERRORS = (PluginError, OSError)


@dataclass(frozen=True)
class Feedback:
    progress: Callable
    step: Callable
    cancelled: Callable


class Worker(QThread):
    progress = pyqtSignal(int, int)
    step = pyqtSignal(str)
    done = pyqtSignal(object, str)

    def __init__(self, job, user_errors=USER_ERRORS):
        super().__init__()
        self.job, self.user_errors, self.cancelled = job, user_errors, False

    def cancel(self):
        self.cancelled = True

    def run(self):
        result, error = None, ''
        try:
            result = self.job(Feedback(self.progress.emit, self.step.emit, lambda: self.cancelled))
        except self.user_errors as exception:
            error = str(exception)
        except Exception as exception:
            error = _('Erreur inattendue : {error}').format(error=exception)
        self.done.emit(result, error)

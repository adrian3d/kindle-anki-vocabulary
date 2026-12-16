from PyQt6.QtCore import *  # noqa: F401,F403
from PyQt6.QtGui import *  # noqa: F401,F403
from PyQt6.QtWidgets import *  # noqa: F401,F403

# calibre ajoute cette fabrique à QIcon pour charger ses propres icônes.
QIcon.ic = staticmethod(lambda name: QIcon())  # noqa: F405

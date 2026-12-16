from qt.core import (
    QCheckBox, QComboBox, QDialog, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton, QRadioButton,
    QVBoxLayout, pyqtSignal,
)

from calibre_plugins.kindle_vocab_anki import phone
from calibre_plugins.kindle_vocab_anki.errors import PhoneError
from calibre_plugins.kindle_vocab_anki.i18n import N_, _
from calibre_plugins.kindle_vocab_anki.ui.workers import Worker


class DeckChooser(QGroupBox):
    changed = pyqtSignal()

    def __init__(self, existing_label, settings):
        super().__init__(_('Deck de destination'))
        self.settings = settings
        self.existing_choice = QRadioButton(existing_label)
        self.existing_deck = QComboBox()
        self.new_choice = QRadioButton(_('Créer un nouveau deck nommé :'))
        self.new_deck = QLineEdit(settings['deck_name'])
        self.new_deck.setPlaceholderText(_('Par exemple : Anglais::Siege and Storm (« :: » crée un sous-deck)'))
        self.new_choice.setChecked(True)
        self.existing_choice.toggled.connect(self.on_changed)
        self.existing_deck.currentIndexChanged.connect(lambda _index: self.changed.emit())
        self.new_deck.textChanged.connect(lambda _text: self.changed.emit())
        self.new_deck.textEdited.connect(lambda _text: self.new_choice.setChecked(True))
        layout = QVBoxLayout(self)
        for widget in (self.existing_choice, self.existing_deck, self.new_choice, self.new_deck):
            layout.addWidget(widget)
        self.set_decks([])

    def set_decks(self, decks):
        self.existing_deck.clear()
        self.existing_deck.addItems(decks)
        self.existing_choice.setEnabled(bool(decks))
        remembered = self.existing_deck.findText(self.settings['deck_name'])
        if remembered >= 0:
            self.existing_deck.setCurrentIndex(remembered)
            self.existing_choice.setChecked(True)
            self.new_deck.clear()
        elif not decks:
            self.new_choice.setChecked(True)
        self.on_changed()

    def on_changed(self):
        self.existing_deck.setEnabled(self.existing_choice.isChecked() and self.existing_choice.isEnabled())
        self.changed.emit()

    def deck_name(self):
        if self.existing_choice.isChecked():
            return self.existing_deck.currentText().strip()
        return self.new_deck.text().strip()


class SendDialog(QDialog):
    title = button_label = button_tooltip = destination = existing_label = ''

    def __init__(self, parent, services, notes, skipped, reverse_allowed=True, audio_provider=''):
        super().__init__(parent)
        self.services, self.settings, self.notes, self.worker = services, services.settings, notes, None
        self.reverse_allowed, self.audio_provider = reverse_allowed, audio_provider
        self.setWindowTitle(_(self.title))
        self.setMinimumWidth(580)

        summary = _('{count} note(s) à envoyer vers {destination}.').format(count=len(notes), destination=_(self.destination))
        if skipped:
            summary += ' ' + _('{count} ligne(s) cochée(s) sans contenu exportable sont laissées de côté.').format(count=skipped)
        self.summary = QLabel(summary)
        self.summary.setWordWrap(True)

        self.chooser = DeckChooser(_(self.existing_label), self.settings)
        self.chooser.changed.connect(self.update_state)
        self.reverse = QCheckBox(_('Cartes dans les deux sens'))
        self.reverse.setChecked(self.settings['reverse'] and reverse_allowed)
        self.reverse.setVisible(reverse_allowed)

        self.progress = QLabel('')
        self.progress.setWordWrap(True)
        self.busy_bar = QProgressBar()
        self.busy_bar.setRange(0, 0)
        self.busy_bar.setMaximumWidth(120)
        self.busy_bar.setTextVisible(False)
        self.busy_bar.hide()
        self.send_button = QPushButton(_('Envoyer'))
        self.send_button.setDefault(True)
        self.send_button.clicked.connect(self.send)
        close = QPushButton(_('Fermer'))
        close.clicked.connect(self.reject)
        self.buttons = QHBoxLayout()
        self.buttons.addWidget(self.progress, 1)
        self.buttons.addWidget(self.busy_bar)
        self.buttons.addWidget(self.send_button)
        self.buttons.addWidget(close)

    def send(self):
        raise NotImplementedError

    def busy(self):
        return self.worker is not None and self.worker.isRunning()

    def can_send(self):
        return True

    def update_state(self):
        self.send_button.setEnabled(self.can_send() and bool(self.chooser.deck_name()) and not self.busy())

    def write_package(self, deck, reverse, on_step, use):
        return self.services.package(deck, self.notes, reverse, self.audio_provider).write_temporary(on_step, use)

    def run(self, task, on_done, message=N_('Opération en cours…')):
        self.worker = Worker(lambda feedback: task(feedback.step))
        self.worker.step.connect(self.progress.setText)
        self.worker.done.connect(lambda result, error: self.finish(result, error, on_done))
        self.progress.setText(_(message))
        self.busy_bar.show()
        self.worker.start()
        self.update_state()

    def finish(self, result, error, on_done):
        self.busy_bar.hide()
        self.progress.setText(_('Échec : {error}').format(error=error) if error else '')
        if not error:
            on_done(result)
        self.update_state()

    def remember(self, deck):
        self.settings['deck_name'] = deck
        if self.reverse_allowed:
            self.settings['reverse'] = self.reverse.isChecked()

    def reject(self):
        if self.busy():
            self.progress.setText(_('Opération en cours : patientez avant de fermer.'))
            return
        super().reject()


class PhoneDialog(SendDialog):
    title = N_('Envoyer au téléphone')
    button_label = N_('Envoyer au téléphone…')
    button_tooltip = N_('Ouvre une fenêtre pour choisir le deck sur le téléphone et lancer l\'envoi par USB.')
    destination = N_('AnkiDroid, par le câble USB')
    existing_label = N_('Ajouter à un deck existant du téléphone :')

    def __init__(self, parent, services, notes, skipped, reverse_allowed=True, audio_provider=''):
        super().__init__(parent, services, notes, skipped, reverse_allowed, audio_provider)
        self.connect_phone, self.connected = services.connect_phone, False
        self.phone_status = QLabel('')
        self.phone_status.setWordWrap(True)
        self.refresh_button = QPushButton(_('Actualiser'))
        self.refresh_button.clicked.connect(self.load_decks)
        phone_row = QHBoxLayout()
        phone_row.addWidget(self.phone_status, 1)
        phone_row.addWidget(self.refresh_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self.summary)
        layout.addLayout(phone_row)
        layout.addWidget(self.chooser)
        layout.addWidget(self.reverse)
        layout.addLayout(self.buttons)
        self.load_decks()

    def can_send(self):
        return self.connected

    def update_state(self):
        super().update_state()
        self.refresh_button.setEnabled(not self.busy())

    def load_decks(self):
        if self.busy():
            return
        self.connected = False
        self.phone_status.setText(_('Recherche du téléphone…'))

        def task(on_step):
            try:
                device = self.connect_phone()
                on_step(_('Lecture des decks d\'AnkiDroid…'))
                return device.serial, device.list_decks(), ''
            except PhoneError as error:
                return None, [], str(error)

        self.run(task, self.on_decks, N_('Recherche du téléphone…'))

    def on_decks(self, result):
        serial, decks, error = result
        self.connected = serial is not None
        if self.connected:
            self.phone_status.setText(_('Téléphone {serial} connecté, {count} deck(s) dans AnkiDroid.').format(serial=serial, count=len(decks)))
        else:
            self.phone_status.setText(_('Téléphone non disponible. {error}').format(error=error))
        self.chooser.set_decks(decks)

    def send(self):
        deck, reverse = self.chooser.deck_name(), self.reverse.isChecked()
        self.remember(deck)
        self.run(
            lambda on_step: self.write_package(
                deck, reverse, on_step, lambda path, _has_media: self.connect_phone().send_package(path, on_step)),
            lambda outcome: self.on_sent(deck, outcome),
            N_('Préparation du paquet…'),
        )

    def on_sent(self, deck, outcome):
        if outcome == phone.NEEDS_CONFIRMATION:
            self.progress.setText(_('Le paquet est ouvert dans AnkiDroid, mais la validation automatique n\'a pas abouti : '
                                    'confirmez l\'import sur le téléphone.'))
        else:
            self.progress.setText(_('{count} note(s) importée(s) dans le deck « {deck} » du téléphone.').format(count=len(self.notes), deck=deck))


class AnkiWebDialog(SendDialog):
    title = N_('Envoyer vers AnkiWeb')
    button_label = N_('Envoyer vers AnkiWeb…')
    button_tooltip = N_('Ouvre une fenêtre pour envoyer les cartes dans votre compte AnkiWeb, sans passer par le téléphone.')
    destination = N_('votre compte AnkiWeb, directement depuis cet ordinateur')
    existing_label = N_('Ajouter à un deck existant du compte :')

    def __init__(self, parent, services, notes, skipped, reverse_allowed=True, audio_provider=''):
        super().__init__(parent, services, notes, skipped, reverse_allowed, audio_provider)
        self.client = services.ankiweb()

        self.account_status = QLabel('')
        self.account_status.setWordWrap(True)
        self.username = QLineEdit(self.settings['ankiweb_user'])
        self.username.setPlaceholderText(_('Adresse e-mail du compte AnkiWeb'))
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText(_('Mot de passe (non conservé)'))
        self.password.returnPressed.connect(self.login)
        self.login_button, self.logout_button = QPushButton(_('Se connecter')), QPushButton(_('Se déconnecter'))
        self.login_button.clicked.connect(self.login)
        self.logout_button.clicked.connect(self.logout)
        credentials = QHBoxLayout()
        for widget, stretch in ((self.username, 2), (self.password, 2), (self.login_button, 0), (self.logout_button, 0)):
            credentials.addWidget(widget, stretch)
        account = QGroupBox(_('Compte AnkiWeb'))
        account_layout = QVBoxLayout(account)
        account_layout.addWidget(self.account_status)
        account_layout.addLayout(credentials)

        self.replace = QCheckBox(_('Remplacer les cartes déjà présentes'))
        self.replace.setToolTip(_('Les cartes déjà dans la collection prennent le contenu envoyé (traduction, phrase, son) '
                                  'et rejoignent le deck choisi, en gardant leur historique de révision. Celles d\'un '
                                  'ancien type de note, sans son, sont recréées et perdent leur historique.'))

        notice = QLabel(_('Les cartes sont ajoutées à votre collection en ligne ; vos appareils les reçoivent à leur prochaine '
                          'synchronisation. Au premier usage, le plugin télécharge une fois les bibliothèques officielles Anki '
                          '(environ 12 Mo) dans son dossier de données ; rien d\'autre n\'est à installer.'))
        notice.setWordWrap(True)

        layout = QVBoxLayout(self)
        for widget in (self.summary, account, self.chooser, self.reverse, self.replace, notice):
            layout.addWidget(widget)
        layout.addLayout(self.buttons)

        self.update_state()
        if self.settings['ankiweb_hkey']:
            self.run(lambda on_step: self.client.list_decks(self.account(), on_step), self.on_decks, N_('Connexion à AnkiWeb…'))

    def account(self):
        return {'hkey': self.settings['ankiweb_hkey'], 'endpoint': self.settings['ankiweb_endpoint']}

    def can_send(self):
        return bool(self.settings['ankiweb_hkey'])

    def update_state(self):
        super().update_state()
        logged_in, idle = bool(self.settings['ankiweb_hkey']), not self.busy()
        self.account_status.setText(
            _('Connecté en tant que {user}.').format(user=self.settings['ankiweb_user']) if logged_in else _('Non connecté.'))
        for widget in (self.username, self.password, self.login_button):
            widget.setVisible(not logged_in)
            widget.setEnabled(idle)
        self.logout_button.setVisible(logged_in)
        self.logout_button.setEnabled(idle)

    def login(self):
        username, password, endpoint = self.username.text().strip(), self.password.text(), self.settings['ankiweb_endpoint']
        if not username or not password:
            self.progress.setText(_('Saisissez l\'adresse e-mail et le mot de passe du compte AnkiWeb.'))
            return

        def task(on_step):
            self.client.ensure_libraries(on_step)
            on_step(_('Connexion à AnkiWeb…'))
            login = self.client.login(username, password, endpoint)
            account = {'hkey': login['hkey'], 'endpoint': login['endpoint']}
            return username, account, self.client.list_decks(account, on_step)

        self.run(task, self.on_logged_in, N_('Connexion à AnkiWeb…'))

    def on_logged_in(self, result):
        username, account, decks = result
        self.settings['ankiweb_user'], self.settings['ankiweb_hkey'] = username, account['hkey']
        self.password.clear()
        self.on_decks(decks)

    def on_decks(self, result):
        self.settings['ankiweb_endpoint'] = result.get('endpoint') or self.settings['ankiweb_endpoint']
        self.chooser.set_decks(result['decks'])
        self.progress.setText(_('{count} deck(s) dans la collection AnkiWeb.').format(count=len(result['decks'])))

    def logout(self):
        self.settings['ankiweb_hkey'] = ''
        self.client.forget()
        self.chooser.set_decks([])
        self.progress.setText('')
        self.update_state()

    def send(self):
        deck, reverse, account, replace = self.chooser.deck_name(), self.reverse.isChecked(), self.account(), self.replace.isChecked()
        self.remember(deck)
        self.run(
            lambda on_step: self.write_package(
                deck, reverse, on_step, lambda path, has_media: self.client.export(account, path, on_step, has_media, replace, deck)),
            lambda result: self.on_sent(deck, result),
            N_('Préparation du paquet…'),
        )

    def on_sent(self, deck, result):
        self.on_decks(result)
        parts = [_('{count} nouvelle(s) note(s) ajoutée(s) au deck « {deck} » sur AnkiWeb.').format(count=result['added'], deck=deck)]
        if result['replaced']:
            parts.append(_('{count} carte(s) déjà présente(s) remplacée(s) par la nouvelle version.').format(count=result['replaced']))
        if result['recreated']:
            parts.append(_('Dont {count} d\'un ancien type de note, recréée(s) sans leur historique.').format(count=result['recreated']))
        if result['unchanged']:
            parts.append(_('{count} déjà présente(s), laissée(s) telle(s) quelle(s) : cochez « Remplacer les cartes déjà '
                           'présentes » pour les mettre à jour.').format(count=result['unchanged']))
        if result['added'] or result['replaced']:
            parts.append(_('Synchronisez AnkiDroid pour les recevoir.'))
        self.progress.setText(' '.join(parts))


SEND_DIALOGS = (PhoneDialog, AnkiWebDialog)

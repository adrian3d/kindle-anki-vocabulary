class Desk:
    def __init__(self):
        self.reset()

    def reset(self):
        self.errors, self.infos, self.questions, self.save_requests, self.opened = [], [], [], [], []
        self.answer, self.files, self.save_path = True, [], ''


desk = Desk()


def error_dialog(parent, title, msg, det_msg='', show=False, show_copy_button=True):
    desk.errors.append((title, msg))


def info_dialog(parent, title, msg, det_msg='', show=False, show_copy_button=True):
    desk.infos.append((title, msg))


def question_dialog(parent, title, msg, det_msg='', **options):
    desk.questions.append((title, msg))
    return desk.answer


def choose_files(window, name, title, filters=(), all_files=True, select_only_single_file=False, default_dir='~'):
    return list(desk.files)


def choose_save_file(window, name, title, filters=(), all_files=True, initial_path=None, initial_filename=None):
    desk.save_requests.append({'name': name, 'title': title, 'filters': list(filters), 'initial_filename': initial_filename})
    return desk.save_path

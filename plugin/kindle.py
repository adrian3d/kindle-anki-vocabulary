import getpass
import glob
import os

VOCAB_DB = os.path.join('system', 'vocabulary', 'vocab.db')
CLIPPINGS = os.path.join('documents', 'My Clippings.txt')


def find_file(relative_path, device_root=None):
    user = getpass.getuser()
    roots = [device_root, *glob.glob(f'/run/media/{user}/*'), *glob.glob(f'/media/{user}/*'), *glob.glob('/Volumes/*')]
    for root in filter(None, roots):
        path = os.path.join(root, relative_path)
        if os.path.isfile(path):
            return path
    return ''

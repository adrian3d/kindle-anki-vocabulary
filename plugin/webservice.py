import json
import time
import urllib.error
import urllib.request

from calibre_plugins.kindle_vocab_anki.errors import TranslationError
from calibre_plugins.kindle_vocab_anki.i18n import _

RETRYABLE_STATUSES = {429, 500, 502, 503, 504, 529}
MAX_ATTEMPTS = 3


def request_json(url, payload=None, headers=None, timeout=120, label='Service'):
    data = json.dumps(payload).encode('utf-8') if payload is not None else None
    request = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json', **(headers or {})})

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode('utf-8'))
        except urllib.error.HTTPError as error:
            body = error.read().decode('utf-8', 'replace')
            if error.code in RETRYABLE_STATUSES and attempt < MAX_ATTEMPTS:
                time.sleep(float(error.headers.get('retry-after') or 2 ** attempt))
                continue
            raise TranslationError(_('{service} : HTTP {code} — {message}').format(
                service=_(label), code=error.code, message=_error_message(body))) from error
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            raise TranslationError(_('{service} : connexion impossible à {url} ({error})').format(
                service=_(label), url=url, error=getattr(error, 'reason', error))) from error
        except json.JSONDecodeError as error:
            raise TranslationError(_('{service} : réponse illisible').format(service=_(label))) from error


def _error_message(body):
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        return body[:300]
    error = parsed.get('error', parsed.get('message', body))
    if isinstance(error, dict):
        error = error.get('message', error)
    return str(error)[:300]

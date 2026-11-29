from collections import OrderedDict, deque
from threading import Lock
from time import monotonic


_ATTEMPTS_PER_WINDOW = 10
_WINDOW_SECONDS = 600
_MAX_TRACKED_CLIENTS = 4096
_attempts: OrderedDict[str, deque[float]] = OrderedDict()
_lock = Lock()


def _client_attempts(client_key: str, now: float) -> deque[float]:
    attempts = _attempts.get(client_key)
    if attempts is None:
        if len(_attempts) >= _MAX_TRACKED_CLIENTS:
            _attempts.popitem(last=False)
        attempts = deque()
        _attempts[client_key] = attempts
    else:
        _attempts.move_to_end(client_key)

    while attempts and now - attempts[0] >= _WINDOW_SECONDS:
        attempts.popleft()
    return attempts


def is_registration_limited(client_key: str) -> bool:
    now = monotonic()
    with _lock:
        attempts = _client_attempts(client_key, now)
        if not attempts:
            _attempts.pop(client_key, None)
            return False
        return len(attempts) >= _ATTEMPTS_PER_WINDOW


def record_registration_attempt(client_key: str) -> None:
    now = monotonic()
    with _lock:
        _client_attempts(client_key, now).append(now)

from collections import defaultdict, deque
from threading import Lock
from time import monotonic


_ATTEMPTS_PER_WINDOW = 5
_WINDOW_SECONDS = 300
_attempts: dict[str, deque[float]] = defaultdict(deque)
_lock = Lock()


def is_login_limited(client_key: str) -> bool:
    now = monotonic()
    with _lock:
        attempts = _attempts[client_key]
        while attempts and now - attempts[0] >= _WINDOW_SECONDS:
            attempts.popleft()
        return len(attempts) >= _ATTEMPTS_PER_WINDOW


def record_login_failure(client_key: str) -> None:
    now = monotonic()
    with _lock:
        attempts = _attempts[client_key]
        while attempts and now - attempts[0] >= _WINDOW_SECONDS:
            attempts.popleft()
        attempts.append(now)


def clear_login_failures(client_key: str) -> None:
    with _lock:
        _attempts.pop(client_key, None)

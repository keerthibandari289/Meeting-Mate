import os
from pathlib import Path
import random
import re
import threading
import time

from dotenv import load_dotenv
import groq
from groq import Groq

_REAL_TIME_SLEEP = time.sleep

# Locate the backend directory
BACKEND_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from backend/.env
load_dotenv(BACKEND_DIR / ".env")

DEFAULT_GROQ_TIMEOUT_SECONDS = 60.0
DEFAULT_GROQ_MAX_RETRIES = 3
DEFAULT_GROQ_RATE_LIMIT_MAX_RETRIES = 5
DEFAULT_GROQ_MAX_RETRY_WAIT_SECONDS = 65.0
DEFAULT_GROQ_TPM_LIMIT = 7400

_RETRY_IN_TEXT_RE = re.compile(
    r"try again in\s+((?:\d+h)?(?:\d+m)?\d+(?:\.\d+)?(?:ms|s))",
    re.IGNORECASE,
)
_DURATION_PART_RE = re.compile(r"(\d+(?:\.\d+)?)(ms|h|m|s)", re.IGNORECASE)


def get_groq_timeout():
    raw = os.getenv("GROQ_TIMEOUT_SECONDS", str(DEFAULT_GROQ_TIMEOUT_SECONDS))
    try:
        val = float(raw)
        return val if val > 0 else DEFAULT_GROQ_TIMEOUT_SECONDS
    except ValueError:
        return DEFAULT_GROQ_TIMEOUT_SECONDS


def get_groq_max_retries():
    raw = os.getenv("GROQ_MAX_RETRIES", str(DEFAULT_GROQ_MAX_RETRIES))
    try:
        val = int(raw)
        return max(0, val)
    except ValueError:
        return DEFAULT_GROQ_MAX_RETRIES


def get_groq_rate_limit_max_retries():
    raw = os.getenv(
        "GROQ_RATE_LIMIT_MAX_RETRIES",
        str(DEFAULT_GROQ_RATE_LIMIT_MAX_RETRIES),
    )
    try:
        val = int(raw)
        return max(0, val)
    except ValueError:
        return DEFAULT_GROQ_RATE_LIMIT_MAX_RETRIES


def get_groq_max_retry_wait():
    raw = os.getenv(
        "GROQ_MAX_RETRY_WAIT_SECONDS",
        str(DEFAULT_GROQ_MAX_RETRY_WAIT_SECONDS),
    )
    try:
        val = float(raw)
        return val if val > 0 else DEFAULT_GROQ_MAX_RETRY_WAIT_SECONDS
    except ValueError:
        return DEFAULT_GROQ_MAX_RETRY_WAIT_SECONDS


def get_groq_tpm_limit():
    raw = os.getenv("GROQ_TPM_LIMIT", str(DEFAULT_GROQ_TPM_LIMIT))
    try:
        val = int(raw)
        return max(0, val)
    except ValueError:
        return DEFAULT_GROQ_TPM_LIMIT


def redact_secrets(text):
    """Scrub configured secrets from logs or error strings."""
    if not isinstance(text, str):
        text = str(text)
    for env_name in ("GROQ_API_KEY", "JWT_SECRET_KEY", "MEETING_MATE_API_KEY"):
        secret = os.getenv(env_name)
        if secret and secret in text:
            text = text.replace(secret, "[REDACTED]")
    return text


def get_groq_client():
    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GROQ_API_KEY is missing. "
            "Please configure your backend/.env file."
        )

    # Disable SDK-internal retries so call_groq_with_retry controls backoff deterministically.
    return Groq(
        api_key=api_key,
        timeout=get_groq_timeout(),
        max_retries=0,
    )


def is_rate_limit_error(error):
    """Return True when the error represents an upstream HTTP 429 rate-limit response."""
    if isinstance(error, groq.RateLimitError):
        return True
    status_code = getattr(error, "status_code", None)
    if status_code == 429:
        return True
    response = getattr(error, "response", None)
    if getattr(response, "status_code", None) == 429:
        return True
    return False


def is_transient_groq_error(error):
    """Return True only for temporary network, timeout, rate-limit (429), or 5xx errors."""
    if is_rate_limit_error(error):
        return True

    if isinstance(
        error,
        (
            groq.InternalServerError,
            groq.APIConnectionError,
            groq.APITimeoutError,
            TimeoutError,
            ConnectionError,
        ),
    ):
        return True

    if isinstance(error, groq.APIStatusError):
        status_code = getattr(error, "status_code", None)
        if isinstance(status_code, int) and (status_code == 429 or status_code >= 500):
            return True

    return False


def _parse_rate_limit_duration(raw_value):
    """Parse HTTP Retry-After or Groq reset duration strings like '24.5s', '1m5s', '450ms'."""
    if raw_value is None:
        return None
    text = str(raw_value).strip()
    if not text:
        return None

    try:
        numeric = float(text)
        return max(0.0, numeric)
    except ValueError:
        pass

    matches = _DURATION_PART_RE.findall(text)
    if not matches:
        return None

    total_seconds = 0.0
    for amount_str, unit in matches:
        amount = float(amount_str)
        unit_lower = unit.lower()
        if unit_lower == "ms":
            total_seconds += amount / 1000.0
        elif unit_lower == "s":
            total_seconds += amount
        elif unit_lower == "m":
            total_seconds += amount * 60.0
        elif unit_lower == "h":
            total_seconds += amount * 3600.0

    return max(0.0, total_seconds) if total_seconds > 0 else None


def extract_retry_after_seconds(error):
    """Extract wait duration from Groq HTTP 429 headers or rate-limit message."""
    response = getattr(error, "response", None)
    headers = getattr(response, "headers", None)
    if headers:
        lowered = {str(k).lower(): v for k, v in headers.items()}
        for header_name in (
            "retry-after",
            "x-ratelimit-reset-tokens",
            "x-ratelimit-reset-requests",
        ):
            parsed = _parse_rate_limit_duration(lowered.get(header_name))
            if parsed is not None and parsed > 0:
                return parsed

    match = _RETRY_IN_TEXT_RE.search(str(error))
    if match:
        parsed = _parse_rate_limit_duration(match.group(1))
        if parsed is not None and parsed > 0:
            return parsed

    return None


class SlidingTpmPacer:
    """Thread-safe rolling 60s token reservation and rate-limit cooldown pacer per Groq model."""

    def __init__(self, window_seconds: float = 60.0):
        self._window_seconds = max(1.0, float(window_seconds))
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._events = {}  # model -> list[(monotonic_ts, tokens)]
        self._reservations = {}  # model -> dict[res_id -> (monotonic_ts, estimated_tokens)]
        self._cooldown_until = {}  # model -> monotonic_ts
        self._next_res_id = 0

    def _prune_locked(self, model: str, now: float):
        cutoff = now - self._window_seconds
        entries = self._events.get(model, [])
        pruned = [(ts, tok) for ts, tok in entries if ts > cutoff]
        self._events[model] = pruned

        res_cutoff = now - max(120.0, self._window_seconds * 2.0)
        res_map = self._reservations.get(model)
        if res_map:
            stale = [rid for rid, (rts, _) in res_map.items() if rts <= res_cutoff]
            for rid in stale:
                res_map.pop(rid, None)

        return pruned

    def _wait_step(self, sleep_seconds: float, sleep_fn):
        effective_sleep = time.sleep if sleep_fn is None else sleep_fn
        if effective_sleep is _REAL_TIME_SLEEP:
            with self._cond:
                self._cond.wait(timeout=sleep_seconds)
        else:
            effective_sleep(sleep_seconds)

    def wait_and_reserve(self, model: str, estimated_tokens: int, sleep_fn=None):
        """Wait until TPM budget & active cooldown permit sending, then reserve capacity for this request."""
        tpm_limit = get_groq_tpm_limit()
        est = max(0, int(estimated_tokens or 0))
        if tpm_limit <= 0 or est <= 0:
            return None

        while True:
            with self._lock:
                now = time.monotonic()
                entries = self._prune_locked(model, now)
                cooldown_until = self._cooldown_until.get(model, 0.0)
                if now < cooldown_until:
                    sleep_seconds = max(0.05, min(65.0, cooldown_until - now))
                else:
                    res_map = self._reservations.setdefault(model, {})
                    used = sum(tok for _, tok in entries)
                    reserved = sum(tok for _, tok in res_map.values())
                    total_committed = used + reserved

                    if (not entries and not res_map) or (total_committed + est <= tpm_limit):
                        self._next_res_id += 1
                        res_id = f"res-{self._next_res_id}"
                        res_map[res_id] = (now, est)
                        return res_id

                    needed_to_free = (total_committed + est) - tpm_limit
                    freed = 0
                    wait_until = now
                    for ts, tok in entries:
                        freed += tok
                        wait_until = ts + self._window_seconds + 0.05
                        if freed >= needed_to_free:
                            break

                    if freed >= needed_to_free and entries:
                        sleep_seconds = max(0.05, min(61.0, wait_until - now))
                    else:
                        # Another concurrent chunk holds active reservations that may refund tokens on completion
                        sleep_seconds = 0.2

            self._wait_step(sleep_seconds, sleep_fn)

    def commit_reservation(self, reservation_id, model: str, actual_tokens=None):
        """Release pre-flight reservation, record actual token usage, and wake waiting workers."""
        with self._cond:
            res_map = self._reservations.get(model)
            fallback_tokens = 0
            if res_map and reservation_id is not None:
                removed = res_map.pop(reservation_id, None)
                if removed is not None:
                    fallback_tokens = removed[1]

            tokens = (
                int(actual_tokens)
                if isinstance(actual_tokens, int) and actual_tokens > 0
                else int(fallback_tokens or 0)
            )
            now = time.monotonic()
            entries = self._prune_locked(model, now)
            if tokens > 0:
                entries.append((now, tokens))
                self._events[model] = entries
            self._cond.notify_all()

    def release_reservation(self, reservation_id, model: str):
        """Release a failed or cancelled reservation without counting unconsumed tokens."""
        if reservation_id is None:
            return
        with self._cond:
            res_map = self._reservations.get(model)
            if res_map:
                res_map.pop(reservation_id, None)
            self._cond.notify_all()

    def note_rate_limit(self, model: str, wait_seconds: float):
        """Share a short cooldown window across workers when upstream returns HTTP 429."""
        if not model or wait_seconds <= 0:
            return
        with self._cond:
            now = time.monotonic()
            target = now + min(get_groq_max_retry_wait(), max(0.05, float(wait_seconds)))
            current = self._cooldown_until.get(model, 0.0)
            if target > current:
                self._cooldown_until[model] = target
            self._cond.notify_all()

    def wait_if_needed(self, model: str, estimated_tokens: int, sleep_fn=None):
        tpm_limit = get_groq_tpm_limit()
        if tpm_limit <= 0 or estimated_tokens <= 0:
            return 0.0

        waited_total = 0.0
        while True:
            with self._lock:
                now = time.monotonic()
                entries = self._prune_locked(model, now)
                cooldown_until = self._cooldown_until.get(model, 0.0)
                if now < cooldown_until:
                    sleep_seconds = max(0.05, min(65.0, cooldown_until - now))
                else:
                    res_map = self._reservations.get(model, {})
                    used = sum(tok for _, tok in entries) + sum(tok for _, tok in res_map.values())
                    if (not entries and not res_map) or (used + estimated_tokens <= tpm_limit):
                        return waited_total

                    needed_to_free = (used + estimated_tokens) - tpm_limit
                    freed = 0
                    wait_until = now
                    for ts, tok in entries:
                        freed += tok
                        wait_until = ts + self._window_seconds + 0.05
                        if freed >= needed_to_free:
                            break
                    sleep_seconds = (
                        max(0.05, min(61.0, wait_until - now))
                        if freed >= needed_to_free and entries
                        else 0.2
                    )

            self._wait_step(sleep_seconds, sleep_fn)
            waited_total += sleep_seconds

    def record_usage(self, model: str, tokens: int):
        if tokens <= 0:
            return
        with self._cond:
            now = time.monotonic()
            entries = self._prune_locked(model, now)
            entries.append((now, int(tokens)))
            self._events[model] = entries
            self._cond.notify_all()

    def reset(self):
        with self._cond:
            self._events.clear()
            self._reservations.clear()
            self._cooldown_until.clear()
            self._cond.notify_all()


_GLOBAL_TPM_PACER = SlidingTpmPacer()


def get_tpm_pacer():
    return _GLOBAL_TPM_PACER


def call_groq_with_retry(
    operation,
    *,
    max_retries=None,
    base_delay=None,
    max_wait=None,
    jitter_fn=None,
    sleep_fn=time.sleep,
    tpm_model=None,
):
    """Execute a Groq API callable with Retry-After and bounded exponential backoff + jitter."""

    rate_limit_retries = get_groq_rate_limit_max_retries()
    default_retries = get_groq_max_retries()
    max_cap = get_groq_max_retry_wait() if max_wait is None else float(max_wait)
    explicit_base_delay = base_delay is not None
    effective_base_delay = 0.5 if base_delay is None else float(base_delay)
    explicit_jitter = jitter_fn is not None
    effective_jitter_fn = (lambda: random.uniform(0.1, 0.75)) if jitter_fn is None else jitter_fn

    explicit_retries = max(0, int(max_retries)) if max_retries is not None else None
    max_attempts = (
        explicit_retries
        if explicit_retries is not None
        else max(default_retries, rate_limit_retries)
    )

    attempt = 0
    while True:
        try:
            return operation()
        except Exception as error:
            if not is_transient_groq_error(error):
                raise

            is_rl = is_rate_limit_error(error)
            allowed_retries = (
                explicit_retries
                if explicit_retries is not None
                else (rate_limit_retries if is_rl else default_retries)
            )
            if attempt >= allowed_retries:
                raise

            exp_delay = effective_base_delay * (2 ** attempt)
            retry_after = extract_retry_after_seconds(error) if is_rl else None

            if retry_after is not None:
                raw_delay = max(retry_after, exp_delay) + max(0.0, float(effective_jitter_fn()))
            elif is_rl and (not explicit_base_delay or explicit_jitter):
                raw_delay = max(2.0, exp_delay) + max(0.0, float(effective_jitter_fn()))
            else:
                raw_delay = exp_delay

            delay = min(max_cap, raw_delay)
            if is_rl and tpm_model and delay > 0:
                _GLOBAL_TPM_PACER.note_rate_limit(tpm_model, delay)
            if delay > 0:
                sleep_fn(delay)
            attempt += 1
            if attempt > max_attempts:
                raise

"""Pytest safety net: tests never read or write the real .env and never reach the internet.

Loaded by pytest before the test files (so before ui/classic_tools.py and core/ are imported).
It is NOT used when a test file is run directly, e.g. `python tests/test_families.py`.
"""

import os
import socket
from collections import Counter

import dotenv
import dotenv.main
import pytest

ENV_NAMES = ("OPENROUTER_API_KEY", "OPENROUTER_MODELS", "GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_USE_VERTEX",
             "GEMINI_MODEL", "GEMINI_FALLBACK_MODEL", "OPENALEX_API_KEY", "PAPER_SOURCE_DIRS", "ZOTERO_USER_ID",
             "ZOTERO_API_KEY")
# The app opens in English. Most AppTests were written against the Vietnamese strings, so they start there.
from ui.v2 import i18n  # noqa: E402

i18n.SHIPPED_DEFAULT_LANG = i18n.DEFAULT_LANG
i18n.DEFAULT_LANG = i18n.VI

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
BLOCKED = Counter()   # (test, host) -> number of blocked connections
REAL = {}             # original functions, put back at the end of the session


def _is_local(host):
    if isinstance(host, bytes):
        host = host.decode(errors="replace")
    return host is None or host in LOCAL_HOSTS


def _block(host):
    test = os.environ.get("PYTEST_CURRENT_TEST", "outside a test").split(" ")[0]
    BLOCKED[(test, str(host))] += 1


def _getaddrinfo(host, *args, **kwargs):
    if not _is_local(host):
        _block(host)
        raise socket.gaierror(socket.EAI_NONAME, "network is blocked during tests (tests/conftest.py)")
    return REAL["getaddrinfo"](host, *args, **kwargs)


def _checked(name):
    """connect / connect_ex that refuse any address outside this machine (covers raw IP addresses)."""
    def wrapper(self, address):
        if isinstance(address, tuple) and not _is_local(address[0]):
            _block(address[0])
            raise ConnectionRefusedError("network is blocked during tests (tests/conftest.py)")
        return REAL[name](self, address)
    return wrapper


def pytest_configure(config):
    for name in ENV_NAMES:
        os.environ.pop(name, None)
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "*"   # a local proxy would bypass the block
    for module in (dotenv, dotenv.main):   # ui/classic_tools.py and core/ import these names after this point
        module.load_dotenv = lambda *a, **k: False
        module.set_key = lambda path, key, value, *a, **k: (True, key, value)
        module.unset_key = lambda path, key, *a, **k: (True, key)
    from core import bg_jobs   # background AI jobs run inline: AppTest cannot wait for threads
    bg_jobs.SYNC = True
    REAL.update(getaddrinfo=socket.getaddrinfo, connect=socket.socket.connect, connect_ex=socket.socket.connect_ex)
    socket.getaddrinfo = _getaddrinfo
    socket.socket.connect = _checked("connect")
    socket.socket.connect_ex = _checked("connect_ex")


def pytest_unconfigure(config):
    if REAL:
        socket.getaddrinfo = REAL["getaddrinfo"]
        socket.socket.connect = REAL["connect"]
        socket.socket.connect_ex = REAL["connect_ex"]


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    """The tests use check(), which only prints FAIL and fills the module list FAILED: make that fail."""
    failed = getattr(item.module, "FAILED", None)
    before = len(failed) if failed is not None else 0
    result = yield
    if failed is not None and len(failed) > before:
        pytest.fail("failed checks: " + "; ".join(failed[before:]), pytrace=False)
    return result


def pytest_terminal_summary(terminalreporter):
    terminalreporter.write_sep("-", "network guard (tests/conftest.py)")
    terminalreporter.write_line(f"blocked connections: {sum(BLOCKED.values())}")
    for (test, host), n in sorted(BLOCKED.items()):
        terminalreporter.write_line(f"  {n} x {host}  in {test}")

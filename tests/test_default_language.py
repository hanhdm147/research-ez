"""A fresh install opens in English."""

from ui.v2 import i18n


def test_shipped_default_language_is_english():
    assert i18n.SHIPPED_DEFAULT_LANG == i18n.EN

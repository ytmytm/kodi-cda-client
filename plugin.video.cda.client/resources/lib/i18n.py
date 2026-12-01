"""Translate runtime UI independently of Kodi's cached settings labels."""

import gettext
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=2)
def catalog(language):
    path = Path(__file__).resolve().parents[1] / "language" / ("resource.language." + language) / "strings.mo"
    try:
        with path.open("rb") as source:
            return gettext.GNUTranslations(source)
    except OSError:
        return gettext.NullTranslations()


def tr(message):
    try:
        import xbmc
        language = xbmc.getLanguage(xbmc.ISO_639_1)
    except (ImportError, AttributeError):
        return message
    return catalog("pl_pl").gettext(message) if language == "pl" else message

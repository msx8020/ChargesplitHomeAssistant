"""Fa trovare a Home Assistant l'integrazione di questo repository.

Si lancia con:  pip install pytest-homeassistant-custom-component
                pytest tests -o asyncio_mode=auto
"""
import pathlib

import pytest

P = str(pathlib.Path(__file__).resolve().parent.parent / "custom_components")


@pytest.fixture(autouse=True)
def _cartella(hass):
    import custom_components
    if P not in list(custom_components.__path__):
        custom_components.__path__.append(P)
    yield

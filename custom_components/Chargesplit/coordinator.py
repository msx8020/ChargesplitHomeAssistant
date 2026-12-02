"""Il giro di lettura periodico."""

import logging
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import ChargesplitApi, ChargesplitAuthError, ChargesplitConnectionError
from .const import DOMAIN

_LOGGER: logging.Logger = logging.getLogger(__package__)


class ChargesplitDataUpdateCoordinator(DataUpdateCoordinator):
    """Tiene l'ultimo stato letto.

    ⚠️ `data` e' un **dizionario gia' decodificato**, non piu' i byte grezzi
    della risposta: prima ogni sensore rifaceva `json.loads` a ogni lettura
    del proprio stato, tredici volte per ogni aggiornamento.
    """

    def __init__(self, hass: HomeAssistant, api: ChargesplitApi,
                 update_interval: int) -> None:
        self.api = api
        self.platforms: list[str] = []
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} {api.serial}",
            update_interval=timedelta(seconds=update_interval),
        )

    async def _async_update_data(self) -> dict:
        try:
            return await self.api.async_get_data()
        except ChargesplitAuthError as err:
            raise UpdateFailed(f"seriale o codice rifiutati: {err}") from err
        except ChargesplitConnectionError as err:
            raise UpdateFailed(f"non raggiungibile: {err}") from err

"""I comandi: corrente del pilota, blocco, pausa."""

import logging

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import ChargesplitAuthError, ChargesplitConnectionError
from .const import DOMAIN
from .coordinator import ChargesplitDataUpdateCoordinator
from .entity import ChargesplitEntity

_LOGGER = logging.getLogger(__name__)

AMPERE = [str(a) for a in range(6, 33)]


async def _manda(coordinator, comando: str, valore: str) -> None:
    """Manda un comando e **dice se non e' partito**.

    ⚠️ Prima un errore di rete o un codice rifiutato passavano in silenzio:
    il selettore tornava al suo posto e sembrava fatto. Ora Home Assistant
    mostra l'errore, e un'automazione lo vede fallire.
    """
    try:
        dati = await coordinator.api.async_request(comando, valore)
    except ChargesplitAuthError as err:
        raise HomeAssistantError(
            f"Chargesplit {coordinator.api.serial}: seriale o codice rifiutati"
        ) from err
    except ChargesplitConnectionError as err:
        raise HomeAssistantError(
            f"Chargesplit {coordinator.api.serial}: comando {comando} non inviato ({err})"
        ) from err
    # La risposta al comando porta lo stato letto in quel momento: si usa
    # subito, poi si rilegge per vedere l'effetto.
    coordinator.async_set_updated_data(dati)
    await coordinator.async_request_refresh()
LOCK_MODES = ["LOCK", "UNLOCK"]
PAUSE_MODES = ["PAUSE", "RESTART"]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        ChargesplitAmpsSelect(coordinator, entry),
        ChargesplitCommandSelect(
            coordinator, entry, "lock_mode", "Lock",
            LOCK_MODES, "LOCK"),
        ChargesplitCommandSelect(
            coordinator, entry, "pause_mode", "Pause",
            PAUSE_MODES, "PAUSERESTART"),
    ])


class ChargesplitAmpsSelect(ChargesplitEntity, SelectEntity):
    """La corrente massima del pilota.

    ⚠️ A differenza di prima **si rilegge**: l'opzione mostrata viene da
    `PILOTLIMIT` nello stato, non da quello che si era scelto l'ultima volta.
    Cambiando il limite dall'app, qui si vedeva ancora il vecchio.
    """

    entity_description = SelectEntityDescription(
        key="operation_mode",
        name="Max current",
        icon="mdi:ev-plug-type2",
        entity_category=EntityCategory.CONFIG,
    )

    def __init__(self, coordinator: ChargesplitDataUpdateCoordinator,
                 entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_options = AMPERE
        # ⚠️ Senza prefisso di dominio: e' la forma che hanno gia' gli
        # impianti installati (`<seriale>-operation_mode`).
        self._attr_unique_id = f"{coordinator.api.serial}-operation_mode"
        self._attr_name = self.entity_description.name

    @property
    def current_option(self):
        v = (self.coordinator.data or {}).get("PILOTLIMIT")
        try:
            s = str(int(float(v)))
        except (TypeError, ValueError):
            return None
        return s if s in AMPERE else None

    async def async_select_option(self, option: str) -> None:
        await _manda(self.coordinator, "PILOTCHANGE", option)


class ChargesplitCommandSelect(ChargesplitEntity, SelectEntity):
    """Blocca/sblocca e pausa/riprendi.

    ⚠️ `current_option` resta `None` di proposito: sono **pulsanti**, non
    stati. Mostrare l'ultima scelta farebbe credere che sia quella attuale,
    mentre lo stato vero della wallbox e' nel sensore `Wallbox Status`.
    """

    _attr_icon = "mdi:ev-station"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: ChargesplitDataUpdateCoordinator,
                 entry: ConfigEntry, chiave: str, nome: str,
                 opzioni: list, comando: str) -> None:
        super().__init__(coordinator, entry)
        self._attr_options = opzioni
        self._attr_name = nome
        self._comando = comando
        self._attr_unique_id = f"{coordinator.api.serial}-{chiave}"

    @property
    def current_option(self):
        return None

    async def async_select_option(self, option: str) -> None:
        await _manda(self.coordinator, self._comando, option)

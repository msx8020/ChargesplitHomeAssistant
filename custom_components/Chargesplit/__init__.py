"""Chargesplit Domus: in casa quando si puo', dal cloud quando serve."""

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .api import ChargesplitApi
from .const import (
    CHARGEPOINT_SERIAL,
    CONF_CODE,
    CONF_LOCAL_HOST,
    CONF_SYNC_INTERVAL,
    DEFAULT_SYNC_INTERVAL,
    DOMAIN,
    PLATFORMS,
)
from .coordinator import ChargesplitDataUpdateCoordinator

_LOGGER: logging.Logger = logging.getLogger(__package__)


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Porta alla forma attuale una voce creata da una versione precedente.

    ⚠️ Senza questa funzione Home Assistant **rifiuta di caricare** le voci
    gia' esistenti (versione 1) e la wallbox sparisce dopo l'aggiornamento.

    La 1 poteva avere uno spazio attorno al seriale o al codice, ricopiati a
    mano, e non sempre l'identificatore unico: con lo spazio la stessa wallbox
    si poteva configurare due volte.
    """
    if entry.version > 2:
        # Voce scritta da una versione piu' nuova di questa: non si tocca.
        return False

    if entry.version < 2:
        vecchio = str(entry.data.get(CHARGEPOINT_SERIAL, ""))
        serial = vecchio.strip()
        dati = {**entry.data,
                CHARGEPOINT_SERIAL: serial,
                CONF_CODE: str(entry.data.get(CONF_CODE, "")).strip()}

        if vecchio != serial:
            # Gli identificatori delle entita' contenevano il seriale con lo
            # spazio: si correggono, cosi' restano le stesse entita' (e le
            # automazioni che le usano) invece di nascerne di nuove.
            @callback
            def _senza_spazio(voce: er.RegistryEntry):
                if vecchio in voce.unique_id:
                    return {"new_unique_id": voce.unique_id.replace(vecchio, serial)}
                return None

            try:
                await er.async_migrate_entries(hass, entry.entry_id, _senza_spazio)
            except ValueError as err:  # identificatore gia' preso: si lascia
                _LOGGER.warning("%s: entita' non rinominate (%s)", serial, err)

        try:
            hass.config_entries.async_update_entry(entry, data=dati, version=2)
        except TypeError:  # Home Assistant prima del 2024.3
            entry.version = 2
            hass.config_entries.async_update_entry(entry, data=dati)
        _LOGGER.info("%s: configurazione portata alla versione 2", serial)

    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data.setdefault(DOMAIN, {})

    serial = entry.data[CHARGEPOINT_SERIAL]

    # L'identificatore unico e' il seriale. Le voci nate dalle versioni
    # vecchie possono non averlo: senza, la stessa wallbox si puo' aggiungere
    # una seconda volta e la scoperta in rete la ripropone.
    if entry.unique_id is None and not any(
        altra.unique_id == serial
        for altra in hass.config_entries.async_entries(DOMAIN)
        if altra.entry_id != entry.entry_id
    ):
        hass.config_entries.async_update_entry(entry, unique_id=serial)

    api = ChargesplitApi(
        hass,
        entry.data[CONF_CODE],
        serial,
        entry.data.get(CONF_LOCAL_HOST),
    )
    coordinator = ChargesplitDataUpdateCoordinator(
        hass,
        api=api,
        update_interval=entry.options.get(CONF_SYNC_INTERVAL, DEFAULT_SYNC_INTERVAL),
    )
    await coordinator.async_config_entry_first_refresh()

    # ⚠️ Una casella **per voce di configurazione**, non una sola per il
    # dominio. Prima era `hass.data[DOMAIN] = coordinator`: con due wallbox la
    # seconda sovrascriveva la prima, e le entita' della prima leggevano i
    # dati della seconda.
    hass.data[DOMAIN][entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _togli_i_fantasmi(hass, entry, serial)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


@callback
def _togli_i_fantasmi(hass: HomeAssistant, entry: ConfigEntry, serial: str) -> None:
    """Toglie da questa voce quello che non appartiene alla sua wallbox.

    Le versioni fino a ottobre 2023 tenevano un solo oggetto per tutto il
    dominio: con due wallbox, sensori e dispositivi di una finivano
    registrati sotto la voce dell'altra, col seriale sbagliato, e li'
    restavano per sempre come doppioni non disponibili.

    ⚠️ Si guarda **solo dentro questa voce** e si toglie solo cio' che porta
    un seriale diverso dal suo: le entita' buone hanno tutte il seriale
    nell'identificatore, quindi non possono essere toccate.
    """
    entita = er.async_get(hass)
    for voce in er.async_entries_for_config_entry(entita, entry.entry_id):
        if serial not in voce.unique_id:
            _LOGGER.info("%s: tolta l'entita' orfana %s", serial, voce.entity_id)
            entita.async_remove(voce.entity_id)

    dispositivi = dr.async_get(hass)
    for disp in dr.async_entries_for_config_entry(dispositivi, entry.entry_id):
        if (DOMAIN, serial) not in disp.identifiers:
            _LOGGER.info("%s: tolto il dispositivo orfano %s", serial, disp.name)
            dispositivi.async_update_device(
                disp.id, remove_config_entry_id=entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unloaded


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)

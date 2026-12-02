"""Base comune delle entita'."""

import logging

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ChargesplitDataUpdateCoordinator

_LOGGER: logging.Logger = logging.getLogger(__package__)


class ChargesplitEntity(CoordinatorEntity[ChargesplitDataUpdateCoordinator]):

    # ⚠️ Con questo a `False` (com'era) Home Assistant ricava l'identificatore
    # dal solo nome dell'entita': la prima wallbox prende
    # `sensor.voltage_l1`, la seconda `sensor.voltage_l1_2`. Oltre a essere
    # illeggibile, rende impossibile scrivere un pannello da incollare.
    #
    # A `True` l'identificatore diventa `<dispositivo>_<entita>`, cioe'
    # `sensor.chargesplit_<seriale>_voltage_l1`: **si ricava dal seriale** e
    # quindi il pannello si puo' preparare.
    #
    # ⚠️ Sulle installazioni esistenti gli identificatori gia' registrati
    # **non cambiano** — cambia solo il nome mostrato, che prende davanti
    # quello del dispositivo.
    _attr_has_entity_name = True

    def __init__(self, coordinator: ChargesplitDataUpdateCoordinator, entry) -> None:
        super().__init__(coordinator)
        self.entry = entry

    @property
    def device_info(self) -> DeviceInfo:
        dati = self.coordinator.data or {}
        return DeviceInfo(
            # Il seriale, non l'indirizzo: passando da cloud a locale il
            # dispositivo deve restare lo stesso, non nascerne un secondo.
            identifiers={(DOMAIN, self.coordinator.api.serial)},
            # "Chargesplit CH…" e non "Chargesplit Domus CH…": e' il prefisso
            # di ogni identificatore, e due parole bastano.
            name=f"Chargesplit {self.coordinator.api.serial}",
            manufacturer="Chargesplit",
            model=dati.get("MODEL") or None,
            sw_version=dati.get("FWVERS") or None,
            serial_number=self.coordinator.api.serial,
        )

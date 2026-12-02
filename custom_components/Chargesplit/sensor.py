"""I sensori: le misure della wallbox, piu' uno che dice da dove arrivano."""

import logging

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
)

from .const import DOMAIN, TRANSPORT_LOCAL
from .coordinator import ChargesplitDataUpdateCoordinator
from .entity import ChargesplitEntity

_LOGGER: logging.Logger = logging.getLogger(__package__)

# ⚠️ Le costanti vecchie (`TEMP_CELSIUS`, `POWER_KILO_WATT`,
# `ELECTRIC_POTENTIAL_VOLT`, ...) sono state **rimosse** da Home Assistant:
# con quelle l'integrazione non si caricava piu' affatto sulle versioni
# recenti. Le classi `UnitOf*` esistono dal 2022.11.
MISURE = [
    ("Voltage L1", "VOLT1", UnitOfElectricPotential.VOLT, "mdi:lightning-bolt",
     SensorDeviceClass.VOLTAGE, SensorStateClass.MEASUREMENT),
    ("Voltage L2", "VOLT2", UnitOfElectricPotential.VOLT, "mdi:lightning-bolt",
     SensorDeviceClass.VOLTAGE, SensorStateClass.MEASUREMENT),
    ("Voltage L3", "VOLT3", UnitOfElectricPotential.VOLT, "mdi:lightning-bolt",
     SensorDeviceClass.VOLTAGE, SensorStateClass.MEASUREMENT),
    ("Current", "AMP", UnitOfElectricCurrent.AMPERE, "mdi:current-ac",
     SensorDeviceClass.CURRENT, SensorStateClass.MEASUREMENT),
    ("Temperature", "TEMP", UnitOfTemperature.CELSIUS, "mdi:thermometer",
     SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT),
    ("Wallbox Status", "STATUS", None, "mdi:ev-station", None, None),
    ("Wallbox Model", "MODEL", None, "mdi:ev-station", None, None),
    ("Wallbox firmware", "FWVERS", None, "mdi:chip", None, None),
    ("Wallbox serial", "SERIAL", None, "mdi:identifier", None, None),
    ("Charged kWh", "TOTALCHARGED", UnitOfEnergy.KILO_WATT_HOUR, "mdi:speedometer",
     SensorDeviceClass.ENERGY, SensorStateClass.TOTAL_INCREASING),
    ("Pilot Amps", "PILOTLIMIT", UnitOfElectricCurrent.AMPERE, "mdi:speedometer",
     SensorDeviceClass.CURRENT, SensorStateClass.MEASUREMENT),
    ("Generated solar power", "SOLARPWR", UnitOfPower.KILO_WATT, "mdi:solar-power",
     SensorDeviceClass.POWER, SensorStateClass.MEASUREMENT),
    ("House Consumption", "HOUSEPWR", UnitOfPower.KILO_WATT, "mdi:home-lightning-bolt",
     SensorDeviceClass.POWER, SensorStateClass.MEASUREMENT),
    ("Car Charging Power", "CHARGINGPWR", UnitOfPower.KILO_WATT, "mdi:ev-station",
     SensorDeviceClass.POWER, SensorStateClass.MEASUREMENT),
]


async def async_setup_entry(hass, entry: ConfigEntry, async_add_devices):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    entita = [
        ChargesplitSensor(coordinator, entry, nome, chiave, unita, icona, dc, sc)
        for nome, chiave, unita, icona, dc, sc in MISURE
    ]
    entita.append(ChargesplitTransportSensor(coordinator, entry))
    async_add_devices(entita)


class ChargesplitSensor(ChargesplitEntity, SensorEntity):

    def __init__(self, coordinator: ChargesplitDataUpdateCoordinator,
                 entry: ConfigEntry, nome, chiave, unita, icona,
                 device_class, state_class) -> None:
        super().__init__(coordinator, entry)
        self._attr_name = nome
        self._key = chiave
        self._attr_native_unit_of_measurement = unita
        self._attr_icon = icona
        self._attr_device_class = device_class
        self._attr_state_class = state_class
        # ⚠️ **L'identificatore resta quello vecchio**, descrizione inglese e
        # seriale ripetuto compresi: `Chargesplit-<ser>-Voltage L2-<ser>`.
        # Non e' bello, ma e' quello che hanno gia' nel registro gli
        # impianti installati. Cambiarlo avrebbe creato entita' nuove e
        # lasciato orfane le vecchie, con tutte le automazioni da rifare.
        self._attr_unique_id = f"{DOMAIN}-{coordinator.api.serial}-{nome}-{coordinator.api.serial}"

    @property
    def native_value(self):
        dati = self.coordinator.data or {}
        v = dati.get(self._key)
        if v is None:
            return None
        # ⚠️ Il firmware manda i numeri come **stringhe** ("230.00"), e la
        # cloud function pure. Con una stringa in un sensore numerico HA
        # rifiuta lo stato e registra un errore a ogni aggiornamento.
        if self._attr_device_class is None:
            return v
        try:
            return float(v)
        except (TypeError, ValueError):
            return None


class ChargesplitTransportSensor(ChargesplitEntity, SensorEntity):
    """Dice se la wallbox si sta raggiungendo in casa o passando dal cloud.

    Utile per capire se i comandi sono immediati (in casa) o passano da
    Internet (cloud).
    """

    _attr_icon = "mdi:lan-connect"
    _attr_name = "Collegamento"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: ChargesplitDataUpdateCoordinator,
                 entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{DOMAIN}-{coordinator.api.serial}-transport"

    @property
    def native_value(self):
        return self.coordinator.api.transport

    @property
    def extra_state_attributes(self):
        api = self.coordinator.api
        return {
            "indirizzo": api.local_address or "—",
            "nome_mdns": api.mdns_name,
            "in_casa": api.transport == TRANSPORT_LOCAL,
        }

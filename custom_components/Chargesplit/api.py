"""Parla con la wallbox: prima in casa, e solo se non risponde passa dal cloud."""

import asyncio
import json
import logging
import time

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CLOUD_TIMEOUT,
    CLOUD_URL,
    LOCAL_PATH,
    LOCAL_RETRY_AFTER,
    LOCAL_TIMEOUT,
    TRANSPORT_CLOUD,
    TRANSPORT_LOCAL,
)

_LOGGER = logging.getLogger(__name__)


class ChargesplitAuthError(Exception):
    """Seriale o codice sbagliati."""


class ChargesplitConnectionError(Exception):
    """Non si raggiunge ne' la wallbox ne' il cloud."""


class ChargesplitApi:
    """Un solo oggetto per wallbox: tiene lui la memoria di dove risponde."""

    def __init__(self, hass: HomeAssistant, code: str, serial: str,
                 local_host: str | None = None) -> None:
        self._session = async_get_clientsession(hass)
        self.code = code
        self.serial = serial
        # Identificatore del dispositivo: resta il seriale anche quando
        # l'indirizzo cambia, perche' l'indirizzo non identifica niente.
        self.host = serial

        # Indirizzo visto dalla scoperta mDNS, se c'e' stata.
        self._discovered = local_host
        # L'indirizzo che ha funzionato per ultimo: si riprova prima quello.
        self._known_good: str | None = None
        self._retry_local_at = 0.0

        self.transport = TRANSPORT_CLOUD
        self.local_address: str | None = None

    # -- indirizzi ------------------------------------------------------------

    @property
    def mdns_name(self) -> str:
        """`chargesplit-<seriale>.local`, come lo registra il firmware."""
        return f"chargesplit-{self.serial}.local".lower()

    def _local_candidates(self) -> list[str]:
        """Gli indirizzi locali da provare, senza ripetizioni e in ordine."""
        out: list[str] = []
        for h in (self._known_good, self._discovered, self.mdns_name):
            if h and h not in out:
                out.append(h)
        return out

    @staticmethod
    def _url(host: str) -> str:
        if host.startswith("http://") or host.startswith("https://"):
            return host.rstrip("/") + LOCAL_PATH
        return f"http://{host}{LOCAL_PATH}"

    # -- trasporto ------------------------------------------------------------

    async def _post(self, url: str, data: dict, timeout: float) -> dict:
        """Una richiesta sola. Alza se non risponde o se risponde male."""
        async with self._session.post(
            url, data=data, timeout=aiohttp.ClientTimeout(total=timeout)
        ) as resp:
            testo = await resp.text()
            # ⚠️ 401 dal locale e 400 dal cloud vogliono dire la stessa cosa:
            # il segreto e' sbagliato. Non e' un problema di rete, e riprovare
            # dall'altra parte darebbe lo stesso esito: va detto subito.
            if resp.status in (400, 401, 403):
                raise ChargesplitAuthError(testo[:200])
            resp.raise_for_status()
            try:
                dati = json.loads(testo)
            except ValueError as err:
                raise ChargesplitConnectionError(
                    f"risposta non JSON da {url}: {testo[:200]}"
                ) from err
            if not isinstance(dati, dict):
                raise ChargesplitConnectionError(
                    f"risposta inattesa da {url}: {testo[:200]}"
                )
            # ⚠️ I dati devono essere **di questa wallbox**. Un indirizzo
            # locale riassegnato dal router a un'altra wallbox, o una risposta
            # sbagliata del server, non devono diventare le sue misure.
            avuto = str(dati.get("SERIAL") or "").strip()
            if avuto and avuto.lower() != self.serial.lower():
                raise ChargesplitConnectionError(
                    f"{url} ha risposto per {avuto}, non per {self.serial}"
                )
            return dati

    async def async_request(self, command: str | None = None,
                            value: str | None = None) -> dict:
        """Legge lo stato, oppure manda un comando e torna lo stato."""
        data = {"SECRET": self.code, "SERIAL": self.serial}
        if command:
            data["COMMAND"] = command
        if value is not None:
            data["VALUE"] = value

        adesso = time.monotonic()
        if adesso >= self._retry_local_at:
            for host in self._local_candidates():
                try:
                    payload = await self._post(self._url(host), data, LOCAL_TIMEOUT)
                except ChargesplitAuthError:
                    # Il codice e' sbagliato: inutile provare il cloud.
                    raise
                except (aiohttp.ClientError, asyncio.TimeoutError, OSError,
                        ChargesplitConnectionError) as err:
                    # Anche una risposta illeggibile o di un'altra wallbox:
                    # in casa non c'e' quella giusta, si passa oltre.
                    _LOGGER.debug("%s: niente in casa su %s (%s)", self.serial, host, err)
                    continue
                if self.transport != TRANSPORT_LOCAL or self._known_good != host:
                    _LOGGER.info("%s: risponde in casa su %s", self.serial, host)
                self._known_good = host
                self.local_address = host
                self.transport = TRANSPORT_LOCAL
                self._retry_local_at = 0.0
                return payload

            # Nessun indirizzo locale ha risposto.
            if self.transport == TRANSPORT_LOCAL:
                _LOGGER.info("%s: non risponde piu' in casa, torno dal cloud", self.serial)
            self._known_good = None
            self.local_address = None
            self._retry_local_at = adesso + LOCAL_RETRY_AFTER

        try:
            payload = await self._post(CLOUD_URL, data, CLOUD_TIMEOUT)
        except ChargesplitAuthError:
            raise
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as err:
            raise ChargesplitConnectionError(str(err) or type(err).__name__) from err

        self.transport = TRANSPORT_CLOUD
        return payload

    # -- comodi ---------------------------------------------------------------

    async def async_get_data(self) -> dict:
        return await self.async_request()

    async def async_test_auth(self) -> dict:
        """Usata dalla configurazione: alza se seriale o codice non vanno."""
        return await self.async_request()

    async def async_set_pilot(self, amps: str) -> dict:
        return await self.async_request("PILOTCHANGE", amps)

    async def async_lock(self, value: str) -> dict:
        return await self.async_request("LOCK", value)

    async def async_pause(self, value: str) -> dict:
        return await self.async_request("PAUSERESTART", value)

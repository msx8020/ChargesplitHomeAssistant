"""Configurazione: a mano, oppure trovandola da se' in rete."""

import logging

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback

try:  # HA 2024.9 in poi
    from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
except ImportError:  # pragma: no cover - versioni precedenti
    from homeassistant.components.zeroconf import ZeroconfServiceInfo

from .api import ChargesplitApi, ChargesplitAuthError, ChargesplitConnectionError
from .const import (
    CHARGEPOINT_SERIAL,
    CONF_CODE,
    CONF_LOCAL_HOST,
    CONF_SYNC_INTERVAL,
    DEFAULT_SYNC_INTERVAL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


class ChargesplitFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):

    VERSION = 2

    def __init__(self) -> None:
        self._errors: dict = {}
        # Riempiti dalla scoperta in rete.
        self._serial: str | None = None
        self._host: str | None = None
        self._model: str | None = None

    # -- a mano ---------------------------------------------------------------

    async def async_step_user(self, user_input=None):
        self._errors = {}
        if user_input is not None:
            serial = user_input[CHARGEPOINT_SERIAL].strip()
            codice = user_input[CONF_CODE].strip()
            # ⚠️ Prima di tutto: c'e' gia'? Le voci create dalle versioni
            # vecchie possono non avere l'identificatore unico, quindi si
            # guarda anche il seriale salvato nei dati.
            await self.async_set_unique_id(serial)
            self._abort_if_unique_id_configured()
            for voce in self._async_current_entries():
                if str(voce.data.get(CHARGEPOINT_SERIAL, "")).strip().lower() == serial.lower():
                    return self.async_abort(reason="already_configured")
            esito = await self._verifica(codice, serial)
            if esito is None:
                return self.async_create_entry(
                    title=serial,
                    data={CHARGEPOINT_SERIAL: serial, CONF_CODE: codice},
                )
            self._errors["base"] = esito
            return self._modulo(user_input)
        return self._modulo(None)

    def _modulo(self, user_input):
        dati = user_input or {}
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required(CHARGEPOINT_SERIAL,
                             default=dati.get(CHARGEPOINT_SERIAL, "")): str,
                vol.Required(CONF_CODE, default=dati.get(CONF_CODE, "")): str,
            }),
            errors=self._errors,
        )

    # -- trovata da se' -------------------------------------------------------

    async def async_step_zeroconf(self, discovery_info: ZeroconfServiceInfo):
        """La wallbox si e' annunciata in rete.

        ⚠️ Il seriale arriva dal record TXT, quindi all'utente **non si chiede
        piu'**: resta solo il codice. E' tutto il guadagno di questa strada,
        perche' il seriale e' la cosa che si sbaglia a ricopiare.
        """
        props = {str(k).lower(): v for k, v in (discovery_info.properties or {}).items()}
        serial = (props.get("serial") or "").strip()
        if not serial:
            return self.async_abort(reason="no_serial")

        self._serial = serial
        self._model = props.get("model")
        # Il nome mDNS prima dell'indirizzo: l'indirizzo il router lo cambia.
        nome = (discovery_info.hostname or "").rstrip(".")
        self._host = nome or discovery_info.host

        await self.async_set_unique_id(serial)
        # ⚠️ Aggiorna l'indirizzo anche su una voce gia' esistente: e' il caso
        # di chi l'aveva configurata quando il locale non c'era. Cosi' passa
        # in casa senza che riapra niente.
        self._abort_if_unique_id_configured(
            updates={CONF_LOCAL_HOST: self._host}
        )

        self.context["title_placeholders"] = {"serial": serial}
        return await self.async_step_zeroconf_confirm()

    async def async_step_zeroconf_confirm(self, user_input=None):
        self._errors = {}
        if user_input is not None:
            codice = user_input[CONF_CODE].strip()
            esito = await self._verifica(codice, self._serial, self._host)
            if esito is None:
                return self.async_create_entry(
                    title=self._serial,
                    data={
                        CHARGEPOINT_SERIAL: self._serial,
                        CONF_CODE: codice,
                        CONF_LOCAL_HOST: self._host,
                    },
                )
            self._errors["base"] = esito

        return self.async_show_form(
            step_id="zeroconf_confirm",
            data_schema=vol.Schema({vol.Required(CONF_CODE): str}),
            description_placeholders={
                "serial": self._serial or "",
                "model": self._model or "—",
            },
            errors=self._errors,
        )

    # -- comune ---------------------------------------------------------------

    async def _verifica(self, codice: str, serial: str, host: str | None = None):
        """`None` se va bene, altrimenti la chiave dell'errore da mostrare."""
        api = ChargesplitApi(self.hass, codice, serial, host)
        try:
            await api.async_test_auth()
        except ChargesplitAuthError:
            return "auth"
        except ChargesplitConnectionError:
            return "cannot_connect"
        except Exception:  # pragma: no cover
            _LOGGER.exception("prova di collegamento fallita")
            return "unknown"
        return None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return ChargesplitOptionsFlow(config_entry)


class ChargesplitOptionsFlow(config_entries.OptionsFlow):

    def __init__(self, voce) -> None:
        # ⚠️ In un attributo **nostro**. Scrivere `self.config_entry` dava
        # errore 500 sull'ingranaggio nelle versioni recenti di Home
        # Assistant, e non scriverlo lo dava in quelle vecchie, dove
        # l'attributo non viene riempito da solo.
        self._voce = voce

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        attuale = self._voce.options.get(CONF_SYNC_INTERVAL,
                                         DEFAULT_SYNC_INTERVAL)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Required(CONF_SYNC_INTERVAL, default=attuale):
                    vol.All(vol.Coerce(int), vol.Range(min=5, max=3600)),
            }),
        )

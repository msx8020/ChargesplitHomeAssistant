import aiohttp, pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

DOMAIN = "Chargesplit"
CLOUD = "https://europe-west1-chargesplithome.cloudfunctions.net/secureEndpoint"
A, B = "CHAAAAAAAAAAAA", "CHBBBBBBBBBBBB"

def stato(serial, **k):
    d = {"SERIAL": serial, "VOLT1": 0, "VOLT2": 0, "VOLT3": 0, "TEMP": 23.4, "STATUS": "CHARGING",
         "CHARGINGPWR": "2.00", "HOUSEPWR": "0.50", "SOLARPWR": "0.00", "AMP": 9, "FWVERS": 2.34,
         "TOTALCHARGED": "1.20", "MODEL": "WB132HS", "PILOTLIMIT": 9, "SCHEDULE": 0}
    d.update(k); return d

@pytest.fixture(autouse=True)
def _abilita(enable_custom_integrations):
    yield

def rete(mock, per_seriale, visti=None):
    """Il locale non risponde mai; il cloud risponde secondo il seriale."""
    import re
    mock.post(re.compile(r"http://.*"), exc=aiohttp.ClientConnectionError("no"))
    async def cloud(method, url, data):
        if visti is not None: visti.append(dict(data))
        r = per_seriale[data["SERIAL"]]
        if isinstance(r, Exception): raise r
        from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse
        if isinstance(r, tuple):
            return AiohttpClientMockResponse(method, url, status=r[0], text=r[1])
        return AiohttpClientMockResponse(method, url, json=r)
    mock.post(CLOUD, side_effect=cloud)

async def carica(hass, entry):
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

def valore(hass, entry, suffisso):
    reg = er.async_get(hass)
    for e in er.async_entries_for_config_entry(reg, entry.entry_id):
        if e.unique_id.endswith(suffisso) or suffisso in e.unique_id:
            return hass.states.get(e.entity_id).state
    raise KeyError(suffisso)

async def test_voce_vecchia_si_carica(hass, aioclient_mock):
    rete(aioclient_mock, {A: stato(A)})
    e = MockConfigEntry(domain=DOMAIN, version=1, data={"serial": A + " ", "code": " SKRx "}, title=A)
    await carica(hass, e)
    assert e.state is ConfigEntryState.LOADED
    assert e.version == 2 and e.data["serial"] == A and e.data["code"] == "SKRx" and e.unique_id == A
    assert valore(hass, e, "Wallbox Status") == "CHARGING"
    assert float(valore(hass, e, "Car Charging Power")) == 2.0

async def test_due_wallbox_non_si_mescolano(hass, aioclient_mock):
    rete(aioclient_mock, {A: stato(A, TEMP=11), B: stato(B, TEMP=22)})
    ea = MockConfigEntry(domain=DOMAIN, version=1, data={"serial": A, "code": "x"}, unique_id=A)
    eb = MockConfigEntry(domain=DOMAIN, version=1, data={"serial": B, "code": "y"}, unique_id=B)
    await carica(hass, ea); await carica(hass, eb)
    assert float(valore(hass, ea, "Temperature")) == 11 and float(valore(hass, eb, "Temperature")) == 22
    nomi = {hass.states.get(x.entity_id).name for x in er.async_get(hass).entities.values()}
    assert len(nomi) == len(er.async_get(hass).entities)       # nessun nome doppio

async def test_fantasmi_tolti(hass, aioclient_mock):
    rete(aioclient_mock, {A: stato(A)})
    e = MockConfigEntry(domain=DOMAIN, version=1, data={"serial": A, "code": "x"}, unique_id=A)
    e.add_to_hass(hass)
    d = dr.async_get(hass).async_get_or_create(config_entry_id=e.entry_id, identifiers={(DOMAIN, B)}, name="fantasma")
    buono = er.async_get(hass).async_get_or_create("sensor", DOMAIN, f"Chargesplit-{A}-Voltage L1-{A}", config_entry=e)
    er.async_get(hass).async_get_or_create("sensor", DOMAIN, f"Chargesplit-{B}-Voltage L1-{B}", config_entry=e, device_id=d.id)
    await hass.config_entries.async_setup(e.entry_id); await hass.async_block_till_done()
    uid = {x.unique_id for x in er.async_entries_for_config_entry(er.async_get(hass), e.entry_id)}
    assert not any(B in u for u in uid) and f"Chargesplit-{A}-Voltage L1-{A}" in uid
    assert er.async_get(hass).async_get(buono.entity_id) is not None    # la vecchia entita' buona e' la stessa
    assert dr.async_get(hass).async_get(d.id) is None

async def test_valore_mancante_e_risposte_storte(hass, aioclient_mock):
    s = stato(A); del s["VOLT2"]; s["VOLT3"] = "abc"
    rete(aioclient_mock, {A: s})
    e = MockConfigEntry(domain=DOMAIN, version=2, data={"serial": A, "code": "x"}, unique_id=A)
    await carica(hass, e)
    assert e.state is ConfigEntryState.LOADED
    assert valore(hass, e, "Voltage L2") == "unknown" and valore(hass, e, "Voltage L3") == "unknown"

@pytest.mark.parametrize("risposta", [(500, "boom"), (200, "<html>"), (200, "[1]"), stato(B), aiohttp.ClientConnectionError("x"), TimeoutError()])
async def test_errore_non_diventa_dato(hass, aioclient_mock, risposta):
    rete(aioclient_mock, {A: risposta})
    e = MockConfigEntry(domain=DOMAIN, version=2, data={"serial": A, "code": "x"}, unique_id=A)
    await carica(hass, e)
    assert e.state is ConfigEntryState.SETUP_RETRY

async def test_ingranaggio_e_intervallo(hass, aioclient_mock):
    rete(aioclient_mock, {A: stato(A)})
    e = MockConfigEntry(domain=DOMAIN, version=2, data={"serial": A, "code": "x"}, unique_id=A)
    await carica(hass, e)
    r = await hass.config_entries.options.async_init(e.entry_id)
    assert r["type"] == "form"
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"sync_interval": 15})
    await hass.async_block_till_done()
    assert e.options["sync_interval"] == 15
    assert hass.data[DOMAIN][e.entry_id].update_interval.total_seconds() == 15

async def test_doppione_rifiutato_anche_con_spazio(hass, aioclient_mock):
    rete(aioclient_mock, {A: stato(A)})
    e = MockConfigEntry(domain=DOMAIN, version=1, data={"serial": A, "code": "x"})   # senza unique_id
    await carica(hass, e)
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"serial": " " + A + " ", "code": "x"})
    assert r["type"] == "abort" and r["reason"] == "already_configured"

async def test_configurazione_nuova_e_codice_sbagliato(hass, aioclient_mock):
    rete(aioclient_mock, {A: (400, "SECRET IS WRONG"), B: stato(B)})
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"serial": A, "code": "no"})
    assert r["type"] == "form" and r["errors"] == {"base": "auth"}
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"serial": B + " ", "code": "ok"})
    assert r["type"] == "create_entry" and r["data"]["serial"] == B

async def test_comandi(hass, aioclient_mock):
    visti = []; risposte = {A: stato(A)}
    rete(aioclient_mock, risposte, visti)
    e = MockConfigEntry(domain=DOMAIN, version=2, data={"serial": A, "code": "SKRx"}, unique_id=A)
    await carica(hass, e)
    reg = er.async_get(hass)
    sel = {x.unique_id: x.entity_id for x in er.async_entries_for_config_entry(reg, e.entry_id) if x.domain == "select"}
    assert set(sel) == {f"{A}-operation_mode", f"{A}-lock_mode", f"{A}-pause_mode"}
    visti.clear()
    await hass.services.async_call("select", "select_option", {"entity_id": sel[f"{A}-pause_mode"], "option": "PAUSE"}, blocking=True)
    assert visti[0] == {"SECRET": "SKRx", "SERIAL": A, "COMMAND": "PAUSERESTART", "VALUE": "PAUSE"}
    await hass.services.async_call("select", "select_option", {"entity_id": sel[f"{A}-operation_mode"], "option": "6"}, blocking=True)
    assert any(v.get("COMMAND") == "PILOTCHANGE" and v.get("VALUE") == "6" for v in visti)
    risposte[A] = (500, "boom")
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("select", "select_option", {"entity_id": sel[f"{A}-pause_mode"], "option": "PAUSE"}, blocking=True)
    risposte[A] = TimeoutError()
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("select", "select_option", {"entity_id": sel[f"{A}-lock_mode"], "option": "LOCK"}, blocking=True)

async def test_in_casa_e_wallbox_sbagliata(hass, aioclient_mock):
    locale = f"http://chargesplit-{A.lower()}.local/secureEndpoint"
    aioclient_mock.post(locale, json=stato(A, TEMP=31))
    aioclient_mock.post(CLOUD, json=stato(A, TEMP=99))
    e = MockConfigEntry(domain=DOMAIN, version=2, data={"serial": A, "code": "x"}, unique_id=A)
    await carica(hass, e)
    assert valore(hass, e, "transport") == "local" and float(valore(hass, e, "Temperature")) == 31
    # un'altra wallbox ha preso quell'indirizzo: non si accettano i suoi dati, si passa dal cloud
    aioclient_mock.clear_requests()
    aioclient_mock.post(locale, json=stato(B, TEMP=55))
    aioclient_mock.post(CLOUD, json=stato(A, TEMP=99))
    await hass.data[DOMAIN][e.entry_id].async_refresh(); await hass.async_block_till_done()
    assert valore(hass, e, "transport") == "cloud" and float(valore(hass, e, "Temperature")) == 99

async def test_codice_rifiutato_in_casa_non_ripiega(hass, aioclient_mock):
    aioclient_mock.post(f"http://chargesplit-{A.lower()}.local/secureEndpoint", status=401, text="no")
    aioclient_mock.post(CLOUD, json=stato(A))
    e = MockConfigEntry(domain=DOMAIN, version=2, data={"serial": A, "code": "x"}, unique_id=A)
    await carica(hass, e)
    assert e.state is ConfigEntryState.SETUP_RETRY

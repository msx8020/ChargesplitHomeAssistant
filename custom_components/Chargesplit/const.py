"""Costanti dell'integrazione Chargesplit."""

NAME = "Chargesplit Domus"
DOMAIN = "Chargesplit"
VERSION = "0.1.0"

# Configurazione
CONF_CODE = "code"
CONF_SYNC_INTERVAL = "sync_interval"
CONF_LOCAL_HOST = "local_host"
CHARGEPOINT_SERIAL = "serial"
DEFAULT_SYNC_INTERVAL = 60  # secondi

CONF_MAX_CHARGING_CURRENT_KEY = "PILOTLIMIT"

# --- Trasporto ---------------------------------------------------------------
#
# La wallbox si raggiunge in due modi, e l'integrazione li prova in quest'ordine.
#
# 1. **In casa.** Dalla versione con `LocalApi` il firmware tiene un server
#    sulla porta 80 che espone lo **stesso** percorso, lo stesso segreto e gli
#    stessi campi dell'endpoint in cloud: e' nato apposta per essere un
#    sostituto esatto. Si annuncia in mDNS come `_chargesplit._tcp`.
# 2. **In cloud**, la cloud function di sempre, per i firmware vecchi che il
#    server locale non ce l'hanno.
#
# ⚠️ Il nome mDNS e' **deducibile dal solo seriale**: il firmware registra
# `chargesplit-<seriale>` tutto minuscolo. Per questo un impianto configurato
# prima che il locale esistesse passa in casa da se' dopo l'aggiornamento,
# senza che nessuno riapra la configurazione.
CLOUD_URL = "https://europe-west1-chargesplithome.cloudfunctions.net/secureEndpoint"
LOCAL_PATH = "/secureEndpoint"
ZEROCONF_TYPE = "_chargesplit._tcp.local."

# In casa si risponde in pochi millisecondi: oltre due secondi vuol dire che
# non c'e'. Il cloud ha il suo giro da fare, e gli si da' piu' tempo.
LOCAL_TIMEOUT = 2.5
CLOUD_TIMEOUT = 20

# ⚠️ Quando il locale non risponde non lo si riprova a ogni giro: con la
# wallbox spenta vorrebbero dire 2,5 secondi buttati ogni minuto, e un
# aggiornamento che arriva sempre in ritardo. Si riprova ogni cinque minuti.
LOCAL_RETRY_AFTER = 300

TRANSPORT_LOCAL = "local"
TRANSPORT_CLOUD = "cloud"

# Piattaforme
PLATFORMS = ["sensor", "select"]

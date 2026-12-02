# Chargesplit Domus EV WallBox series custom component for Home Assistant


This first integration for Chargesplit Domus Series will let you integrate your wallbox inside Home Assistant as a custom components: 

SUPPORTED MODELS:

- WB132H
- WB332P
- WB332HS
- WB132HS
- WB132PRY
- WB332PRY

INSTALLATION INSTRUCTION: 

- COPY Chargesplit folder in your HA custom components folder (replace the old one if you are updating)
- Restart the server 
- Go in SETTINGS -> DEVICE AND SERVICES -> click on ADD INTEGRATION
- Search now for CHARGESPLIT DOMUS
- When prompted for SERIAL and SECRET code insert and click submit
- You will now find in device your wallbox

UPDATING FROM A PREVIOUS VERSION:

- Replace the Chargesplit folder and restart: existing wallboxes, entities and automations are kept
- Leftover duplicate devices created by old versions are removed automatically

WHAT'S NEW IN 0.1.0:

- Local connection: wallboxes with a firmware that supports it are reached directly on your network (found automatically), all others keep using the cloud. The "Collegamento" sensor shows which one is in use
- Polling interval can be set from the integration options (cogwheel)
- Requests have a timeout, server errors are no longer taken as wallbox data, and a failed command is reported
- Works with current Home Assistant releases (tested on 2026.2)
- A ready-made dashboard is in the dashboard folder

LIMITATION:

- Through the cloud, wallbox data is refreshed about once a minute: after a command you may need to wait up to 1 minute to see the change
- Multiple wallboxes are supported: add the integration once per wallbox (one serial each)
- Single current transformer models (WB132H / WB332H /WB332P) will show same value in Home and Solar consumption as it's not possible to determine where current transformer has been installed.  WB-132S with 2 current sensors has not this limitation

WHERE DO I FIND MY SECRET CODE? 

To get your secret code please email to support@chargesplit.com indicating your wallbox serial. 
Secret code will then be integrated into app
 



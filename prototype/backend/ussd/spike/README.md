# Dimension 1 (Access): USSD + phone alerts spike

**Status: SIMULATED, throwaway.** There is no telecom network, no real money and no real SMS. This spike tests the USSD contract and the menu flow before the real FastAPI module is built in `prototype/backend/ussd/`.

**The real module now exists** in [`..`](../README.md). Use `uvicorn ussd.dev_app:app` and open `/ussd-simulator` instead of this spike. Delete this folder once the module is checked (see `prototype/docs/merge-dimension-1.md` §9).

| Item | Value |
|---|---|
| Barrier | Control and autonomy: no smartphone or data plan needed |
| Dimension | 1, Access |
| Layer | Backend (standalone test server, standard library only) |
| Data | 2 synthetic accounts in memory: Baya `+21698123456` (412.5 DT) and Sami `+21650111222` (1280 DT) |

## What it does

- **`POST /ussd`** follows the aggregator-style USSD contract:
  - Form fields: `sessionId`, `serviceCode`, `phoneNumber`, `text`.
  - `text` holds the whole typed path joined by `*`, for example `2*50111222*50`, so the server stays stateless.
  - The reply starts with `CON` (show the next screen) or `END` (close the session).
- **Menu:** `1` Balance · `2` Send (recipient → amount → confirm → PIN → receipt `FF-100x`) · `3` Daily summary · `0` Language.
- **Safety:**
  - Demo PIN `1234`, locked after 3 wrong tries.
  - 200 DT limit per transfer.
  - PIN digits are never logged.
- **Phone alerts ("SMS"):** after a transfer, both people get a push notification through [ntfy](https://ntfy.sh).
  - It runs in a background thread, so a failed alert never breaks the transfer.
  - Real SMS is not used: the Twilio trial could not send to Tunisian numbers. Options for later are an SMS aggregator or a 4G USB modem with a SIM card.
- **`GET /`** serves `phone.html`, a fake phone with a keypad. Choose Baya or Sami, then dial `*123#`.
- **`GET /receipts`** lists the receipts as JSON.

## Run it

```bash
cd prototype/backend/ussd/spike
python ussd_spike.py          # Python 3.10+, no dependencies
# open http://localhost:8000
```

Test without the browser:

```bash
# --data-urlencode keeps the "+" of the phone number (a raw "+" in form data means a space)
U="curl -s -X POST localhost:8000/ussd -d sessionId=s1 --data-urlencode serviceCode=*123# --data-urlencode phoneNumber=+21698123456"
$U --data-urlencode "text="               # main menu
$U --data-urlencode "text=1*1234"         # balance with PIN
```

## Get the alerts on your phone

1. On first run the script creates `ntfy_topic.txt`, which holds a random topic name. **This file is git-ignored on purpose:** anyone who knows the topic can read the alerts.
2. The server prints two topics at startup, one for Baya and one for Sami.
3. Install the ntfy app (iOS or Android), tap **Subscribe**, and enter a topic.
4. Make a transfer on the fake phone. The alert arrives within a few seconds.

## Known limits (to handle in the real module)

- Accounts live in memory, and transfers do not go through Fineract yet.
- Real USSD screens hold about 182 characters, or about 70 in Arabic. Sessions last 2–3 minutes and each reply must arrive within seconds.
- A real launch needs a contract with a telecom operator or a USSD aggregator.
- The texts still say "FinForAll"; rename them to IncluMe in the real module.

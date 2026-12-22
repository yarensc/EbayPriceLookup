# Book Lookup

Scan a book barcode on an Android phone and see the highest current used eBay list price.

## Setup

Python 3.11 or newer is required. From the repo root:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
```

Edit `.env`. The server reads that file on startup. `.env` is not committed.

### API_SHARED_SECRET

Required. Choose any long random string. This is not an eBay password.

The phone sends this value with each lookup. The page asks for it on first open and stores it in the browser. If the server rejects it, enter the same string again.

The server will not start while this is empty.

### EBAY_CLIENT_ID and EBAY_CLIENT_SECRET

Required for prices. Without them the page still opens, and a lookup reports that eBay credentials are not configured.

1. Sign in at [developer.ebay.com](https://developer.ebay.com/).
2. Open [Application Keys](https://developer.ebay.com/my/keys).
3. Create a keyset if you do not already have one.
4. Copy the **Production** keyset, not Sandbox. This app calls `https://api.ebay.com`.
5. Put **App ID (Client ID)** in `EBAY_CLIENT_ID`.
6. Put **Cert ID (Client Secret)** in `EBAY_CLIENT_SECRET`.

The Dev ID is unused. No redirect URL or user login is required. The server creates its own application token and keeps these keys off the phone.

### Optional

| Variable | Default | Purpose |
| --- | --- | --- |
| `EBAY_BOOKS_CATEGORY_ID` | `267` | eBay US Books category used for keyword search |
| `DATA_PATH` | `data/scans.sqlite` | Where scan history is stored |

Leave them commented out unless you need to change them.

## Run

From the repo root, with the virtual environment active:

```powershell
.\.venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` on the computer, enter `API_SHARED_SECRET`, and scan or type an ISBN.

The camera on a phone needs HTTPS. `http://localhost` works for the camera only on that same computer. A phone on the local network or on mobile data needs an HTTPS address that can reach this server.

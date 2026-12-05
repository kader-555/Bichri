# Bichri - Backend (Django + DRF)

REST API for the Bichri marketplace. Django project root: `BackEnd/bichri`
(`manage.py`, apps `accounts`, `products`, `promotions`).

## Configuration (environment variables)

Settings are read from environment variables. Nothing secret is stored in the code.

| Variable | Required | Example | Notes |
| --- | --- | --- | --- |
| `DJANGO_SECRET_KEY` | **yes** in production | a long random string | The app refuses to start without it when `DEBUG` is off. Generate one with `python -c "import secrets; print(secrets.token_urlsafe(50))"`. |
| `DJANGO_DEBUG` | no | `1` | Debug mode is **off** unless this is `1`. Use `1` only on your own PC. |
| `DJANGO_ALLOWED_HOSTS` | yes in production | `bichriproject.pythonanywhere.com` | Comma-separated. Default: `localhost,127.0.0.1`. |
| `DJANGO_CORS_ORIGINS` | yes in production | `https://bichri-app.netlify.app` | Comma-separated frontend origins. Default: `http://localhost:4200,http://127.0.0.1:4200`. |
| `DJANGO_PC_LAN_IP` | no (dev only) | `192.168.1.16` | Only used when `DEBUG` is on: adds the IP to the allowed hosts and `http://<ip>:4200` to the CORS origins, so a phone on the same Wi-Fi can use the app. |
| `DJANGO_LOGIN_RATE` | no | `10/min` | Login attempts allowed per client IP. Default `10/min`. |
| `DJANGO_NUM_PROXIES` | no | `1` | Proxies in front of Django, used to find the client IP for the login limit. Default `1` (PythonAnywhere). |

### PythonAnywhere

Set the variables at the top of the WSGI file (Web tab -> "WSGI configuration file"),
before Django is loaded:

```python
import os
os.environ["DJANGO_SECRET_KEY"] = "<new random key>"
os.environ["DJANGO_ALLOWED_HOSTS"] = "bichriproject.pythonanywhere.com"
os.environ["DJANGO_CORS_ORIGINS"] = "https://bichri-app.netlify.app"
```

Then reload the web app. Do **not** set `DJANGO_DEBUG` there.

> The old secret key is in the git history. Use a **new** key on the server.
> Changing the key logs every user out once (their tokens were signed with the old key).

After pulling a version that adds migrations, run in a PythonAnywhere Bash console:

```bash
python manage.py migrate
```

(For example, the refresh-token blacklist added in December 2026 needs its tables, otherwise login fails.)

## Running locally

```bash
cd BackEnd
python -m venv .venv
.venv\Scripts\activate            # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r bichri/requirements.txt
cd bichri
set DJANGO_DEBUG=1                # PowerShell: $env:DJANGO_DEBUG = "1"
python manage.py migrate
python manage.py runserver 0.0.0.0:8000
```

The frontend expects the API on port 8000 of the same machine.

## Tests

```bash
set DJANGO_DEBUG=1                # or set DJANGO_SECRET_KEY
python manage.py test
```

Tests use a temporary database and a temporary media folder; they never touch
`db.sqlite3` or `media/`.

## Sessions and tokens

- Login (`POST /accounts/login/`) returns a JWT pair: access (30 min) and refresh (7 days).
- Login is limited to `DJANGO_LOGIN_RATE` attempts per client IP; more attempts get HTTP 429.
- Changing the password blacklists all of the user's refresh tokens: every device has to log
  in again once its access token expires.
- Refresh-token rotation is off on purpose: the frontend keeps the first refresh token.

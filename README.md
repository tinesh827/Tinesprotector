# DEVELOPER ZENONOG ERA - Protect API

APK protection API: upload an APK, get the protected APK back.

## Endpoints

- `GET /api/v1/status` -> `{"ok":true}`
- `POST /api/v1/protect`
  - header: `X-API-Key: <key>` (ya `?key=<key>`)
  - body: APK binary (raw) ya multipart field `apk`
  - optional: `?name=app.apk`, `?flags=1023`, `?async=1`
  - response: protected APK (sync) ya `{"ok":true,"job":"<id>"}` (async)
- `GET /api/v1/result/<job>` -> job ka APK

## Env

- `API_KEYS` - comma separated keys, e.g. `zn_abc,zn_def` (khaali = koi key check nahi)
- `MAX_MB` - max upload size (default 200)
- `PORT` - server port (default 8080)

## Run locally

    pip install -r requirements.txt
    API_KEYS=zn_test python app.py

Test:

    curl -H "X-API-Key: zn_test" --data-binary @app.apk \
      "http://localhost:8080/api/v1/protect?name=app.apk" -o out.apk

## Deploy

Railway / Render / Koyeb / Google Cloud Run / kisi bhi VPS:
Dockerfile build karke service start kar do, `API_KEYS` env set karo.

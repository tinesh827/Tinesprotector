import os
import shutil
import subprocess
import tempfile
import threading
import time
import uuid

from flask import Flask, jsonify, request, send_file

APP_DIR = os.path.dirname(os.path.abspath(__file__))

# engine.zip ko ek baar extract kar lo (engine/ aur cli_out/ bana deta hai)
try:
    if not os.path.isdir(os.path.join(APP_DIR, "engine")) or not os.path.isdir(os.path.join(APP_DIR, "cli_out")):
        import zipfile
        z = os.path.join(APP_DIR, "engine.zip")
        if os.path.exists(z):
            with zipfile.ZipFile(z) as zf:
                zf.extractall(APP_DIR)
except Exception:
    pass
ENGINE_DIR = os.path.join(APP_DIR, "engine")
JAR = os.path.join(ENGINE_DIR, "app.jar")
CLI_DIR = os.path.join(APP_DIR, "cli_out")
ASSETS = os.path.join(ENGINE_DIR, "assets")
JAVA = os.environ.get("JAVA_BIN", "java")

API_KEYS = [k.strip() for k in os.environ.get("API_KEYS", "").split(",") if k.strip()]
MAX_MB = int(os.environ.get("MAX_MB", "200"))

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_MB * 1024 * 1024

JOBS = {}
JOBS_LOCK = threading.Lock()
JOB_TTL = 3600


def _key_ok(req):
    k = (req.headers.get("X-API-Key") or req.args.get("key") or "").strip()
    if not API_KEYS:
        return True
    return k in API_KEYS


def _cleanup():
    now = time.time()
    with JOBS_LOCK:
        for jid in list(JOBS.keys()):
            j = JOBS[jid]
            if now - j["t"] > JOB_TTL:
                try:
                    shutil.rmtree(j["dir"], ignore_errors=True)
                except Exception:
                    pass
                JOBS.pop(jid, None)


def _run_engine(in_apk, out_apk, flags):
    cp = JAR + ":" + CLI_DIR
    cmd = [
        JAVA, "-Xverify:none", "-Xmx768m", "-cp", cp,
        "ProtectCli", in_apk, out_apk, str(flags), ASSETS,
    ]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
    return p.returncode == 0, p.stdout.decode("utf-8", "replace")[-4000:]


def _work(jid, in_path, name, flags):
    j = JOBS[jid]
    try:
        out_path = os.path.join(j["dir"], "out.apk")
        ok, log = _run_engine(in_path, out_path, flags)
        if not ok or not os.path.exists(out_path):
            j["state"] = "error"
            j["error"] = "protect failed"
            j["log"] = log
            return
        j["out"] = out_path
        j["name"] = name
        j["state"] = "done"
    except Exception as e:
        j["state"] = "error"
        j["error"] = str(e)


@app.route("/")
def index():
    return jsonify({
        "ok": True,
        "service": "DEVELOPER ZENONOG ERA protect API",
        "endpoints": ["/api/v1/status", "/api/v1/protect"],
    })


@app.route("/api/v1/status")
def status():
    return jsonify({"ok": True, "service": "DEVELOPER ZENONOG ERA", "max_mb": MAX_MB})


@app.route("/api/v1/protect", methods=["POST"])
def protect():
    if not _key_ok(request):
        return jsonify({"ok": False, "error": "bad api key"}), 401
    _cleanup()

    flags = 1023
    try:
        if request.args.get("flags"):
            flags = int(request.args.get("flags"))
    except Exception:
        pass

    name = (request.args.get("name") or "").strip() or "app.apk"
    if not name.lower().endswith(".apk"):
        name = name + ".apk"

    data = None
    if request.files and "apk" in request.files:
        data = request.files["apk"].read()
    elif request.files and len(request.files) > 0:
        f = list(request.files.values())[0]
        data = f.read()
    else:
        data = request.get_data()

    if not data or len(data) < 1000:
        return jsonify({"ok": False, "error": "no apk body"}), 400

    jid = uuid.uuid4().hex
    d = tempfile.mkdtemp(prefix="zn_")
    in_path = os.path.join(d, "in.apk")
    with open(in_path, "wb") as fh:
        fh.write(data)

    with JOBS_LOCK:
        JOBS[jid] = {"state": "running", "dir": d, "t": time.time()}

    async_mode = request.args.get("async") in ("1", "true", "yes")
    if async_mode:
        t = threading.Thread(target=_work, args=(jid, in_path, name, flags))
        t.daemon = True
        t.start()
        return jsonify({"ok": True, "job": jid, "status": "/api/v1/result/" + jid})

    _work(jid, in_path, name, flags)
    j = JOBS.get(jid)
    if not j or j.get("state") != "done":
        return jsonify({"ok": False, "error": "protect failed", "log": (j or {}).get("log", "")}), 500

    return send_file(j["out"], mimetype="application/vnd.android.package-archive",
                     as_attachment=True, download_name=name)


@app.route("/api/v1/result/<jid>")
def result(jid):
    if not _key_ok(request):
        return jsonify({"ok": False, "error": "bad api key"}), 401
    j = JOBS.get(jid)
    if not j:
        return jsonify({"ok": False, "error": "no such job"}), 404
    if j["state"] == "error":
        return jsonify({"ok": False, "error": j.get("error", "failed")}), 500
    if j["state"] != "done":
        return jsonify({"ok": False, "state": j["state"]}), 202
    return send_file(j["out"], mimetype="application/vnd.android.package-archive",
                     as_attachment=True, download_name=j.get("name", "app.apk"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    app.run(host="0.0.0.0", port=port)

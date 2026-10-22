"""Flask front door for localhost and Tailscale's private HTTPS proxy."""
import io
import json
from pathlib import Path
from urllib.parse import urlsplit

import qrcode
import requests
from flask import Flask, Response, abort, render_template_string, request, stream_with_context, send_from_directory

from app.paths import MOSS as ROOT
UPSTREAM = "http://127.0.0.1:7860"
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 128 * 1024 * 1024
HOP_HEADERS = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
               "te", "trailer", "transfer-encoding", "upgrade"}


@app.get("/")
def home():
    return send_from_directory(ROOT.parents[1] / "app" / "web", "index.html", max_age=0)


@app.get("/assets/<name>")
def assets(name):
    if name=='context.js':return send_from_directory(ROOT.parents[1]/'app/web',name,max_age=0)
    if name in ("opengym-logo.png", "apple-touch-icon.png", "icon-192.png", "icon-512.png", "brand-mark.png", "favicon-32.png"):
        return send_from_directory(ROOT.parents[1] / "app" / "web" / "branding", name, max_age=0)
    if name not in ("chat-voice.js", "chat-voice.css", "privacy.js", "privacy.css", "app.css", "features.css", "audio.css", "audio.js", "navigation.css", "spaces.js", "settings.css", "settings.js", "theme.css", "theme.js", "polish.css", "polish.js", "controls.css", "controls.js", "i18n.js", "i18n.css", "energy.js", "energy.css", "thumbnails.js", "thumbnails.css", "viewer.js", "viewer.css", "conversations.js", "conversations.css", "plugins.js", "gallery.css", "gallery.js", "recorder.css", "audio-recorder.js", "recorder.js", "app.js", "chats.js", "coding.js", "project-browser.js", "voices.js", "icon.svg"):
        abort(404)
    return send_from_directory(ROOT.parents[1] / "app" / "web", name, max_age=0)


@app.get("/apple-touch-icon.png")
@app.get("/apple-touch-icon-precomposed.png")
def apple_touch_icon():
    return send_from_directory(ROOT.parents[1] / "app" / "web" / "branding", "apple-touch-icon.png", max_age=0)


@app.get("/favicon.ico")
def favicon():
    return send_from_directory(ROOT.parents[1] / "app" / "web" / "branding", "favicon.ico", max_age=0)


@app.get("/manifest.webmanifest")
def web_manifest():
    return send_from_directory(ROOT.parents[1] / "app" / "web", "manifest.webmanifest",
        mimetype="application/manifest+json", max_age=0)


@app.route("/api/<path:path>", methods=["GET", "POST"])
def gym_api(path):
    origin = request.headers.get("Origin")
    if request.method == "POST" and origin and urlsplit(origin).netloc != request.host:
        abort(403)
    return studio("opengym/" + path)


def phone_settings():
    try:
        return json.loads((ROOT / "phone-access.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {"url": "", "local_url": "http://127.0.0.1:7861"}


@app.get("/studio-health")
def health():
    try:
        response = requests.get(UPSTREAM + "/", timeout=3, proxies={"http": "", "https": ""})
        ready = response.status_code == 200 and '"OpenGym"' in response.text
    except requests.RequestException:
        ready = False
    return {"service": "moss-studio-flask", "name": "OpenGym", "backend_ready": ready}


@app.get("/phone")
def phone():
    settings = phone_settings()
    return render_template_string("""<!doctype html><html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>OpenGym on your phone</title><style>
*{box-sizing:border-box}body{margin:0;background:#f5f7f3;color:#243523;font:17px/1.55 'Segoe UI',Arial,sans-serif}
main{max-width:580px;margin:5vh auto;padding:28px}h1{font-size:clamp(29px,7vw,42px);line-height:1.13;letter-spacing:-.04em}
.eyebrow{font:600 11px/1.5 Consolas,monospace;letter-spacing:.16em;color:#507444}
.card{background:white;padding:24px;border:1px solid #dce4d6;border-radius:20px;margin-top:24px}
.qr{display:block;width:min(100%,260px);height:auto;margin:0 auto 18px;border-radius:8px}
a{color:#315d27;overflow-wrap:anywhere}button,.button{display:block;width:100%;padding:13px 18px;min-height:48px;border:0;border-radius:12px;background:#3b632f;color:white;font:600 16px 'Segoe UI',Arial;text-decoration:none;text-align:center;cursor:pointer;margin-top:16px}
.secondary{background:#edf2e8;color:#31552a}small{color:#5c6b56}p{margin:12px 0}
</style></head><body><main><div class="eyebrow">OPENGYM · YOUR LOCAL AI PLAYGROUND</div>
<h1>Your ideas.<br>On every device.</h1>
<p>Keep this PC awake and the studio running. Connect your phone to Tailscale, then scan the code or open the link.</p>
<div class="card">{% if url %}<img class="qr" src="/phone-qr.png" alt="QR code for your private studio address">
<a href="{{ url }}">{{ url }}</a><a class="button" href="{{ url }}">Open private studio</a>
<button class="secondary" id="copy" data-url="{{ url }}" onclick="navigator.clipboard.writeText(this.dataset.url).then(()=>{this.textContent='Link copied'})">Copy link</button>
{% else %}<p>Tailscale access has not been configured yet.</p>{% endif %}
<p><small>The connection stays within your tailnet. Photos and prompts are processed on this PC.</small></p></div>
<a class="button secondary" href="/">Back to OpenGym</a></main></body></html>""", url=settings.get("url", ""))


@app.get("/phone-qr.png")
def phone_qr():
    url = phone_settings().get("url", "")
    if not url:
        return "No phone address configured", 404
    output = io.BytesIO()
    qrcode.make(url).save(output, format="PNG")
    return Response(output.getvalue(), mimetype="image/png")


@app.route("/", defaults={"path": ""}, methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"])
@app.route("/<path:path>", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"])
def studio(path):
    target = UPSTREAM + "/" + path
    if request.query_string:
        target += "?" + request.query_string.decode("latin-1")
    headers = {key: value for key, value in request.headers if key.lower() not in HOP_HEADERS | {"content-length"}}
    headers["Accept-Encoding"] = "identity"
    headers["X-Forwarded-Host"] = request.host
    headers["X-Forwarded-Proto"] = request.headers.get("X-Forwarded-Proto", request.scheme)
    try:
        response = requests.request(request.method, target, headers=headers,
                                    data=request.get_data(cache=False), stream=True,
                                    allow_redirects=False, timeout=(5, 3600),
                                    proxies={"http": "", "https": ""})
    except requests.RequestException:
        return "OpenGym is starting. Please refresh in a few seconds.", 503
    outgoing = [(key, value) for key, value in response.headers.items()
                if key.lower() not in HOP_HEADERS | {"content-encoding", "content-length"}]
    if "Location" in response.headers:
        location = response.headers["Location"].replace(UPSTREAM, f"{headers['X-Forwarded-Proto']}://{request.host}")
        outgoing = [(key, location if key.lower() == "location" else value) for key, value in outgoing]
    if "text/event-stream" in response.headers.get("Content-Type", ""):
        outgoing.extend([("X-Accel-Buffering", "no"), ("Cache-Control", "no-cache")])

    def body():
        try:
            for chunk in response.iter_content(chunk_size=65536):
                if chunk:
                    yield chunk
        finally:
            response.close()

    return Response(stream_with_context(body()), status=response.status_code, headers=outgoing,
                    direct_passthrough=True)

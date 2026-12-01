#!/usr/bin/env python3
"""
Rick Rely — Graphical Local Web Wizard (Zero Dependencies)
Runs a local web UI on http://127.0.0.1:8787 to deploy to Cloudflare and generate VLESS + QR + Mihomo configs.
"""

import json
import threading
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

from qr import to_svg
from setup import (
    OUTPUT_DIR,
    WORKER_FILE,
    CloudflareClient,
    build_mihomo_yaml,
    build_vless_uri,
)

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Rick Rely — Cloudflare VLESS Wizard</title>
<style>
  :root {
    --bg: #0b0f17;
    --card: #131a26;
    --border: #233044;
    --text: #e6edf7;
    --muted: #8fa1b9;
    --accent: #f97316;
    --accent-hover: #ea580c;
    --ok: #22c55e;
    --err: #ef4444;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: radial-gradient(circle at top, #162033 0%, var(--bg) 60%);
    color: var(--text);
    min-height: 100vh;
    padding: 32px 16px;
  }
  .wrap { max-width: 760px; margin: 0 auto; }
  .header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 24px; }
  .title { font-size: 26px; font-weight: 700; margin: 0; }
  .badge {
    font-size: 12px; padding: 4px 10px; border-radius: 999px;
    background: rgba(249,115,22,0.15); color: var(--accent); border: 1px solid rgba(249,115,22,0.35);
  }
  .card {
    background: var(--card); border: 1px solid var(--border); border-radius: 14px;
    padding: 22px; margin-bottom: 18px; box-shadow: 0 12px 32px rgba(0,0,0,0.35);
  }
  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
  @media (max-width: 640px) { .grid { grid-template-columns: 1fr; } }
  label { display: block; font-size: 13px; color: var(--muted); margin-bottom: 6px; }
  input, select {
    width: 100%; padding: 10px 12px; border-radius: 8px;
    border: 1px solid var(--border); background: #0d131d; color: var(--text);
    font-size: 14px; outline: none;
  }
  input:focus, select:focus { border-color: var(--accent); }
  .row { margin-bottom: 14px; }
  .btn {
    display: inline-flex; align-items: center; justify-content: center; gap: 8px;
    padding: 11px 18px; border-radius: 9px; border: none; cursor: pointer;
    font-size: 14px; font-weight: 600; transition: 0.15s;
  }
  .btn-primary { background: var(--accent); color: #fff; width: 100%; }
  .btn-primary:hover { background: var(--accent-hover); }
  .btn-secondary { background: #1e293b; color: var(--text); border: 1px solid var(--border); }
  .btn-secondary:hover { background: #283548; }
  .btn:disabled { opacity: 0.6; cursor: not-allowed; }
  .actions { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 12px; }
  .status { margin-top: 12px; font-size: 13px; white-space: pre-wrap; }
  .status.ok { color: var(--ok); }
  .status.err { color: var(--err); }
  .result { display: none; }
  .result.show { display: block; }
  .qr-box {
    display: flex; flex-direction: column; align-items: center; gap: 12px;
    background: #ffffff; padding: 16px; border-radius: 12px; width: fit-content; margin: 0 auto 16px;
  }
  .uri-box {
    background: #0d131d; border: 1px solid var(--border); border-radius: 8px;
    padding: 12px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 12px; word-break: break-all; color: #cbd5e1;
  }
  .hint { font-size: 12px; color: var(--muted); margin-top: 4px; }
</style>
</head>
<body>
<div class="wrap">
  <div class="header">
    <h1 class="title">Rick Rely Wizard</h1>
    <span class="badge">Cloudflare VLESS-WS + Mihomo</span>
  </div>

  <div class="card">
    <div class="grid">
      <div class="row">
        <label>Cloudflare Email (for Global API Key)</label>
        <input id="email" type="email" placeholder="you@example.com (optional for API Token)" />
      </div>
      <div class="row">
        <label>Cloudflare API Key or Token</label>
        <input id="apiKey" type="password" placeholder="Global API Key or Scoped Token" />
      </div>
    </div>

    <div class="actions" style="margin-bottom: 16px;">
      <button class="btn btn-secondary" type="button" onclick="discoverAccount()">Discover Domains</button>
      <span id="discoverMsg" class="hint" style="align-self:center;"></span>
    </div>

    <div class="grid">
      <div class="row">
        <label>Worker Name</label>
        <input id="workerName" value="rr-bridge" placeholder="rr-bridge" />
      </div>
      <div class="row">
        <label>Custom Domain (optional, recommended for Iran)</label>
        <input id="customDomain" placeholder="e.g. rick.yourdomain.com (leave blank for workers.dev)" list="zoneSuggestions" />
        <datalist id="zoneSuggestions"></datalist>
      </div>
      <div class="row">
        <label>ProxyIP (optional, for Cloudflare-hosted sites)</label>
        <input id="proxyIp" placeholder="Leave blank if not needed" />
      </div>
      <div class="row">
        <label>Clean Cloudflare IP (optional)</label>
        <input id="cleanIp" placeholder="Leave blank to use worker domain" />
      </div>
    </div>

    <button id="deployBtn" class="btn btn-primary" type="button" onclick="deployWorker()">
      Deploy Worker &amp; Generate Config
    </button>
    <div id="status" class="status"></div>
  </div>

  <div id="resultCard" class="card result">
    <h3 style="margin-top:0;">Ready to Connect</h3>
    <div id="qrBox" class="qr-box"></div>
    <label>VLESS URI (Import into Streisand / Hiddify / V2Box / V2Ray)</label>
    <div id="vlessUri" class="uri-box"></div>
    <div class="actions">
      <button class="btn btn-primary" style="width:auto;" type="button" onclick="copyUri()">Copy VLESS URI</button>
      <a class="btn btn-secondary" href="/download/mihomo-config.yaml" download="mihomo-config.yaml">Download Mihomo TUN Config</a>
      <a class="btn btn-secondary" href="/download/mihomo-proxy-only.yaml" download="mihomo-proxy-only.yaml">Download Mihomo Proxy Config</a>
    </div>
  </div>
</div>

<script>
let lastUri = "";

async function discoverAccount() {
  const apiKey = document.getElementById("apiKey").value.trim();
  const email = document.getElementById("email").value.trim();
  const msg = document.getElementById("discoverMsg");
  if (!apiKey) { msg.textContent = "Enter API Key / Token first."; return; }
  msg.textContent = "Checking Cloudflare...";
  try {
    const res = await fetch("/api/discover", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ apiKey, email })
    });
    const data = await res.json();
    if (!res.ok) { msg.textContent = data.error || "Discovery failed"; return; }
    const dl = document.getElementById("zoneSuggestions");
    dl.innerHTML = "";
    (data.zones || []).forEach(z => {
      const opt = document.createElement("option");
      opt.value = "rick." + z;
      dl.appendChild(opt);
    });
    msg.textContent = `Account: ${data.accountName} | Zones: ${(data.zones || []).join(", ") || "none"}`;
  } catch (e) {
    msg.textContent = "Error: " + e.message;
  }
}

async function deployWorker() {
  const btn = document.getElementById("deployBtn");
  const status = document.getElementById("status");
  const payload = {
    email: document.getElementById("email").value.trim(),
    apiKey: document.getElementById("apiKey").value.trim(),
    workerName: document.getElementById("workerName").value.trim() || "rr-bridge",
    customDomain: document.getElementById("customDomain").value.trim(),
    proxyIp: document.getElementById("proxyIp").value.trim(),
    cleanIp: document.getElementById("cleanIp").value.trim()
  };
  if (!payload.apiKey) {
    status.className = "status err";
    status.textContent = "Please enter your Cloudflare API Key or Token.";
    return;
  }
  btn.disabled = true;
  status.className = "status";
  status.textContent = "Deploying Worker to Cloudflare...";
  try {
    const res = await fetch("/api/deploy", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok) {
      status.className = "status err";
      status.textContent = data.error || "Deployment failed.";
      return;
    }
    status.className = "status ok";
    status.textContent = `Deployed! Worker URL: https://${data.sniHost}\nUUID: ${data.uuid}`;
    lastUri = data.vlessUri;
    document.getElementById("vlessUri").textContent = data.vlessUri;
    document.getElementById("qrBox").innerHTML = data.qrSvg;
    document.getElementById("resultCard").classList.add("show");
  } catch (e) {
    status.className = "status err";
    status.textContent = "Request failed: " + e.message;
  } finally {
    btn.disabled = false;
  }
}

function copyUri() {
  if (!lastUri) return;
  navigator.clipboard.writeText(lastUri);
  const status = document.getElementById("status");
  status.className = "status ok";
  status.textContent = "VLESS URI copied to clipboard!";
}
</script>
</body>
</html>
"""


class WizardHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_json(self, code: int, obj: dict):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self):
        if self.path == "/" or self.path == "/index.html":
            body = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if self.path in ("/download/mihomo-config.yaml", "/download/mihomo-proxy-only.yaml"):
            fname = self.path.split("/")[-1]
            fpath = OUTPUT_DIR / fname
            if not fpath.exists():
                self.send_error(404, "Config not generated yet")
                return
            data = fpath.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/x-yaml; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        self.send_error(404)

    def do_POST(self):
        if self.path == "/api/discover":
            try:
                body = self._read_json()
                cf = CloudflareClient(body.get("apiKey", ""), body.get("email", ""))
                acc_resp = cf.request("/accounts")
                if not acc_resp.get("success") or not acc_resp.get("result"):
                    self._send_json(400, {"error": str(acc_resp.get("errors"))})
                    return
                acc = acc_resp["result"][0]
                zones_resp = cf.request("/zones?status=active")
                zones = [z["name"] for z in zones_resp.get("result", [])] if zones_resp.get("success") else []
                self._send_json(200, {"accountName": acc["name"], "accountId": acc["id"], "zones": zones})
            except Exception as e:
                self._send_json(500, {"error": str(e)})
            return

        if self.path == "/api/deploy":
            try:
                body = self._read_json()
                cf = CloudflareClient(body.get("apiKey", ""), body.get("email", ""))
                acc_resp = cf.request("/accounts")
                if not acc_resp.get("success") or not acc_resp.get("result"):
                    self._send_json(400, {"error": f"Auth failed: {acc_resp.get('errors')}"})
                    return
                account_id = acc_resp["result"][0]["id"]
                worker_name = body.get("workerName") or "rr-bridge"
                worker_uuid = str(uuid.uuid4())
                proxy_ip = body.get("proxyIp", "")
                custom_domain = body.get("customDomain", "")
                clean_ip = body.get("cleanIp", "")

                source = WORKER_FILE.read_text(encoding="utf-8")
                source = source.replace("__UUID_PLACEHOLDER__", worker_uuid)
                source = source.replace("__PROXY_IP_PLACEHOLDER__", proxy_ip)

                dep = cf.upload_worker(account_id, worker_name, source, worker_uuid, proxy_ip)
                if not dep.get("success"):
                    self._send_json(400, {"error": f"Deploy failed: {dep.get('errors')}"})
                    return

                cf.request(
                    f"/accounts/{account_id}/workers/scripts/{worker_name}/subdomain",
                    method="POST",
                    data={"enabled": True},
                )
                sub_resp = cf.request(f"/accounts/{account_id}/workers/subdomain")
                subdomain = sub_resp.get("result", {}).get("subdomain", "")
                active_host = f"{worker_name}.{subdomain}.workers.dev" if subdomain else ""

                if custom_domain:
                    zones_resp = cf.request("/zones?status=active")
                    zones = zones_resp.get("result", []) if zones_resp.get("success") else []
                    matched = next(
                        (z for z in zones if custom_domain == z["name"] or custom_domain.endswith("." + z["name"])),
                        None,
                    )
                    if matched:
                        dom_resp = cf.request(
                            f"/accounts/{account_id}/workers/domains",
                            method="PUT",
                            data={
                                "environment": "production",
                                "hostname": custom_domain,
                                "service": worker_name,
                                "zone_id": matched["id"],
                            },
                        )
                        if dom_resp.get("success"):
                            active_host = custom_domain

                if not active_host:
                    self._send_json(500, {"error": "Could not determine worker hostname"})
                    return

                connect_host = clean_ip or active_host
                vless_uri = build_vless_uri(worker_uuid, connect_host, active_host, label=f"Rick-Rely ({active_host})")
                qr_svg = to_svg(vless_uri)

                OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
                (OUTPUT_DIR / "vless-uri.txt").write_text(vless_uri + "\n", encoding="utf-8")
                (OUTPUT_DIR / "vless-qr.svg").write_text(qr_svg, encoding="utf-8")
                (OUTPUT_DIR / "mihomo-config.yaml").write_text(
                    build_mihomo_yaml(worker_uuid, connect_host, active_host, enable_tun=True), encoding="utf-8"
                )
                (OUTPUT_DIR / "mihomo-proxy-only.yaml").write_text(
                    build_mihomo_yaml(worker_uuid, connect_host, active_host, enable_tun=False), encoding="utf-8"
                )

                self._send_json(
                    200,
                    {
                        "sniHost": active_host,
                        "connectHost": connect_host,
                        "uuid": worker_uuid,
                        "vlessUri": vless_uri,
                        "qrSvg": qr_svg,
                    },
                )
            except Exception as e:
                self._send_json(500, {"error": str(e)})
            return

        self.send_error(404)


def run_gui(port: int = 8787, open_browser: bool = True):
    server = None
    for candidate in range(port, port + 10):
        try:
            server = HTTPServer(("127.0.0.1", candidate), WizardHandler)
            port = candidate
            break
        except OSError:
            continue
    if server is None:
        raise RuntimeError(f"No free port found in range {port}-{port + 9}")
    url = f"http://127.0.0.1:{port}"
    print(f"Rick Rely GUI Wizard running at {url} (Press Ctrl+C to stop)", flush=True)
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down GUI wizard.")
        server.server_close()


if __name__ == "__main__":
    run_gui()

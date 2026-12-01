#!/usr/bin/env python3
"""
Rick Rely — One-Click Cloudflare VLESS-WS Deployer & macOS Mihomo/V2Ray Wizard
Supports both Cloudflare Global API Key (+ Email) and Scoped API Token.
"""

import argparse
import datetime
import json
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

API_BASE = "https://api.cloudflare.com/client/v4"
ROOT_DIR = Path(__file__).resolve().parent
WORKER_FILE = ROOT_DIR / "worker.js"
OUTPUT_DIR = ROOT_DIR / "output"

# Handle macOS Python SSL cert edge cases cleanly
SSL_CTX = ssl.create_default_context()
try:
    import certifi
    SSL_CTX.load_verify_locations(certifi.where())
except Exception:
    pass


def prompt_input(text: str, default: str = "") -> str:
    sys.stdout.write(text)
    sys.stdout.flush()
    try:
        if sys.stdin.isatty():
            val = sys.stdin.readline().strip()
        else:
            with open("/dev/tty", "r") as tty:
                val = tty.readline().strip()
        return val if val else default
    except Exception:
        return default


class CloudflareClient:
    def __init__(self, api_key: str, email: str = ""):
        self.api_key = api_key.strip()
        self.email = email.strip()

    def _auth_headers_list(self):
        modes = []
        if self.email:
            modes.append({"X-Auth-Key": self.api_key, "X-Auth-Email": self.email})
        modes.append({"Authorization": f"Bearer {self.api_key}"})
        return modes

    def request(self, endpoint: str, method: str = "GET", data=None, content_type: str = "application/json"):
        url = f"{API_BASE}{endpoint}"
        last_err = None

        for auth_headers in self._auth_headers_list():
            headers = dict(auth_headers)
            if content_type:
                headers["Content-Type"] = content_type

            body = None
            if data is not None:
                if content_type == "application/json":
                    body = json.dumps(data).encode("utf-8")
                elif isinstance(data, str):
                    body = data.encode("utf-8")
                else:
                    body = data
                headers["Content-Length"] = str(len(body))

            req = urllib.request.Request(url, data=body, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req, context=SSL_CTX, timeout=30) as resp:
                    raw = resp.read().decode("utf-8")
                    if "json" in resp.headers.get("Content-Type", ""):
                        return json.loads(raw)
                    return {"success": True, "result": raw}
            except urllib.error.HTTPError as e:
                err_raw = e.read().decode("utf-8", errors="replace")
                try:
                    last_err = json.loads(err_raw)
                except Exception:
                    last_err = {"success": False, "errors": [{"message": f"HTTP {e.code}: {err_raw}"}]}
                if e.code in (401, 403):
                    continue
                return last_err
            except Exception as e:
                last_err = {"success": False, "errors": [{"message": str(e)}]}
                return last_err

        return last_err or {"success": False, "errors": [{"message": "Authentication failed"}]}

    def upload_worker(self, account_id: str, worker_name: str, script_source: str, worker_uuid: str, proxy_ip: str):
        boundary = f"----RickRelyBoundary{uuid.uuid4().hex}"
        bindings = [
            {"name": "UUID", "type": "plain_text", "text": worker_uuid},
        ]
        if proxy_ip:
            bindings.append({"name": "PROXY_IP", "type": "plain_text", "text": proxy_ip})

        metadata = {
            "main_module": "worker.js",
            "compatibility_date": "2024-09-23",
            "bindings": bindings,
        }

        parts = [
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="metadata"\r\n'
            f"Content-Type: application/json\r\n\r\n"
            f"{json.dumps(metadata)}\r\n",
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="worker.js"; filename="worker.js"\r\n'
            f"Content-Type: application/javascript+module\r\n\r\n"
            f"{script_source}\r\n",
            f"--{boundary}--\r\n",
        ]
        body = "".join(parts).encode("utf-8")
        return self.request(
            f"/accounts/{account_id}/workers/scripts/{worker_name}",
            method="PUT",
            data=body,
            content_type=f"multipart/form-data; boundary={boundary}",
        )


def build_vless_uri(worker_uuid: str, connect_host: str, sni_host: str, label: str = "Rick-Rely") -> str:
    params = urllib.parse.urlencode(
        {
            "encryption": "none",
            "security": "tls",
            "sni": sni_host,
            "type": "ws",
            "host": sni_host,
            "path": "/",
        }
    )
    return f"vless://{worker_uuid}@{connect_host}:443?{params}#{urllib.parse.quote(label)}"


HISTORY_FILE = OUTPUT_DIR / "history.json"


def load_history() -> list:
    """Load saved deployment history from output/history.json, seeding from info.json if present."""
    if HISTORY_FILE.exists():
        try:
            data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except Exception:
            pass

    info_file = OUTPUT_DIR / "info.json"
    uri_file = OUTPUT_DIR / "vless-uri.txt"
    if info_file.exists() and uri_file.exists():
        try:
            info = json.loads(info_file.read_text(encoding="utf-8"))
            uri = uri_file.read_text(encoding="utf-8").strip()
            record = {
                "worker_name": info.get("worker_name", "rr-bridge"),
                "sni_host": info.get("sni_host", ""),
                "connect_host": info.get("connect_host", ""),
                "uuid": info.get("uuid", ""),
                "vless_uri": uri,
                "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }
            OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            HISTORY_FILE.write_text(json.dumps([record], indent=2) + "\n", encoding="utf-8")
            return [record]
        except Exception:
            pass
    return []


def save_deployment_record(
    worker_name: str,
    sni_host: str,
    connect_host: str,
    worker_uuid: str,
    vless_uri: str,
    pool_hosts: list | None = None,
    vless_pool: list | None = None,
) -> list:
    """Persist a deployment record to output/history.json (newest first)."""
    history = load_history()
    record = {
        "worker_name": worker_name,
        "sni_host": sni_host,
        "connect_host": connect_host,
        "uuid": worker_uuid,
        "vless_uri": vless_uri,
        "pool_hosts": pool_hosts or [connect_host],
        "vless_pool": vless_pool or [vless_uri],
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    history = [r for r in history if r.get("uuid") != worker_uuid]
    history.insert(0, record)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text(json.dumps(history, indent=2) + "\n", encoding="utf-8")
    return history


def build_vless_pool(worker_uuid: str, sni_host: str, hosts: list) -> list:
    """Build a list of VLESS URIs across multiple Clean IPs + worker domain."""
    seen = []
    for h in hosts:
        if h and h not in seen:
            seen.append(h)
    if sni_host not in seen:
        seen.append(sni_host)
    uris = []
    for idx, h in enumerate(seen, 1):
        label = f"Rick-Rely-{idx} ({h})"
        uris.append(build_vless_uri(worker_uuid, h, sni_host, label=label))
    return uris


def build_mihomo_yaml(
    worker_uuid: str,
    connect_host: str,
    sni_host: str,
    enable_tun: bool,
    pool_hosts: list | None = None,
) -> str:
    if enable_tun:
        dns_and_tun = """dns:
  enable: true
  listen: 127.0.0.1:10533
  enhanced-mode: fake-ip
  fake-ip-range: 198.18.0.1/16
  nameserver:
    - https://1.1.1.1/dns-query
    - https://8.8.8.8/dns-query

tun:
  enable: true
  stack: system
  auto-route: true
  auto-detect-interface: true
  dns-hijack:
    - any:53"""
    else:
        dns_and_tun = """tun:
  enable: false"""

    hosts = []
    for h in (pool_hosts or [connect_host]):
        if h and h not in hosts:
            hosts.append(h)
    if sni_host not in hosts:
        hosts.append(sni_host)

    proxy_blocks = []
    proxy_names = []
    for idx, h in enumerate(hosts, 1):
        name = f"Rick-Rely-{idx}"
        proxy_names.append(name)
        proxy_blocks.append(
            f"""  - name: "{name}"
    type: vless
    server: {h}
    port: 443
    uuid: {worker_uuid}
    tls: true
    servername: {sni_host}
    network: ws
    ws-opts:
      path: /
      headers:
        Host: {sni_host}"""
        )

    proxies_yaml = "\n".join(proxy_blocks)
    names_yaml = "\n".join(f'      - "{n}"' for n in proxy_names)

    return f"""# Rick Rely — Mihomo (Clash Meta) Auto-Pool Configuration
mixed-port: 7890
allow-lan: false
mode: rule
log-level: info
ipv6: false

{dns_and_tun}

proxies:
{proxies_yaml}

proxy-groups:
  - name: "AUTO-POOL"
    type: url-test
    url: https://www.gstatic.com/generate_204
    interval: 120
    tolerance: 80
    proxies:
{names_yaml}

  - name: "PROXY"
    type: select
    proxies:
      - "AUTO-POOL"
{names_yaml}
      - DIRECT

rules:
  - IP-CIDR,127.0.0.0/8,DIRECT,no-resolve
  - IP-CIDR,10.0.0.0/8,DIRECT,no-resolve
  - IP-CIDR,172.16.0.0/12,DIRECT,no-resolve
  - IP-CIDR,192.168.0.0/16,DIRECT,no-resolve
  - MATCH,PROXY
"""


def main():
    parser = argparse.ArgumentParser(description="Rick Rely — Cloudflare VLESS-WS Deployer")
    parser.add_argument("--api-key", help="Cloudflare Global API Key or API Token")
    parser.add_argument("--email", help="Cloudflare Email (required if using Global API Key)")
    parser.add_argument("--worker-name", default="rick-rely", help="Worker script name (default: rick-rely)")
    parser.add_argument("--domain", help="Optional custom domain on your Cloudflare zone (e.g. vpn.example.com)")
    parser.add_argument("--uuid", dest="worker_uuid", help="Custom UUID (auto-generated if omitted)")
    parser.add_argument("--proxy-ip", default="", help="Optional ProxyIP for Cloudflare-behind-Cloudflare sites")
    parser.add_argument("--clean-ip", default="", help="Optional Cloudflare Clean IP for client connection")
    parser.add_argument("--auto-clean-ip", action="store_true", help="Auto-scan and select the fastest Clean Cloudflare IP")
    parser.add_argument("--gui", action="store_true", help="Launch graphical local web wizard")
    parser.add_argument("--yes", action="store_true", help="Non-interactive mode using provided/default values")
    args = parser.parse_args()

    if args.gui:
        from gui import run_gui
        run_gui()
        return

    print("\n=== Rick Rely — Cloudflare VLESS-WS Setup Wizard ===\n")

    api_key = args.api_key or os.environ.get("CF_API_KEY") or os.environ.get("CF_API_TOKEN") or ""
    email = args.email or os.environ.get("CF_EMAIL") or ""

    if not api_key:
        print("Enter your Cloudflare credentials (Global API Key + Email OR API Token).")
        api_key = prompt_input("Cloudflare API Key / Token: ")
        if not api_key:
            print("Error: API Key / Token is required.")
            sys.exit(1)

    if not email and not args.yes and len(api_key) <= 40:
        # Global API Keys are typically 37 hex chars; scoped tokens are 40+ chars
        email = prompt_input("Cloudflare Email (leave blank if using an API Token): ")

    cf = CloudflareClient(api_key, email)

    print("\n[1/5] Discovering Cloudflare account...")
    acc_resp = cf.request("/accounts")
    if not acc_resp.get("success") or not acc_resp.get("result"):
        print(f"Error fetching accounts: {acc_resp.get('errors')}")
        sys.exit(1)

    accounts = acc_resp["result"]
    if len(accounts) == 1 or args.yes:
        account = accounts[0]
    else:
        for idx, acc in enumerate(accounts, 1):
            print(f"  {idx}. {acc['name']} ({acc['id']})")
        choice = int(prompt_input("Select account number [1]: ", "1")) - 1
        account = accounts[choice]

    account_id = account["id"]
    print(f"  -> Account: {account['name']} ({account_id})")

    worker_name = args.worker_name
    if not args.yes and not args.domain:
        worker_name = prompt_input(f"Worker name [{worker_name}]: ", worker_name)

    worker_uuid = args.worker_uuid or str(uuid.uuid4())
    proxy_ip = args.proxy_ip
    if not args.yes and not proxy_ip:
        proxy_ip = prompt_input("Optional ProxyIP (press Enter to skip): ", "")

    print("\n[2/5] Preparing worker.js...")
    if not WORKER_FILE.exists():
        print(f"Error: {WORKER_FILE} not found.")
        sys.exit(1)
    source = WORKER_FILE.read_text(encoding="utf-8")
    source = source.replace("__UUID_PLACEHOLDER__", worker_uuid)
    source = source.replace("__PROXY_IP_PLACEHOLDER__", proxy_ip)

    print(f"[3/5] Deploying Worker '{worker_name}' to Cloudflare...")
    dep = cf.upload_worker(account_id, worker_name, source, worker_uuid, proxy_ip)
    if not dep.get("success"):
        print(f"Error deploying worker: {dep.get('errors')}")
        sys.exit(1)
    print("  -> Worker deployed successfully.")

    # Enable workers.dev subdomain
    cf.request(
        f"/accounts/{account_id}/workers/scripts/{worker_name}/subdomain",
        method="POST",
        data={"enabled": True},
    )
    sub_resp = cf.request(f"/accounts/{account_id}/workers/subdomain")
    subdomain = sub_resp.get("result", {}).get("subdomain", "")
    workers_dev_host = f"{worker_name}.{subdomain}.workers.dev" if subdomain else ""

    # Check zones for optional custom domain
    print("\n[4/5] Checking Cloudflare domains (zones)...")
    custom_domain = args.domain or ""
    zones_resp = cf.request("/zones?status=active")
    zones = zones_resp.get("result", []) if zones_resp.get("success") else []

    if not custom_domain and not args.yes and zones:
        print("Available domains on your Cloudflare account:")
        print("  0. Use default workers.dev (" + (workers_dev_host or "auto") + ")")
        for idx, z in enumerate(zones, 1):
            print(f"  {idx}. {z['name']}")
        z_choice = prompt_input("Select domain number to attach a custom subdomain [0]: ", "0")
        if z_choice.isdigit() and 1 <= int(z_choice) <= len(zones):
            selected_zone = zones[int(z_choice) - 1]
            sub = prompt_input(f"Subdomain prefix for {selected_zone['name']} [rick]: ", "rick")
            custom_domain = f"{sub}.{selected_zone['name']}"

    active_host = workers_dev_host
    if custom_domain:
        matched_zone = next((z for z in zones if custom_domain == z["name"] or custom_domain.endswith("." + z["name"])), None)
        if not matched_zone:
            print(f"Warning: Zone for '{custom_domain}' not found in your account. Falling back to {workers_dev_host}.")
        else:
            dom_resp = cf.request(
                f"/accounts/{account_id}/workers/domains",
                method="PUT",
                data={
                    "environment": "production",
                    "hostname": custom_domain,
                    "service": worker_name,
                    "zone_id": matched_zone["id"],
                },
            )
            if dom_resp.get("success"):
                print(f"  -> Attached custom domain: https://{custom_domain}")
                active_host = custom_domain
            else:
                print(f"Warning: Could not attach custom domain ({dom_resp.get('errors')}). Using {workers_dev_host}.")

    if not active_host:
        print("Error: Could not determine worker hostname.")
        sys.exit(1)

    clean_ip = args.clean_ip
    pool_hosts = []
    if clean_ip:
        pool_hosts = [clean_ip]
    else:
        from scanner import find_clean_ips
        print("Auto-scanning for fastest Clean Cloudflare IPs...")
        hits = find_clean_ips(active_host, max_results=3)
        pool_hosts = [h["ip"] for h in hits]
        if pool_hosts:
            clean_ip = pool_hosts[0]
            print("  -> Found Clean IPs: " + ", ".join(f"{h['ip']} ({h['latency_ms']}ms)" for h in hits))

    connect_host = clean_ip or active_host
    if active_host not in pool_hosts:
        pool_hosts.append(active_host)

    print("\n[5/5] Generating multi-IP pool & client configurations...")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    from qr import to_svg, to_terminal

    vless_pool = build_vless_pool(worker_uuid, active_host, pool_hosts)
    vless_uri = vless_pool[0]
    mihomo_tun = build_mihomo_yaml(worker_uuid, connect_host, active_host, enable_tun=True, pool_hosts=pool_hosts)
    mihomo_proxy = build_mihomo_yaml(worker_uuid, connect_host, active_host, enable_tun=False, pool_hosts=pool_hosts)
    qr_svg = to_svg(vless_uri)

    (OUTPUT_DIR / "vless-uri.txt").write_text(vless_uri + "\n", encoding="utf-8")
    (OUTPUT_DIR / "vless-pool.txt").write_text("\n".join(vless_pool) + "\n", encoding="utf-8")
    (OUTPUT_DIR / "vless-qr.svg").write_text(qr_svg, encoding="utf-8")
    (OUTPUT_DIR / "mihomo-config.yaml").write_text(mihomo_tun, encoding="utf-8")
    (OUTPUT_DIR / "mihomo-proxy-only.yaml").write_text(mihomo_proxy, encoding="utf-8")
    (OUTPUT_DIR / "info.json").write_text(
        json.dumps(
            {
                "worker_name": worker_name,
                "sni_host": active_host,
                "connect_host": connect_host,
                "pool_hosts": pool_hosts,
                "workers_dev_host": workers_dev_host,
                "uuid": worker_uuid,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    save_deployment_record(
        worker_name, active_host, connect_host, worker_uuid, vless_uri,
        pool_hosts=pool_hosts, vless_pool=vless_pool,
    )

    print("\n" + "=" * 60)
    print("Rick Rely is ready!")
    print("=" * 60)
    print(f"Worker URL : https://{active_host}")
    print(f"UUID       : {worker_uuid}")
    print(f"\nVLESS URI (for Streisand / Hiddify / V2Box / V2Ray):")
    print(f"  {vless_uri}\n")
    print(to_terminal(vless_uri))
    print(f"\nSaved files:")
    print(f"  - {OUTPUT_DIR / 'vless-uri.txt'}")
    print(f"  - {OUTPUT_DIR / 'vless-qr.svg'}")
    print(f"  - {OUTPUT_DIR / 'mihomo-config.yaml'} (macOS TUN VPN)")
    print(f"  - {OUTPUT_DIR / 'mihomo-proxy-only.yaml'} (macOS port 7890)")
    print("\nNext on macOS:")
    print("  ./vpn.sh start          # Start system-wide TUN VPN (requires sudo)")
    print("  ./vpn.sh start --proxy  # Start local HTTP/SOCKS5 proxy on 127.0.0.1:7890 (no sudo)")
    print("  ./vpn.sh test           # Verify tunnel IP & connectivity")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    main()

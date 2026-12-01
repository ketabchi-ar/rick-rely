"""
Zero-dependency Clean Cloudflare IP Scanner.
Measures real TCP + TLS handshake latency on port 443 to find the fastest working Cloudflare edge IP.
"""

import concurrent.futures
import socket
import ssl
import time

# Curated Cloudflare Anycast edge IPs across major ranges
DEFAULT_CF_IPS = [
    "104.16.132.229",
    "104.16.133.229",
    "104.17.147.22",
    "104.17.148.22",
    "104.18.2.161",
    "104.18.3.161",
    "104.21.48.1",
    "104.21.64.1",
    "104.24.0.1",
    "104.26.10.233",
    "172.64.146.18",
    "172.64.147.18",
    "172.67.165.43",
    "172.67.188.10",
    "162.159.135.42",
    "162.159.136.42",
    "188.114.96.3",
    "188.114.97.3",
]


def probe_ip(ip: str, sni_host: str = "cloudflare.com", timeout: float = 2.5) -> dict | None:
    """Measure TCP + TLS handshake + HTTP HEAD latency for a single Cloudflare IP."""
    ctx = ssl.create_default_context()
    start = time.perf_counter()
    try:
        with socket.create_connection((ip, 443), timeout=timeout) as raw_sock:
            with ctx.wrap_socket(raw_sock, server_hostname=sni_host) as tls_sock:
                tls_sock.settimeout(timeout)
                req = f"HEAD / HTTP/1.1\r\nHost: {sni_host}\r\nConnection: close\r\n\r\n".encode("ascii")
                tls_sock.sendall(req)
                resp = tls_sock.recv(64)
                if not resp.startswith(b"HTTP/"):
                    return None
        ms = round((time.perf_counter() - start) * 1000, 1)
        return {"ip": ip, "latency_ms": ms}
    except Exception:
        return None


def find_clean_ips(sni_host: str = "cloudflare.com", max_results: int = 5, timeout: float = 2.5) -> list:
    """Scan candidate Cloudflare IPs concurrently and return the fastest ones sorted by latency."""
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        futures = [pool.submit(probe_ip, ip, sni_host, timeout) for ip in DEFAULT_CF_IPS]
        for fut in concurrent.futures.as_completed(futures):
            res = fut.result()
            if res is not None:
                results.append(res)
    results.sort(key=lambda x: x["latency_ms"])
    return results[:max_results]

# Rick Rely

One-click **VLESS over WebSocket + TLS** deployer for **Cloudflare Workers**, with a graphical Web Wizard, QR code generator, and ready-to-use configs for **macOS (`mihomo` TUN VPN / System Proxy)** and **Streisand / Hiddify / V2Box / V2Ray** clients.

---

## Screenshots / تصاویر محیط برنامه

### Setup Wizard (ویزارد گرافیکی)
![Rick Rely GUI Wizard](docs/gui-wizard.png)

### Demo Output with QR Code & VLESS URI (دموی خروجی و QR Code)
![Rick Rely Demo Output](docs/gui-demo-result.png)

---

## Features (English)

- **Zero-dependency Python 3 Wizard**: Includes both a local **Graphical Web UI** (`python3 setup.py --gui`) and a **CLI Wizard** (`python3 setup.py`) using only the Python standard library.
- **Dual Cloudflare Auth**: Supports both **Global API Key + Email** and **Scoped API Token**.
- **Automatic Setup**: Generates a random UUID, discovers your Cloudflare Account ID & Domains, deploys `worker.js`, and optionally binds a Custom Domain.
- **Scannable QR Code + VLESS URI**: Generates a crisp SVG & terminal QR code (`output/vless-qr.svg`) and `vless://` link (`output/vless-uri.txt`) for **Streisand**, **Hiddify**, **V2Box**, **V2RayN**, and **V2RayU**.
- **macOS `mihomo` (Clash Meta) Support**: Generates system-wide **TUN VPN** (`output/mihomo-config.yaml`) and local **HTTP/SOCKS5 proxy** (`output/mihomo-proxy-only.yaml`) configs managed via `./vpn.sh`.
- **DNS over HTTPS**: Handles VLESS UDP port 53 DNS queries via `1.1.1.1/dns-query`.
- **Optional `ProxyIP` fallback**: Supports routing around Cloudflare-to-Cloudflare socket restrictions.

## Quick Start (macOS / Linux)

1. Install `mihomo` (optional, for system-wide TUN VPN or local proxy on macOS):
   ```bash
   brew install mihomo
   ```

2. Run the Graphical Web Wizard (or CLI):
   ```bash
   # Graphical Web Wizard (opens in browser)
   python3 setup.py --gui

   # Or Terminal CLI Wizard
   python3 setup.py
   ```
   Enter your Cloudflare **Global API Key + Email** (or **API Token**), choose a worker name and optional custom domain, and click **Deploy**.

3. Start the VPN on macOS:
   ```bash
   # System-wide TUN VPN (requires sudo)
   ./vpn.sh start

   # Or local HTTP/SOCKS5 proxy on 127.0.0.1:7890 (no sudo)
   ./vpn.sh start --proxy

   # Test tunnel exit IP
   ./vpn.sh test

   # Stop
   ./vpn.sh stop
   ```

4. Or scan the generated QR code / import `output/vless-uri.txt` directly into **Streisand**, **Hiddify**, **V2Box**, or **V2Ray**.

## Non-Interactive CLI Usage

```bash
python3 setup.py \
  --api-key "YOUR_CF_API_KEY_OR_TOKEN" \
  --email "you@example.com" \
  --worker-name "rr-bridge" \
  --domain "rick.yourdomain.com" \
  --yes
```

---

<div dir="rtl">

## راهنمای فارسی (Rick Rely)

**Rick Rely** یک ابزار متن‌باز و بدون وابستگی (فقط با Python 3 استاندارد) است که یک **تانل VLESS روی WebSocket + TLS** را به صورت خودکار روی **Cloudflare Workers** دیپلوی می‌کند و خروجی آماده برای **مک (`mihomo` در حالت TUN / VPN)** و **اپلیکیشن‌های V2Ray (مثل Streisand، Hiddify، V2Box)** می‌سازد.

### امکانات اصلی
- **ویزارد گرافیکی تحت وب (`python3 setup.py --gui`):** بدون نیاز به نصب هیچ پکیجی در مرورگر باز می‌شود.
- **پشتیبانی از هر دو روش احراز هویت کلودفلر:** هم **Global API Key + Email** و هم **API Token**.
- **تولید خودکار QR Code و لینک `vless://`:** قابل اسکن مستقیم با گوشی یا ایمپورت در کلاینت‌های مک، آیفون، اندروید و ویندوز.
- **اجرای سریع روی مک با `mihomo`:** با `./vpn.sh start` کل ترافیک مک به صورت VPN (حالت `TUN`) عبور می‌کند و با `./vpn.sh start --proxy` پروکسی محلی روی `127.0.0.1:7890` بالا می‌آید.

### محدودیت‌های کلودفلر (پلن رایگان)
- **پهنای باند:** محدودیت حجم ماهانه ثابت ندارد، اما سقف **۱۰۰,۰۰۰ درخواست در روز** دارد (هر کانکشن WebSocket باز، ۱ درخواست محسوب می‌شود).
- **سایت‌های پشت کلودفلر:** برای باز کردن سایت‌هایی که خودشان پشت CDN کلودفلر هستند، در ویزارد یک `ProxyIP` تمیز وارد کنید.
- **ترافیک UDP:** کلودفلر ورکر فقط TCP و DNS (پورت 53) را عبور می‌دهد (تماس/بازی UDP مستقیم پشتیبانی نمی‌شود).

</div>

## Security Notice

All generated UUIDs, QR codes, and client configs are stored in `output/`, which is excluded by `.gitignore`. Never commit `output/` or your Cloudflare API keys to a public repository.

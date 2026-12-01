# Rick Rely

One-click **VLESS over WebSocket + TLS** deployer for **Cloudflare Workers**, with a web wizard and ready-to-use profiles for **Mihomo** and **Happ**. The wizard also exports VLESS links and a QR code for compatible clients.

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
- **Mihomo on macOS**: Install with Homebrew from the wizard, then start a system-wide TUN VPN or a local HTTP/SOCKS5 proxy on port 7890. The CLI controls the same modes with `./vpn.sh`.
- **Happ**: Choose and copy a server profile from the wizard, import it from the clipboard, or scan the primary profile's QR code.
- **DNS over HTTPS**: Handles VLESS UDP port 53 DNS queries via `1.1.1.1/dns-query`.
- **Optional `ProxyIP` fallback**: Supports routing around Cloudflare-to-Cloudflare socket restrictions.

## Quick Start (macOS / Linux)

1. Run the Web Wizard or CLI.
   ```bash
   # Graphical Web Wizard (opens in browser)
   python3 setup.py --gui

   # Or Terminal CLI Wizard
   python3 setup.py
   ```
   Enter your Cloudflare **Global API Key + Email** (or **API Token**), choose a worker name and optional custom domain, and click **Deploy**.

2. Select a saved configuration and choose one connection method.

   - **Mihomo**. Install it from the panel if needed. Start full TUN for Antigravity and approve the macOS administrator prompt. Use the local proxy for applications explicitly configured for `127.0.0.1:7890`.
   - **Happ**. [Download Happ](https://happ.info/), choose a server in the wizard, and copy it. In Happ, choose **+**, import from the clipboard, then use the main VPN button. Xray TUN can stay off. With custom routing rules, send Google traffic through the proxy.

3. Connect before opening Antigravity. If it was open when you changed networks and a request fails, quit and reopen it to establish fresh connections. The wizard's Google connectivity check probes public endpoints. A message in Antigravity checks actual account and model access.

On macOS, the CLI equivalents are `./vpn.sh start` for full TUN, `./vpn.sh start --proxy` for the local proxy, and `./vpn.sh stop` to disconnect.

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

**Rick Rely** یک ابزار پایتون است که تونل **VLESS روی WebSocket و TLS** را روی **Cloudflare Workers** راه‌اندازی می‌کند. ویزارد، پروفایل اتصال برای **Mihomo** و **Happ** می‌سازد.

### امکانات اصلی
- **ویزارد گرافیکی تحت وب (`python3 setup.py --gui`):** بدون نیاز به نصب هیچ پکیجی در مرورگر باز می‌شود.
- **پشتیبانی از هر دو روش احراز هویت کلودفلر:** هم **Global API Key + Email** و هم **API Token**.
- **تولید خودکار QR Code و لینک `vless://`:** قابل اسکن مستقیم با گوشی یا ایمپورت در کلاینت‌های مک، آیفون، اندروید و ویندوز.
- **اتصال با Mihomo روی مک.** از همان ویزارد می‌توانید با Homebrew نصبش کنید و برای آنتی‌گراویتی تونل کل سیستم را روشن کنید. در صورت نیاز، پروکسی محلی روی پورت ۷۸۹۰ هم در دسترس است.
- **اتصال با Happ.** پروفایل را از ویزارد کپی کنید، در Happ از منوی **+** آن را از کلیپ‌بورد وارد کنید و با دکمهٔ اصلی وصل شوید. گزینهٔ **Xray TUN** می‌تواند خاموش بماند.
- **آنتی‌گراویتی.** اول وی‌پی‌ان را وصل کنید و بعد برنامه را باز کنید. اگر موقع تغییر شبکه باز بوده و خطا می‌گیرید، آن را کامل ببندید و دوباره باز کنید.

### محدودیت‌های کلودفلر (پلن رایگان)
- **پهنای باند:** محدودیت حجم ماهانه ثابت ندارد، اما سقف **۱۰۰,۰۰۰ درخواست در روز** دارد (هر کانکشن WebSocket باز، ۱ درخواست محسوب می‌شود).
- **سایت‌های پشت کلودفلر:** برای باز کردن سایت‌هایی که خودشان پشت CDN کلودفلر هستند، در ویزارد یک `ProxyIP` تمیز وارد کنید.
- **ترافیک UDP:** کلودفلر ورکر فقط TCP و DNS (پورت 53) را عبور می‌دهد (تماس/بازی UDP مستقیم پشتیبانی نمی‌شود).

</div>

## Security Notice

All generated UUIDs, QR codes, and client configs are stored in `output/`, which is excluded by `.gitignore`. Never commit `output/` or your Cloudflare API keys to a public repository.

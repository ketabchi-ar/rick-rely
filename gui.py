#!/usr/bin/env python3
"""
Rick Rely — Bilingual (EN/FA) Graphical Local Web Wizard (Zero Dependencies)
Runs a local web UI to deploy to Cloudflare, manage config history, and generate VLESS + QR + Mihomo configs.
"""

import json
import os
import platform
import shlex
import shutil
import subprocess
import threading
import urllib.parse
import urllib.request
import uuid
import webbrowser
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from qr import to_svg
from scanner import find_clean_ips
from setup import (
    HISTORY_FILE,
    OUTPUT_DIR,
    WORKER_FILE,
    CloudflareClient,
    build_mihomo_yaml,
    build_vless_pool,
    build_vless_uri,
    load_history,
    save_deployment_record,
)

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en" dir="ltr">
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
    font-family: -apple-system, BlinkMacSystemFont, "Vazirmatn", "Segoe UI", Roboto, sans-serif;
    background: radial-gradient(circle at top, #162033 0%, var(--bg) 60%);
    color: var(--text);
    min-height: 100vh;
    padding: 28px 16px;
  }
  .wrap { max-width: 780px; margin: 0 auto; }
  .header { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 22px; flex-wrap: wrap; }
  .header-right { display: flex; align-items: center; gap: 10px; }
  .title { font-size: 25px; font-weight: 700; margin: 0; }
  .badge {
    font-size: 12px; padding: 4px 10px; border-radius: 999px;
    background: rgba(249,115,22,0.15); color: var(--accent); border: 1px solid rgba(249,115,22,0.35);
  }
  .lang-btn {
    padding: 6px 12px; border-radius: 8px; border: 1px solid var(--border);
    background: #1e293b; color: var(--text); cursor: pointer; font-size: 13px; font-weight: 600;
  }
  .lang-btn:hover { background: #283548; }
  .card {
    background: var(--card); border: 1px solid var(--border); border-radius: 14px;
    padding: 22px; margin-bottom: 18px; box-shadow: 0 12px 32px rgba(0,0,0,0.35);
  }
  .card h3 { margin-top: 0; margin-bottom: 14px; font-size: 17px; }
  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
  @media (max-width: 640px) { .grid { grid-template-columns: 1fr; } }
  label { display: block; font-size: 13px; color: var(--muted); margin-bottom: 6px; }
  input {
    width: 100%; padding: 10px 12px; border-radius: 8px;
    border: 1px solid var(--border); background: #0d131d; color: var(--text);
    font-size: 14px; outline: none;
  }
  input:focus { border-color: var(--accent); }
  .row { margin-bottom: 14px; }
  .btn {
    display: inline-flex; align-items: center; justify-content: center; gap: 8px;
    padding: 10px 16px; border-radius: 9px; border: none; cursor: pointer;
    font-size: 14px; font-weight: 600; transition: 0.15s; text-decoration: none;
  }
  .btn-primary { background: var(--accent); color: #fff; width: 100%; }
  .btn-primary:hover { background: var(--accent-hover); }
  .btn-secondary { background: #1e293b; color: var(--text); border: 1px solid var(--border); }
  .btn-secondary:hover { background: #283548; }
  .btn-danger { background: rgba(239,68,68,0.12); color: #fca5a5; border: 1px solid rgba(239,68,68,0.3); padding: 6px 10px; font-size: 12px; }
  .btn:disabled { opacity: 0.6; cursor: not-allowed; }
  .actions { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 12px; }
  .step-title { font-size: 19px; margin-block: 0 8px; }
  #connection-step, #cloudflare-step, #antigravity-step { scroll-margin-block-start: 16px; }
  .step-links { margin-block: 0 18px; }
  .antigravity-reminder { border-inline-start: 3px solid var(--accent); }
  .connection-grid > .card { min-width: 0; }
  .connection-grid .btn { min-height: 44px; }
  .connection-grid .hint { font-size: 13px; line-height: 1.65; }
  .connection-grid select {
    width: 100%; min-height: 44px; padding: 8px; border-radius: 8px;
    background: #0d131d; color: var(--text); border: 1px solid var(--border);
  }
  .btn:focus-visible, select:focus-visible, summary:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
  summary { cursor: pointer; margin-block: 10px; }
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
    font-size: 12px; word-break: break-all; color: #cbd5e1; direction: ltr; text-align: left;
  }
  .hint { font-size: 12px; color: var(--muted); }
  .history-list { display: flex; flex-direction: column; gap: 8px; }
  .history-item {
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    padding: 10px 12px; border-radius: 10px; background: #0d131d; border: 1px solid var(--border);
    cursor: pointer; transition: 0.15s;
  }
  .history-item:hover, .history-item.active { border-color: var(--accent); background: #161f2e; }
  .history-meta {
    display: flex; flex: 1; flex-direction: column; gap: 2px; min-width: 0; padding: 0;
    background: none; border: 0; font: inherit; cursor: pointer; overflow-wrap: anywhere;
  }
  .history-host { font-weight: 600; font-size: 14px; color: var(--text); direction: ltr; text-align: left; }
  .history-sub { font-size: 12px; color: var(--muted); direction: ltr; text-align: left; }
</style>
</head>
<body>
<div class="wrap">
  <div class="header">
    <h1 class="title" data-i18n="title">Rick Rely Wizard</h1>
    <div class="header-right">
      <span class="badge">Cloudflare VLESS-WS</span>
      <button id="langBtn" class="lang-btn" type="button" onclick="toggleLang()">فارسی</button>
    </div>
  </div>

  <div id="historyCard" class="card" style="display:none;">
    <h3 data-i18n="historyTitle">Saved Configs</h3>
    <div id="historyList" class="history-list"></div>
  </div>

  <div id="resultCard" class="card result">
    <h3 data-i18n="resultTitle">Ready to Connect</h3>
    <div id="activeMeta" class="hint" dir="ltr"></div>
    <details>
      <summary data-i18n="exportsTitle">QR code and config downloads</summary>
      <div id="qrBox" class="qr-box"></div>
      <label data-i18n="uriLabel">VLESS links</label>
      <div id="vlessUri" class="uri-box"></div>
      <div class="actions">
        <button class="btn btn-secondary" type="button" onclick="copyConfig(lastUri, 'copyStatus', 'copied')" data-i18n="copyBtn">Copy Primary VLESS</button>
        <button class="btn btn-secondary" type="button" onclick="copyConfig(lastPool.join('\n'), 'copyStatus', 'copiedPool')" data-i18n="copyPoolBtn">Copy All Pool Configs</button>
        <a id="dlTun" class="btn btn-secondary" href="/download/mihomo-config.yaml" download="mihomo-config.yaml" data-i18n="dlTun">Download Mihomo TUN Config</a>
        <a id="dlProxy" class="btn btn-secondary" href="/download/mihomo-proxy-only.yaml" download="mihomo-proxy-only.yaml" data-i18n="dlProxy">Download Mihomo Proxy Config</a>
      </div>
      <div id="copyStatus" class="status" role="status"></div>
    </details>
  </div>

  <section id="connection-step" aria-labelledby="connectionTitle">
    <h2 id="connectionTitle" class="step-title" data-i18n="connectionTitle">1. Prepare your VPN app</h2>
    <p class="hint" data-i18n="connectionGuide">Choose Mihomo or Happ. If you already have a saved profile, you can connect here.</p>
    <div class="grid connection-grid">
    <section class="card" aria-labelledby="mihomoTitle">
      <h3 id="mihomoTitle" data-i18n="vpnTitle">Mihomo on macOS</h3>
      <p class="hint" data-i18n="mihomoGuide">Use full TUN for Antigravity. Use the local proxy for apps configured to connect to port 7890.</p>
      <div id="vpnStatusText" class="hint" role="status">…</div>
      <div id="mihomoInstallWrap" hidden>
        <div class="actions">
          <button id="btnInstallMihomo" class="btn btn-primary" style="width:auto;" type="button" onclick="vpnAction('install-mihomo')" data-i18n="btnInstallMihomo">Install Mihomo with Homebrew</button>
          <a class="btn btn-secondary" href="https://brew.sh/" target="_blank" rel="noopener noreferrer" data-i18n="getHomebrew">Get Homebrew</a>
        </div>
      </div>
      <div class="actions">
        <button id="btnStartTun" class="btn btn-primary" style="width:auto;" type="button" onclick="vpnAction('start-tun')" data-i18n="btnStartTun" disabled>Start Full TUN VPN</button>
        <button id="btnStartProxy" class="btn btn-secondary" type="button" onclick="vpnAction('start-proxy')" data-i18n="btnStartProxy" disabled>Start Local Proxy (7890)</button>
        <button id="btnStopVpn" class="btn btn-danger" type="button" onclick="vpnAction('stop')" data-i18n="btnStopVpn" disabled>Stop</button>
        <button id="btnTestVpn" class="btn btn-secondary" type="button" onclick="vpnTest()" data-i18n="btnTestVpn" disabled>Test Exit IP</button>
        <button id="btnTestAg" class="btn btn-secondary" type="button" onclick="vpnTestAntigravity()" data-i18n="btnTestAg" disabled>Test Google Connectivity</button>
      </div>
      <div id="vpnActionMsg" class="status" role="status"></div>
    </section>
    <section class="card" aria-labelledby="happTitle">
      <h3 id="happTitle">Happ</h3>
      <a class="btn btn-secondary" href="https://apps.apple.com/us/app/happ-proxy-utility/id6504287215?platform=mac" target="_blank" rel="noopener noreferrer" data-i18n="getHapp">Download Happ for Mac</a>
      <p class="hint" data-i18n="happGuide">Copy a profile. In Happ, open + and import from the clipboard, then connect with the main VPN button.</p>
      <p class="hint" data-i18n="happTun">You can leave Xray TUN off. For Antigravity, route Google through Proxy if you use custom routing rules.</p>
      <label for="happProfile" data-i18n="happProfileLabel">Server profile</label>
      <select id="happProfile" dir="ltr" disabled></select>
      <div class="actions">
        <button id="btnCopyHapp" class="btn btn-primary" style="width:auto;" type="button" onclick="copyConfig(document.getElementById('happProfile').value, 'happCopyStatus', 'happCopied')" data-i18n="copyHapp" disabled>Copy Profile for Happ</button>
        <button id="btnTestHapp" class="btn btn-secondary" type="button" onclick="vpnTestAntigravity(true)" data-i18n="testSystem">Test Current Connection</button>
      </div>
      <div id="happCopyStatus" class="status" role="status"></div>
      <p class="hint" data-i18n="happTestGuide">Connect Happ before running this test of the current system route.</p>
      <div id="happTestStatus" class="status" role="status"></div>
    </section>
    </div>
    <nav class="actions step-links" aria-labelledby="connectionTitle">
      <a class="btn btn-secondary" href="#cloudflare-step" data-i18n="nextCloudflare">Continue to Cloudflare</a>
      <a class="btn btn-secondary" href="#antigravity-step" data-i18n="agReminderLink">Antigravity reminder</a>
    </nav>
  </section>

  <section id="cloudflare-step" class="card" aria-labelledby="deployTitle" tabindex="-1">
    <h2 id="deployTitle" class="step-title" data-i18n="deployTitle">2. Create your Cloudflare Worker</h2>
    <div class="grid">
      <div class="row">
        <label data-i18n="emailLabel">Cloudflare Email (for Global API Key)</label>
        <input id="email" type="email" data-ph="emailPh" placeholder="you@example.com (optional for API Token)" />
      </div>
      <div class="row">
        <label data-i18n="keyLabel">Cloudflare API Key or Token</label>
        <input id="apiKey" type="password" data-ph="keyPh" placeholder="Global API Key or Scoped Token" />
      </div>
    </div>

    <div class="actions" style="margin-bottom: 16px;">
      <button class="btn btn-secondary" type="button" onclick="discoverAccount()" data-i18n="discoverBtn">Discover Domains</button>
      <span id="discoverMsg" class="hint" style="align-self:center;"></span>
    </div>

    <div class="grid">
      <div class="row">
        <label data-i18n="workerLabel">Worker Name</label>
        <input id="workerName" value="rr-bridge" placeholder="rr-bridge" />
      </div>
      <div class="row">
        <label data-i18n="domainLabel">Custom Domain (optional, recommended for Iran)</label>
        <input id="customDomain" data-ph="domainPh" placeholder="e.g. rick.yourdomain.com (blank = workers.dev)" list="zoneSuggestions" />
        <datalist id="zoneSuggestions"></datalist>
      </div>
      <div class="row">
        <label data-i18n="proxyIpLabel">ProxyIP (optional, for Cloudflare-hosted sites)</label>
        <input id="proxyIp" data-ph="proxyIpPh" placeholder="Leave blank if not needed" />
      </div>
    </div>
    <div class="hint" style="margin-bottom:14px;" data-i18n="autoPoolHint">
      Clean Cloudflare IPs are scanned automatically on deploy to build a multi-IP auto-fallback pool.
    </div>

    <button id="deployBtn" class="btn btn-primary" type="button" onclick="deployWorker()" data-i18n="deployBtn">
      Deploy Worker &amp; Generate Config
    </button>
    <div id="status" class="status"></div>
    <div id="deployNext" hidden>
      <a class="btn btn-secondary" href="#connection-step" data-i18n="backToConnect">Return to the VPN app setup to connect</a>
    </div>
  </section>

  <section id="antigravity-step" class="card antigravity-reminder" aria-labelledby="antigravityTitle">
    <h2 id="antigravityTitle" class="step-title" data-i18n="agTitle">3. Connect before opening Antigravity</h2>
    <p class="hint" data-i18n="oneVpn">Use one VPN at a time.</p>
    <p data-i18n="agGuide">If Antigravity was already open, quit it fully with Command-Q on macOS and reopen it after the VPN is connected.</p>
  </section>
</div>

<script>
const I18N = {
  en: {
    title: "Rick Rely Wizard",
    connectionTitle: "1. Prepare your VPN app",
    connectionGuide: "Choose Mihomo or Happ. If you already have a saved profile, you can connect here.",
    nextCloudflare: "Continue to Cloudflare",
    backToConnect: "Return to the VPN app setup to connect",
    agReminderLink: "Antigravity reminder",
    historyTitle: "Saved Configs",
    resultTitle: "Selected configuration",
    exportsTitle: "QR code and config downloads",
    uriLabel: "VLESS links",
    copyBtn: "Copy Primary VLESS",
    copyPoolBtn: "Copy All Pool Configs",
    copiedPool: "All pool configs copied to clipboard!",
    autoPoolHint: "Clean Cloudflare IPs are scanned automatically on deploy to build a multi-IP auto-fallback pool.",
    dlTun: "Download Mihomo TUN Config",
    dlProxy: "Download Mihomo Proxy Config",
    deployTitle: "2. Create your Cloudflare Worker",
    emailLabel: "Cloudflare Email (for Global API Key)",
    emailPh: "you@example.com (optional for API Token)",
    keyLabel: "Cloudflare API Key or Token",
    keyPh: "Global API Key or Scoped Token",
    discoverBtn: "Discover Domains",
    workerLabel: "Worker Name",
    domainLabel: "Custom Domain (optional, recommended for Iran)",
    domainPh: "e.g. rick.yourdomain.com (blank = workers.dev)",
    proxyIpLabel: "ProxyIP (optional, for Cloudflare-hosted sites)",
    proxyIpPh: "Leave blank if not needed",
    cleanIpLabel: "Clean Cloudflare IP (optional)",
    cleanIpPh: "Leave blank to use worker domain",
    scanBtn: "Scan IP",
    scanning: "Scanning Cloudflare edge IPs...",
    deployBtn: "Deploy Worker & Generate Config",
    deleteBtn: "Delete",
    copied: "VLESS URI copied to clipboard!",
    vpnTitle: "Mihomo on macOS",
    mihomoGuide: "Use full TUN for Antigravity. Use the local proxy for apps configured to connect to port 7890.",
    getHomebrew: "Get Homebrew",
    vpnMissing: "If you chose Mihomo, install it with Homebrew to get started.",
    installingMihomo: "Installing Mihomo with Homebrew…",
    vpnReady: "Mihomo is installed.",
    vpnRunning: "Mihomo is running. Stop it before changing profiles or modes.",
    vpnNeedsConfig: "Deploy a Worker or select a saved configuration to connect.",
    vpnStatusError: "Could not read Mihomo status.",
    happGuide: "Copy a profile. In Happ, open + and import from the clipboard, then connect with the main VPN button.",
    happTun: "You can leave Xray TUN off. For Antigravity, route Google through Proxy if you use custom routing rules.",
    happProfileLabel: "Server profile",
    copyHapp: "Copy Profile for Happ",
    happCopied: "Profile copied. In Happ, choose + and import from the clipboard.",
    copyFailed: "Could not copy the profile.",
    getHapp: "Download Happ for Mac",
    testSystem: "Test Current Connection",
    happTestGuide: "Connect Happ before running this test of the current system route.",
    agTitle: "3. Connect before opening Antigravity",
    oneVpn: "Use one VPN at a time.",
    agGuide: "If Antigravity was already open, quit it fully with Command-Q on macOS and reopen it after the VPN is connected.",
    btnStartTun: "Start Full TUN VPN",
    btnStartProxy: "Start Local Proxy (7890)",
    btnStopVpn: "Stop",
    btnTestVpn: "Test Exit IP",
    btnTestAg: "Test Google Connectivity",
    btnInstallMihomo: "Install Mihomo with Homebrew",
    deploying: "Deploying Worker to Cloudflare...",
    needKey: "Please enter your Cloudflare API Key or Token.",
    checking: "Checking Cloudflare...",
    langSwitch: "فارسی"
  },
  fa: {
    title: "ویزارد Rick Rely",
    connectionTitle: "۱. برنامهٔ اتصال را آماده کنید",
    connectionGuide: "یکی از دو برنامهٔ Mihomo یا Happ را انتخاب کنید. اگر کانفیگ ذخیره‌شده دارید، می‌توانید از همین‌جا وصل شوید.",
    nextCloudflare: "ادامه به کلودفلر",
    backToConnect: "بازگشت به بخش اتصال",
    agReminderLink: "یادآوری آنتی‌گراویتی",
    historyTitle: "کانفیگ‌های ذخیره‌شده (سابقه)",
    resultTitle: "کانفیگ انتخاب‌شده",
    exportsTitle: "کد QR و دانلود کانفیگ‌ها",
    uriLabel: "لینک‌های VLESS",
    copyBtn: "کپی لینک اصلی VLESS",
    copyPoolBtn: "کپی همه کانفیگ‌های Pool",
    copiedPool: "همه کانفیگ‌های Pool در کلیپ‌بورد کپی شدند!",
    autoPoolHint: "موقع دیپلوی، IPهای تمیز کلودفلر خودکار اسکن می‌شوند و چند کانفیگ با قابلیت تعویض خودکار (مثل 9router) ساخته می‌شود.",
    dlTun: "دانلود کانفیگ Mihomo (حالت TUN)",
    dlProxy: "دانلود کانفیگ Mihomo (پروکسی محلی)",
    deployTitle: "۲. ورکر کلودفلر را بسازید",
    emailLabel: "ایمیل کلودفلر (برای Global API Key)",
    emailPh: "ایمیل خودتان (برای API Token اختیاری است)",
    keyLabel: "کلید Global API Key یا API Token کلودفلر",
    keyPh: "Global API Key یا API Token",
    discoverBtn: "شناسایی دامنه‌های اکانت",
    workerLabel: "نام ورکر (Worker Name)",
    domainLabel: "دامنه شخصی (اختیاری - پیشنهادی برای ایران)",
    domainPh: "مثلاً rick.yourdomain.com (خالی = workers.dev)",
    proxyIpLabel: "ProxyIP (اختیاری - برای سایت‌های پشت کلودفلر)",
    proxyIpPh: "در صورت نیاز وارد کنید، وگرنه خالی بگذارید",
    cleanIpLabel: "IP تمیز کلودفلر (اختیاری)",
    cleanIpPh: "خالی بگذارید تا از آدرس ورکر استفاده شود",
    scanBtn: "اسکن IP تمیز",
    scanning: "در حال تست سریع‌ترین IP تمیز کلودفلر...",
    deployBtn: "دیپلوی ورکر و ساخت کانفیگ",
    deleteBtn: "حذف",
    copied: "لینک VLESS در کلیپ‌بورد کپی شد!",
    vpnTitle: "اتصال با Mihomo روی مک",
    mihomoGuide: "برای آنتی‌گراویتی از تونل کل سیستم استفاده کنید. پروکسی محلی برای برنامه‌هایی است که روی پورت ۷۸۹۰ تنظیم شده‌اند.",
    getHomebrew: "دریافت Homebrew",
    vpnMissing: "اگر Mihomo را انتخاب کرده‌اید، اول آن را با Homebrew نصب کنید.",
    installingMihomo: "در حال نصب Mihomo با Homebrew…",
    vpnReady: "Mihomo نصب است.",
    vpnRunning: "Mihomo روشن است. برای تغییر کانفیگ یا حالت، اول اتصال را قطع کنید.",
    vpnNeedsConfig: "برای اتصال، یک ورکر بسازید یا یک کانفیگ ذخیره‌شده را انتخاب کنید.",
    vpnStatusError: "خواندن وضعیت Mihomo ممکن نشد.",
    happGuide: "یک پروفایل کپی کنید. در Happ دکمهٔ + را بزنید، از کلیپ‌بورد وارد کنید و با دکمهٔ اصلی وصل شوید.",
    happTun: "می‌توانید Xray TUN را خاموش بگذارید. اگر قوانین مسیریابی شخصی دارید، ترافیک گوگل را روی Proxy بگذارید.",
    happProfileLabel: "پروفایل سرور",
    copyHapp: "کپی پروفایل برای Happ",
    happCopied: "پروفایل کپی شد. در Happ دکمهٔ + را بزنید و از کلیپ‌بورد وارد کنید.",
    copyFailed: "کپی پروفایل ممکن نشد.",
    getHapp: "دانلود Happ برای مک",
    testSystem: "تست اتصال فعلی",
    happTestGuide: "اول Happ را وصل کنید. این تست از مسیر فعلی سیستم استفاده می‌کند.",
    agTitle: "۳. اول وی‌پی‌ان را وصل کنید، بعد آنتی‌گراویتی را باز کنید",
    oneVpn: "هم‌زمان فقط یک وی‌پی‌ان را وصل کنید.",
    agGuide: "اگر آنتی‌گراویتی از قبل باز است، روی مک با Command+Q آن را کامل ببندید. بعد از وصل‌شدن وی‌پی‌ان، دوباره بازش کنید.",
    btnStartTun: "وصل‌کردن تونل کل سیستم",
    btnStartProxy: "وصل‌کردن پروکسی محلی (۷۸۹۰)",
    btnStopVpn: "توقف",
    btnTestVpn: "تست IP خروجی",
    btnTestAg: "تست دسترسی به گوگل",
    btnInstallMihomo: "نصب Mihomo با Homebrew",
    deploying: "در حال دیپلوی ورکر روی کلودفلر...",
    needKey: "لطفاً API Key یا Token کلودفلر را وارد کنید.",
    checking: "در حال بررسی اکانت کلودفلر...",
    langSwitch: "English"
  }
};

let currentLang = localStorage.getItem("rr_lang") || "fa";
let historyItems = [];
let activeUuid = "";
let lastUri = "";
let lastPool = [];
let vpnStatus = null;
let vpnBusy = false;

function applyLang() {
  const dict = I18N[currentLang];
  document.documentElement.lang = currentLang;
  document.documentElement.dir = currentLang === "fa" ? "rtl" : "ltr";
  document.getElementById("langBtn").textContent = dict.langSwitch;
  document.querySelectorAll("[data-i18n]").forEach(el => {
    const k = el.getAttribute("data-i18n");
    if (dict[k]) el.textContent = dict[k];
  });
  document.querySelectorAll("[data-ph]").forEach(el => {
    const k = el.getAttribute("data-ph");
    if (dict[k]) el.placeholder = dict[k];
  });
  renderHistory();
  renderVpnStatus();
}

function toggleLang() {
  currentLang = currentLang === "fa" ? "en" : "fa";
  localStorage.setItem("rr_lang", currentLang);
  applyLang();
}

function selectConfig(item) {
  if (!item) return;
  activeUuid = item.uuid;
  lastUri = item.vless_uri;
  lastPool = item.vless_pool || [item.vless_uri];
  const hostsCount = (item.pool_hosts || [item.connect_host]).length;
  document.getElementById("activeMeta").textContent =
    `Worker: https://${item.sni_host}  |  Pool IPs: ${hostsCount}  |  UUID: ${item.uuid}`;
  document.getElementById("qrBox").innerHTML = item.qrSvg;
  document.getElementById("vlessUri").textContent = lastPool.join("\n");
  document.getElementById("dlTun").href = `/download/mihomo-config.yaml?uuid=${encodeURIComponent(item.uuid)}`;
  document.getElementById("dlProxy").href = `/download/mihomo-proxy-only.yaml?uuid=${encodeURIComponent(item.uuid)}`;
  document.getElementById("resultCard").classList.add("show");
  renderHappProfiles();
  renderHistory();
  renderVpnStatus();
}

function renderHappProfiles() {
  const select = document.getElementById("happProfile");
  select.replaceChildren();
  lastPool.forEach((uri, index) => {
    const option = document.createElement("option");
    option.textContent = "Rick-Rely-" + (index + 1);
    option.value = uri;
    select.appendChild(option);
  });
  select.disabled = !lastPool.length;
  document.getElementById("btnCopyHapp").disabled = select.disabled;
  document.getElementById("happCopyStatus").textContent = "";
}

function renderHistory() {
  const card = document.getElementById("historyCard");
  const list = document.getElementById("historyList");
  const dict = I18N[currentLang];
  if (!historyItems.length) {
    card.style.display = "none";
    return;
  }
  card.style.display = "block";
  list.innerHTML = "";
  historyItems.forEach(item => {
    const row = document.createElement("div");
    row.className = "history-item" + (item.uuid === activeUuid ? " active" : "");
    const meta = document.createElement("button");
    meta.type = "button";
    meta.className = "history-meta";
    meta.onclick = () => selectConfig(item);
    meta.setAttribute("aria-pressed", String(item.uuid === activeUuid));
    const host = document.createElement("div");
    host.className = "history-host";
    host.textContent = `https://${item.sni_host}`;
    const sub = document.createElement("div");
    sub.className = "history-sub";
    sub.textContent = `UUID: ${item.uuid}`;
    meta.appendChild(host);
    meta.appendChild(sub);

    const del = document.createElement("button");
    del.className = "btn btn-danger";
    del.type = "button";
    del.textContent = dict.deleteBtn;
    del.onclick = async (e) => {
      e.stopPropagation();
      await deleteHistory(item.uuid);
    };

    row.appendChild(meta);
    row.appendChild(del);
    list.appendChild(row);
  });
}

async function loadHistory() {
  try {
    const res = await fetch("/api/history");
    const data = await res.json();
    historyItems = data.items || [];
    if (historyItems.length > 0) {
      const match = historyItems.find(x => x.uuid === activeUuid) || historyItems[0];
      selectConfig(match);
    } else {
      activeUuid = "";
      lastUri = "";
      lastPool = [];
      document.getElementById("resultCard").classList.remove("show");
      renderHappProfiles();
      renderHistory();
      renderVpnStatus();
    }
  } catch {}
}

async function deleteHistory(id) {
  await fetch(`/api/history?uuid=${encodeURIComponent(id)}`, { method: "DELETE" });
  if (activeUuid === id) activeUuid = "";
  await loadHistory();
}

async function discoverAccount() {
  const dict = I18N[currentLang];
  const apiKey = document.getElementById("apiKey").value.trim();
  const email = document.getElementById("email").value.trim();
  const msg = document.getElementById("discoverMsg");
  if (!apiKey) { msg.textContent = dict.needKey; return; }
  msg.textContent = dict.checking;
  try {
    const res = await fetch("/api/discover", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ apiKey, email })
    });
    const data = await res.json();
    if (!res.ok) { msg.textContent = data.error || "Error"; return; }
    const dl = document.getElementById("zoneSuggestions");
    dl.innerHTML = "";
    (data.zones || []).forEach(z => {
      const opt = document.createElement("option");
      opt.value = "rick." + z;
      dl.appendChild(opt);
    });
    msg.textContent = `${data.accountName} | Zones: ${(data.zones || []).join(", ") || "none"}`;
  } catch (e) {
    msg.textContent = e.message;
  }
}

async function scanCleanIp() {
  const dict = I18N[currentLang];
  const btn = document.getElementById("scanBtn");
  const msg = document.getElementById("scanMsg");
  const host = document.getElementById("customDomain").value.trim() || "cloudflare.com";
  btn.disabled = true;
  msg.textContent = dict.scanning;
  try {
    const res = await fetch(`/api/scan-ip?host=${encodeURIComponent(host)}`);
    const data = await res.json();
    if (data.bestIp) {
      document.getElementById("cleanIp").value = data.bestIp;
      msg.textContent = (data.results || []).slice(0, 3).map(r => `${r.ip} (${r.latency_ms}ms)`).join(" | ");
    } else {
      msg.textContent = "No reachable IP found.";
    }
  } catch (e) {
    msg.textContent = e.message;
  } finally {
    btn.disabled = false;
  }
}

async function deployWorker() {
  const dict = I18N[currentLang];
  const btn = document.getElementById("deployBtn");
  const status = document.getElementById("status");
  const payload = {
    email: document.getElementById("email").value.trim(),
    apiKey: document.getElementById("apiKey").value.trim(),
    workerName: document.getElementById("workerName").value.trim() || "rr-bridge",
    customDomain: document.getElementById("customDomain").value.trim(),
    proxyIp: document.getElementById("proxyIp").value.trim()
  };
  if (!payload.apiKey) {
    status.className = "status err";
    status.textContent = dict.needKey;
    return;
  }
  btn.disabled = true;
  document.getElementById("deployNext").hidden = true;
  status.className = "status";
  status.textContent = dict.deploying;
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
    status.textContent = `https://${data.sniHost}\nUUID: ${data.uuid}`;
    activeUuid = data.uuid;
    await loadHistory();
    document.getElementById("deployNext").hidden = false;
  } catch (e) {
    status.className = "status err";
    status.textContent = e.message;
  } finally {
    btn.disabled = false;
  }
}

async function copyConfig(text, statusId, message) {
  if (!text) return;
  const st = document.getElementById(statusId);
  try {
    await navigator.clipboard.writeText(text);
    st.className = "status ok";
    st.textContent = I18N[currentLang][message];
  } catch {
    st.className = "status err";
    st.textContent = I18N[currentLang].copyFailed;
  }
}

function renderVpnStatus() {
  const dict = I18N[currentLang];
  const installed = vpnStatus?.mihomoInstalled;
  const running = vpnStatus?.running;
  const status = document.getElementById("vpnStatusText");
  if (!vpnStatus) status.textContent = "…";
  else if (vpnStatus.error) status.textContent = dict.vpnStatusError;
  else if (running) status.textContent = dict.vpnRunning;
  else status.textContent = installed ? dict.vpnReady : dict.vpnMissing;
  if (installed && !activeUuid && !running) {
    status.textContent += " " + dict.vpnNeedsConfig;
  }
  document.getElementById("mihomoInstallWrap").hidden = !vpnStatus || !!vpnStatus.error || installed;
  document.getElementById("btnInstallMihomo").disabled = vpnBusy;
  document.getElementById("btnStartTun").disabled = vpnBusy || !installed || running || !activeUuid;
  document.getElementById("btnStartProxy").disabled = vpnBusy || !installed || running || !activeUuid;
  for (const id of ["btnStopVpn", "btnTestVpn", "btnTestAg"]) {
    document.getElementById(id).disabled = vpnBusy || !running;
  }
}

async function refreshVpnStatus() {
  try {
    const res = await fetch("/api/vpn/status");
    if (!res.ok) throw new Error();
    vpnStatus = await res.json();
  } catch {
    vpnStatus = {error: true};
  }
  renderVpnStatus();
}

async function vpnAction(action) {
  const msg = document.getElementById("vpnActionMsg");
  msg.className = "status";
  msg.textContent = action === "install-mihomo" ? I18N[currentLang].installingMihomo : "…";
  vpnBusy = true;
  renderVpnStatus();
  try {
    const uuid = action.startsWith("start-") ? "?uuid=" + encodeURIComponent(activeUuid) : "";
    const res = await fetch(`/api/vpn/${action}${uuid}`, { method: "POST" });
    const data = await res.json();
    msg.className = res.ok ? "status ok" : "status err";
    msg.textContent = data.message || data.error || "Done";
    await refreshVpnStatus();
    if (action === "install-mihomo" && res.ok && vpnStatus?.mihomoInstalled && !activeUuid) {
      document.getElementById("cloudflare-step").focus();
    }
  } catch (e) {
    msg.className = "status err";
    msg.textContent = e.message;
  } finally {
    vpnBusy = false;
    renderVpnStatus();
  }
}

async function vpnTest() {
  const msg = document.getElementById("vpnActionMsg");
  msg.className = "status";
  msg.textContent = "...";
  try {
    const res = await fetch("/api/vpn/test");
    const data = await res.json();
    msg.className = res.ok ? "status ok" : "status err";
    msg.textContent = data.output || data.error || "Failed";
  } catch (e) {
    msg.className = "status err";
    msg.textContent = e.message;
  }
}

async function vpnTestAntigravity(system = false) {
  const msg = document.getElementById(system ? "happTestStatus" : "vpnActionMsg");
  const button = document.getElementById(system ? "btnTestHapp" : "btnTestAg");
  button.disabled = true;
  msg.className = "status";
  msg.textContent = currentLang === "fa" ? "در حال تست سرویس‌های آنتی‌گراویتی و گوگل..." : "Testing Antigravity & Google endpoints...";
  try {
    const res = await fetch("/api/vpn/test-antigravity" + (system ? "?via=system" : ""));
    const data = await res.json();
    msg.className = data.allOk ? "status ok" : "status err";
    msg.textContent = (data.results || []).join("\n") || data.error || "Failed";
  } catch (e) {
    msg.className = "status err";
    msg.textContent = e.message;
  } finally {
    button.disabled = false;
  }
}

applyLang();
loadHistory();
refreshVpnStatus();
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

    def _mihomo_pid(self) -> int | None:
        pid_file = OUTPUT_DIR / "mihomo.pid"
        try:
            pid = int(pid_file.read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            return None
        if pid <= 1:
            return None
        result = subprocess.run(["ps", "-p", str(pid), "-o", "comm="], capture_output=True, text=True)
        if result.returncode == 0 and Path(result.stdout.strip()).name == "mihomo":
            return pid
        return None

    def _mihomo_profile(self, config_uuid: str, enable_tun: bool) -> str | None:
        item = next((record for record in load_history() if record.get("uuid") == config_uuid), None)
        if item is None:
            return None
        return build_mihomo_yaml(
            item["uuid"], item["connect_host"], item["sni_host"],
            enable_tun=enable_tun, pool_hosts=item.get("pool_hosts"),
        )

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            body = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if path == "/api/scan-ip":
            host = qs.get("host", ["cloudflare.com"])[0] or "cloudflare.com"
            results = find_clean_ips(host, max_results=5)
            best = results[0]["ip"] if results else ""
            self._send_json(200, {"bestIp": best, "results": results})
            return

        if path == "/api/vpn/status":
            mihomo_bin = shutil.which("mihomo") or ("/opt/homebrew/bin/mihomo" if os.path.exists("/opt/homebrew/bin/mihomo") else "")
            pid = self._mihomo_pid()
            self._send_json(200, {"mihomoInstalled": bool(mihomo_bin), "running": pid is not None, "pid": str(pid or "")})
            return

        if path == "/api/vpn/test":
            try:
                proxy_handler = urllib.request.ProxyHandler({"http": "http://127.0.0.1:7890", "https": "http://127.0.0.1:7890"})
                opener = urllib.request.build_opener(proxy_handler)
                with opener.open("https://httpbin.org/ip", timeout=10) as resp:
                    out = resp.read().decode("utf-8").strip()
                self._send_json(200, {"output": out})
            except Exception as e:
                self._send_json(400, {"error": f"Proxy test failed (start proxy/TUN first): {e}"})
            return

        if path == "/api/vpn/test-antigravity":
            import time as _time
            import urllib.error as _uerr
            system_route = qs.get("via") == ["system"]
            proxies = {} if system_route else {"https": "http://127.0.0.1:7890"}
            proxy_handler = urllib.request.ProxyHandler(proxies)
            opener = urllib.request.build_opener(proxy_handler)
            targets = [
                ("Google", "https://www.google.com/generate_204"),
                ("Google OAuth", "https://accounts.google.com/"),
                ("Gemini API", "https://generativelanguage.googleapis.com/"),
                ("Antigravity (CloudCode)", "https://daily-cloudcode-pa.googleapis.com/"),
            ]
            lines = []
            all_ok = True
            for label, url in targets:
                t0 = _time.perf_counter()
                try:
                    req = urllib.request.Request(url, method="GET")
                    with opener.open(req, timeout=10) as resp:
                        ms = round((_time.perf_counter() - t0) * 1000)
                        lines.append(f"[REACHABLE] {label}: HTTP {resp.status} ({ms} ms)")
                except _uerr.HTTPError as he:
                    ms = round((_time.perf_counter() - t0) * 1000)
                    body = b""
                    with he:
                        if he.code in (400, 403):
                            try:
                                body = he.read(8192).lower()
                            except (OSError, HTTPException):
                                pass
                    if b"user location is not supported" in body:
                        all_ok = False
                        lines.append(f"[REGION BLOCKED] {label}: User location is not supported (HTTP {he.code}, {ms} ms)")
                    elif he.code in (401, 404):
                        lines.append(f"[REACHABLE] {label}: HTTP {he.code} ({ms} ms)")
                    else:
                        all_ok = False
                        lines.append(f"[HTTP ERROR] {label}: HTTP {he.code} ({ms} ms)")
                except Exception as ex:
                    all_ok = False
                    lines.append(f"[FAIL] {label}: {ex}")
            if system_route:
                lines.append("Checked the current system route. Confirm Happ is connected before using this result.")
            lines.append("Connectivity test only. Send a message in Antigravity to check account and model access.")
            self._send_json(200 if all_ok else 400, {"allOk": all_ok, "results": lines})
            return

        if path == "/api/history":
            items = []
            for item in load_history():
                enriched = dict(item)
                enriched["qrSvg"] = to_svg(item["vless_uri"]) if item.get("vless_uri") else ""
                items.append(enriched)
            self._send_json(200, {"items": items})
            return

        if path in ("/download/mihomo-config.yaml", "/download/mihomo-proxy-only.yaml"):
            fname = path.split("/")[-1]
            target_uuid = qs.get("uuid", [""])[0]
            enable_tun = fname == "mihomo-config.yaml"
            data = None
            if target_uuid:
                profile = self._mihomo_profile(target_uuid, enable_tun)
                if profile is None:
                    self.send_error(404, "Saved configuration not found")
                    return
                data = profile.encode("utf-8")
            if data is None:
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

    def do_DELETE(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/history":
            target_uuid = urllib.parse.parse_qs(parsed.query).get("uuid", [""])[0]
            history = [x for x in load_history() if x.get("uuid") != target_uuid]
            OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            HISTORY_FILE.write_text(json.dumps(history, indent=2) + "\n", encoding="utf-8")
            self._send_json(200, {"ok": True})
            return
        self.send_error(404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)

        if self.path == "/api/vpn/install-mihomo":
            brew_bin = shutil.which("brew") or ("/opt/homebrew/bin/brew" if os.path.exists("/opt/homebrew/bin/brew") else "")
            if not brew_bin:
                self._send_json(400, {"error": "Install Homebrew first, then use the Mihomo install button again."})
                return
            res = subprocess.run([brew_bin, "install", "mihomo"], capture_output=True, text=True)
            if res.returncode == 0:
                self._send_json(200, {"message": "Mihomo installed successfully!"})
            else:
                self._send_json(400, {"error": (res.stderr or res.stdout).strip()})
            return

        if parsed.path in ("/api/vpn/start-tun", "/api/vpn/start-proxy"):
            if self._mihomo_pid():
                self._send_json(409, {"error": "Stop the running Mihomo tunnel or proxy before starting another."})
                return
            enable_tun = parsed.path.endswith("start-tun")
            vpn_sh = OUTPUT_DIR.parent / "vpn.sh"
            mihomo_bin = shutil.which("mihomo") or "/opt/homebrew/bin/mihomo"
            cfg = OUTPUT_DIR / ("mihomo-config.yaml" if enable_tun else "mihomo-proxy-only.yaml")
            config_uuid = urllib.parse.parse_qs(parsed.query).get("uuid", [""])[0]
            if config_uuid:
                profile = self._mihomo_profile(config_uuid, enable_tun)
                if profile is None:
                    self._send_json(404, {"error": "Saved configuration not found."})
                    return
                cfg = OUTPUT_DIR / "mihomo-selected.yaml"
                cfg.write_text(profile, encoding="utf-8")
            pid_file = OUTPUT_DIR / "mihomo.pid"
            log_file = OUTPUT_DIR / "mihomo.log"
            if not cfg.exists():
                self._send_json(400, {"error": "Generate a config first."})
                return
            pid_file.unlink(missing_ok=True)
            if not enable_tun:
                res = subprocess.run([str(vpn_sh), "start", "--proxy", str(cfg)], capture_output=True, text=True)
                if res.returncode == 0:
                    self._send_json(200, {"message": res.stdout.strip() or "Started local proxy on 127.0.0.1:7890"})
                else:
                    self._send_json(400, {"error": (res.stderr or res.stdout).strip()})
                return
            if platform.system() == "Darwin":
                import time
                launch = shlex.join([mihomo_bin, "-d", str(OUTPUT_DIR), "-f", str(cfg)])
                cmd = f"{launch} </dev/null >{shlex.quote(str(log_file))} 2>&1 & echo $! >{shlex.quote(str(pid_file))}; "
                cmd += shlex.join(["chown", f"{os.getuid()}:{os.getgid()}", str(pid_file), str(log_file)])
                osa = f'do shell script {json.dumps(cmd, ensure_ascii=False)} with administrator privileges'
                res = subprocess.run(["osascript", "-e", osa], capture_output=True, text=True)
                if res.returncode != 0:
                    self._send_json(400, {"error": (res.stderr or "Admin authorization cancelled").strip()})
                    return
                time.sleep(1.5)
                pid = self._mihomo_pid()
                if pid is not None:
                    self._send_json(200, {"message": f"Started Full TUN VPN! (PID {pid})"})
                else:
                    err_tail = log_file.read_text(encoding="utf-8")[-400:] if log_file.exists() else "Unknown error"
                    self._send_json(400, {"error": f"Mihomo failed to start: {err_tail}"})
            else:
                self._send_json(400, {"error": f"Run in terminal: sudo {vpn_sh} start"})
            return

        if self.path == "/api/vpn/stop":
            pid_file = OUTPUT_DIR / "mihomo.pid"
            if not pid_file.exists():
                self._send_json(200, {"message": "Already stopped."})
                return
            pid = self._mihomo_pid()
            if pid is not None:
                try:
                    os.kill(pid, 15)
                    pid_file.unlink(missing_ok=True)
                    self._send_json(200, {"message": f"Stopped (PID {pid})."})
                    return
                except PermissionError:
                    if platform.system() == "Darwin":
                        osa = f'do shell script "kill {pid}" with administrator privileges'
                        res = subprocess.run(["osascript", "-e", osa], capture_output=True, text=True)
                        if res.returncode == 0:
                            pid_file.unlink(missing_ok=True)
                            self._send_json(200, {"message": f"Stopped TUN VPN (PID {pid})."})
                            return
                        self._send_json(400, {"error": (res.stderr or "Failed to stop root process").strip()})
                        return
                except ProcessLookupError:
                    pass
            pid_file.unlink(missing_ok=True)
            self._send_json(200, {"message": "Stopped."})
            return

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

                hits = find_clean_ips(active_host, max_results=3)
                pool_hosts = [h["ip"] for h in hits]
                if active_host not in pool_hosts:
                    pool_hosts.append(active_host)
                connect_host = pool_hosts[0]
                vless_pool = build_vless_pool(worker_uuid, active_host, pool_hosts)
                vless_uri = vless_pool[0]
                qr_svg = to_svg(vless_uri)

                OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
                (OUTPUT_DIR / "vless-uri.txt").write_text(vless_uri + "\n", encoding="utf-8")
                (OUTPUT_DIR / "vless-pool.txt").write_text("\n".join(vless_pool) + "\n", encoding="utf-8")
                (OUTPUT_DIR / "vless-qr.svg").write_text(qr_svg, encoding="utf-8")
                (OUTPUT_DIR / "mihomo-config.yaml").write_text(
                    build_mihomo_yaml(worker_uuid, connect_host, active_host, enable_tun=True, pool_hosts=pool_hosts),
                    encoding="utf-8",
                )
                (OUTPUT_DIR / "mihomo-proxy-only.yaml").write_text(
                    build_mihomo_yaml(worker_uuid, connect_host, active_host, enable_tun=False, pool_hosts=pool_hosts),
                    encoding="utf-8",
                )
                save_deployment_record(
                    worker_name, active_host, connect_host, worker_uuid, vless_uri,
                    pool_hosts=pool_hosts, vless_pool=vless_pool,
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

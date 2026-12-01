#!/usr/bin/env python3
"""
Rick Rely — Bilingual (EN/FA) Graphical Local Web Wizard (Zero Dependencies)
Runs a local web UI to deploy to Cloudflare, manage config history, and generate VLESS + QR + Mihomo configs.
"""

import json
import os
import platform
import shutil
import subprocess
import threading
import urllib.parse
import urllib.request
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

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
  .history-meta { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
  .history-host { font-weight: 600; font-size: 14px; color: var(--text); direction: ltr; text-align: left; }
  .history-sub { font-size: 12px; color: var(--muted); direction: ltr; text-align: left; }
</style>
</head>
<body>
<div class="wrap">
  <div class="header">
    <h1 class="title" data-i18n="title">Rick Rely Wizard</h1>
    <div class="header-right">
      <span class="badge">Cloudflare VLESS-WS + Mihomo</span>
      <button id="langBtn" class="lang-btn" type="button" onclick="toggleLang()">فارسی</button>
    </div>
  </div>

  <div id="historyCard" class="card" style="display:none;">
    <h3 data-i18n="historyTitle">Saved Configs</h3>
    <div id="historyList" class="history-list"></div>
  </div>

  <div id="resultCard" class="card result">
    <h3 data-i18n="resultTitle">Ready to Connect</h3>
    <div id="activeMeta" class="hint" style="margin-bottom: 14px; direction: ltr;"></div>
    <div id="qrBox" class="qr-box"></div>
    <label data-i18n="uriLabel">VLESS Pool (Import into V2Box / Streisand / Hiddify / V2RayTun)</label>
    <div id="vlessUri" class="uri-box"></div>
    <div class="actions">
      <button class="btn btn-primary" style="width:auto;" type="button" onclick="copyUri()" data-i18n="copyBtn">Copy Primary VLESS</button>
      <button class="btn btn-secondary" type="button" onclick="copyPool()" data-i18n="copyPoolBtn">Copy All Pool Configs</button>
      <a id="dlTun" class="btn btn-secondary" href="/download/mihomo-config.yaml" download="mihomo-config.yaml" data-i18n="dlTun">Download Mihomo TUN Config</a>
      <a id="dlProxy" class="btn btn-secondary" href="/download/mihomo-proxy-only.yaml" download="mihomo-proxy-only.yaml" data-i18n="dlProxy">Download Mihomo Proxy Config</a>
    </div>
    <div id="copyStatus" class="status"></div>
    <div id="clientGuide" class="hint" style="margin-top:12px; line-height:1.7;" data-i18n="clientGuide"></div>
  </div>

  <div class="card">
    <h3 data-i18n="vpnTitle">System VPN Control (No Extra App Needed with Mihomo)</h3>
    <div id="vpnStatusText" class="hint" style="margin-bottom:12px;">...</div>
    <div class="actions">
      <button id="btnStartTun" class="btn btn-primary" style="width:auto;" type="button" onclick="vpnAction('start-tun')" data-i18n="btnStartTun">Start Full TUN VPN (macOS)</button>
      <button id="btnStartProxy" class="btn btn-secondary" type="button" onclick="vpnAction('start-proxy')" data-i18n="btnStartProxy">Start Local Proxy (7890)</button>
      <button id="btnStopVpn" class="btn btn-danger" type="button" onclick="vpnAction('stop')" data-i18n="btnStopVpn">Stop</button>
      <button id="btnTestVpn" class="btn btn-secondary" type="button" onclick="vpnTest()" data-i18n="btnTestVpn">Test Exit IP</button>
      <button id="btnTestAg" class="btn btn-secondary" type="button" onclick="vpnTestAntigravity()" data-i18n="btnTestAg">Test Antigravity &amp; Google</button>
    </div>
    <div id="vpnActionMsg" class="status"></div>
    <div id="mihomoInstallWrap" style="display:none; margin-top:12px;">
      <button id="btnInstallMihomo" class="btn btn-secondary" type="button" onclick="vpnAction('install-mihomo')" data-i18n="btnInstallMihomo">Install Mihomo Automatically (Homebrew)</button>
      <div class="uri-box" style="margin-top:8px;">brew install mihomo</div>
    </div>
  </div>

  <div class="card">
    <h3 data-i18n="deployTitle">Deploy New Cloudflare Worker</h3>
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
  </div>
</div>

<script>
const I18N = {
  en: {
    title: "Rick Rely Wizard",
    historyTitle: "Saved Configs",
    resultTitle: "Ready to Connect",
    uriLabel: "VLESS Pool (Import into V2Box / Streisand / Hiddify / V2RayTun)",
    copyBtn: "Copy Primary VLESS",
    copyPoolBtn: "Copy All Pool Configs",
    copiedPool: "All pool configs copied to clipboard!",
    autoPoolHint: "Clean Cloudflare IPs are scanned automatically on deploy to build a multi-IP auto-fallback pool.",
    dlTun: "Download Mihomo TUN Config",
    dlProxy: "Download Mihomo Proxy Config",
    deployTitle: "Deploy New Cloudflare Worker",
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
    clientGuide: "No Mihomo? Just scan the QR code or copy the VLESS URI into Streisand, Hiddify, V2RayTun, or V2Box, enable TUN/VPN mode inside the app, and connect.",
    vpnTitle: "macOS System VPN Control (Mihomo)",
    btnStartTun: "Start Full TUN VPN",
    btnStartProxy: "Start Local Proxy (7890)",
    btnStopVpn: "Stop",
    btnTestVpn: "Test Exit IP",
    btnTestAg: "Test Antigravity & Google",
    btnInstallMihomo: "Install Mihomo Automatically (Homebrew)",
    deploying: "Deploying Worker to Cloudflare...",
    needKey: "Please enter your Cloudflare API Key or Token.",
    checking: "Checking Cloudflare...",
    langSwitch: "فارسی"
  },
  fa: {
    title: "ویزارد Rick Rely",
    historyTitle: "کانفیگ‌های ذخیره‌شده (سابقه)",
    resultTitle: "آماده اتصال",
    uriLabel: "لیست کانفیگ VLESS (قابل ایمپورت در V2Box / Streisand / Hiddify / V2RayTun)",
    copyBtn: "کپی لینک اصلی VLESS",
    copyPoolBtn: "کپی همه کانفیگ‌های Pool",
    copiedPool: "همه کانفیگ‌های Pool در کلیپ‌بورد کپی شدند!",
    autoPoolHint: "موقع دیپلوی، IPهای تمیز کلودفلر خودکار اسکن می‌شوند و چند کانفیگ با قابلیت تعویض خودکار (مثل 9router) ساخته می‌شود.",
    dlTun: "دانلود کانفیگ Mihomo (حالت TUN)",
    dlProxy: "دانلود کانفیگ Mihomo (پروکسی محلی)",
    deployTitle: "ساخت و دیپلوی ورکر جدید کلودفلر",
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
    clientGuide: "اگر Mihomo ندارید: کافیست QR Code را اسکن یا لینک VLESS را در Streisand، Hiddify، V2RayTun یا V2Box وارد کنید، حالت TUN/VPN را در برنامه روشن کنید و وصل شوید.",
    vpnTitle: "کنترل مستقیم VPN کل سیستم (با Mihomo)",
    btnStartTun: "روشن کردن Full TUN VPN",
    btnStartProxy: "روشن کردن پروکسی محلی (7890)",
    btnStopVpn: "توقف",
    btnTestVpn: "تست IP خروجی",
    btnTestAg: "تست اتصال آنتی‌گراویتی و گوگل",
    btnInstallMihomo: "نصب خودکار Mihomo (از طریق Homebrew)",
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
  renderHistory();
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
    row.onclick = () => selectConfig(item);

    const meta = document.createElement("div");
    meta.className = "history-meta";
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
      document.getElementById("resultCard").classList.remove("show");
      renderHistory();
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
  } catch (e) {
    status.className = "status err";
    status.textContent = e.message;
  } finally {
    btn.disabled = false;
  }
}

function copyUri() {
  if (!lastUri) return;
  navigator.clipboard.writeText(lastUri);
  const st = document.getElementById("copyStatus");
  st.className = "status ok";
  st.textContent = I18N[currentLang].copied;
}

function copyPool() {
  if (!lastPool.length) return;
  navigator.clipboard.writeText(lastPool.join("\n"));
  const st = document.getElementById("copyStatus");
  st.className = "status ok";
  st.textContent = I18N[currentLang].copiedPool;
}

async function refreshVpnStatus() {
  try {
    const res = await fetch("/api/vpn/status");
    const data = await res.json();
    const st = document.getElementById("vpnStatusText");
    const hint = document.getElementById("mihomoInstallWrap");
    if (!data.mihomoInstalled) {
      st.textContent = currentLang === "fa"
        ? "Mihomo نصب نیست. می‌توانید از Streisand / Hiddify / V2RayTun استفاده کنید یا با دستور زیر نصبش کنید:"
        : "Mihomo is not installed. Use Streisand / Hiddify / V2RayTun, or install Mihomo with:";
      hint.style.display = "block";
    } else {
      hint.style.display = "none";
      st.textContent = data.running
        ? (currentLang === "fa" ? `وضعیت: روشن (PID ${data.pid})` : `Status: RUNNING (PID ${data.pid})`)
        : (currentLang === "fa" ? "وضعیت: خاموش (Mihomo آماده اجراست)" : "Status: STOPPED (Mihomo ready)");
    }
  } catch {}
}

async function vpnAction(action) {
  const msg = document.getElementById("vpnActionMsg");
  msg.className = "status";
  msg.textContent = "...";
  try {
    const res = await fetch(`/api/vpn/${action}`, { method: "POST" });
    const data = await res.json();
    msg.className = res.ok ? "status ok" : "status err";
    msg.textContent = data.message || data.error || "Done";
    await refreshVpnStatus();
  } catch (e) {
    msg.className = "status err";
    msg.textContent = e.message;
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

async function vpnTestAntigravity() {
  const msg = document.getElementById("vpnActionMsg");
  msg.className = "status";
  msg.textContent = currentLang === "fa" ? "در حال تست سرویس‌های آنتی‌گراویتی و گوگل..." : "Testing Antigravity & Google endpoints...";
  try {
    const res = await fetch("/api/vpn/test-antigravity");
    const data = await res.json();
    msg.className = data.allOk ? "status ok" : "status err";
    msg.textContent = (data.results || []).join("\n") || data.error || "Failed";
  } catch (e) {
    msg.className = "status err";
    msg.textContent = e.message;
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
            pid_file = OUTPUT_DIR / "mihomo.pid"
            running = False
            pid = ""
            if pid_file.exists():
                pid = pid_file.read_text(encoding="utf-8").strip()
                if pid.isdigit():
                    try:
                        os.kill(int(pid), 0)
                        running = True
                    except PermissionError:
                        running = True
                    except OSError:
                        running = False
            self._send_json(200, {"mihomoInstalled": bool(mihomo_bin), "running": running, "pid": pid})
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
            proxy_handler = urllib.request.ProxyHandler({"http": "http://127.0.0.1:7890", "https": "http://127.0.0.1:7890"})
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
                        lines.append(f"[OK] {label}: HTTP {resp.status} ({ms} ms)")
                except _uerr.HTTPError as he:
                    ms = round((_time.perf_counter() - t0) * 1000)
                    # 404/401 on root API endpoints means reachable and NOT geo-blocked (403 = blocked)
                    if he.code in (400, 401, 404):
                        lines.append(f"[OK] {label}: Reachable (HTTP {he.code}, {ms} ms)")
                    else:
                        all_ok = False
                        lines.append(f"[BLOCKED/ERR] {label}: HTTP {he.code} ({ms} ms)")
                except Exception as ex:
                    all_ok = False
                    lines.append(f"[FAIL] {label}: {ex}")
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
                match = next((x for x in load_history() if x.get("uuid") == target_uuid), None)
                if match:
                    data = build_mihomo_yaml(
                        match["uuid"],
                        match["connect_host"],
                        match["sni_host"],
                        enable_tun=enable_tun,
                        pool_hosts=match.get("pool_hosts"),
                    ).encode("utf-8")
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
        if self.path == "/api/vpn/start-proxy":
            vpn_sh = OUTPUT_DIR.parent / "vpn.sh"
            res = subprocess.run([str(vpn_sh), "start", "--proxy"], capture_output=True, text=True)
            if res.returncode == 0:
                self._send_json(200, {"message": res.stdout.strip() or "Started local proxy on 127.0.0.1:7890"})
            else:
                self._send_json(400, {"error": (res.stderr or res.stdout).strip()})
            return

        if self.path == "/api/vpn/install-mihomo":
            brew_bin = shutil.which("brew") or ("/opt/homebrew/bin/brew" if os.path.exists("/opt/homebrew/bin/brew") else "")
            if not brew_bin:
                self._send_json(400, {"error": "Homebrew is not installed. Install Mihomo manually or use V2Box / Streisand / Hiddify."})
                return
            res = subprocess.run([brew_bin, "install", "mihomo"], capture_output=True, text=True)
            if res.returncode == 0:
                self._send_json(200, {"message": "Mihomo installed successfully!"})
            else:
                self._send_json(400, {"error": (res.stderr or res.stdout).strip()})
            return

        if self.path == "/api/vpn/start-tun":
            vpn_sh = OUTPUT_DIR.parent / "vpn.sh"
            mihomo_bin = shutil.which("mihomo") or "/opt/homebrew/bin/mihomo"
            cfg = OUTPUT_DIR / "mihomo-config.yaml"
            pid_file = OUTPUT_DIR / "mihomo.pid"
            log_file = OUTPUT_DIR / "mihomo.log"
            if not cfg.exists():
                self._send_json(400, {"error": "Generate a config first."})
                return
            if platform.system() == "Darwin":
                import time
                cmd = f"'{mihomo_bin}' -d '{OUTPUT_DIR}' -f '{cfg}' </dev/null >'{log_file}' 2>&1 & echo $! >'{pid_file}'; chown {os.getuid()}:{os.getgid()} '{pid_file}' '{log_file}'"
                osa = f'do shell script "{cmd}" with administrator privileges'
                res = subprocess.run(["osascript", "-e", osa], capture_output=True, text=True)
                if res.returncode != 0:
                    self._send_json(400, {"error": (res.stderr or "Admin authorization cancelled").strip()})
                    return
                time.sleep(1.5)
                pid = pid_file.read_text(encoding="utf-8").strip() if pid_file.exists() else ""
                alive = False
                if pid.isdigit():
                    try:
                        os.kill(int(pid), 0)
                        alive = True
                    except PermissionError:
                        alive = True
                    except OSError:
                        alive = False
                if alive:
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
            pid = pid_file.read_text(encoding="utf-8").strip()
            if pid.isdigit():
                try:
                    os.kill(int(pid), 15)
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

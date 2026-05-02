"""
╔══════════════════════════════════════════════════════════╗
║        CHANUA INTERNET — Admin Dashboard                 ║
║  Captive Portal Wi-Fi Hotspot with Mobile Money Vouchers ║
║  Requires: Python 3.x, Windows 10/11, Run as Admin       ║
╚══════════════════════════════════════════════════════════╝
"""

import tkinter as tk
from tkinter import ttk, messagebox, font as tkfont
import subprocess, threading, time, re, ctypes, sys
import json, os, uuid, socket, webbrowser
from datetime import datetime, timedelta
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, quote
import random, string

# ══════════════════════════════════════════════════════════════
#  PATHS & CONFIG
# ══════════════════════════════════════════════════════════════

BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
DATA_FILE  = os.path.join(BASE_DIR, "chanua_data.json")
PORTAL_DIR = os.path.join(BASE_DIR, "portal")
PORTAL_PORT = 8080

PLANS = {
    "SIKU":   {"label": "1 Day",   "duration_hours": 24,    "price": 1000,  "color": "#e65c00", "desc": "1 device for 1 day"},
    "WIKI":   {"label": "1 Week",  "duration_hours": 168,   "price": 5000,  "color": "#4a0080", "desc": "1 device for 7 days"},
    "MWEZI":  {"label": "1 Month", "duration_hours": 720,   "price": 18000, "color": "#1a6600", "desc": "1 device for 30 days"},
}

MOBILE_MONEY = {
    "M-Pesa":       {"color": "#c8102e", "bg": "#c8102e", "text": "white"},
    "Tigo Pesa":    {"color": "#f5a623", "bg": "#f5a623", "text": "white"},
    "Airtel Money": {"color": "#e2001a", "bg": "#e2001a", "text": "white"},
    "Halopesa":     {"color": "#f7941d", "bg": "#f7941d", "text": "white"},
}

# Colors
BG       = "#0d1117"
BG2      = "#161b27"
BG3      = "#1f2538"
BG4      = "#252d42"
ACCENT   = "#1a73e8"
GREEN    = "#2ecc71"
RED      = "#e74c3c"
ORANGE   = "#e67e22"
YELLOW   = "#f1c40f"
TEXT     = "#e8eaf6"
MUTED    = "#546e7a"
WHITE    = "#ffffff"
BORDER   = "#2a3550"

# ══════════════════════════════════════════════════════════════
#  HELPERS
# ══════════════════════════════════════════════════════════════

def is_admin():
    try:    return ctypes.windll.shell32.IsUserAnAdmin()
    except: return False

def now():
    return datetime.now()

def fmt_dt(dt):
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt)
    return dt.strftime("%d/%m/%Y %H:%M") if dt else "--"

def gen_voucher():
    """Generate a clean readable voucher like CHAN-A3F2-9KX1"""
    chars = string.ascii_uppercase + string.digits
    p1 = ''.join(random.choices(chars, k=4))
    p2 = ''.join(random.choices(chars, k=4))
    return f"CHAN-{p1}-{p2}"

def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except:
        return "192.168.137.1"

def hours_left(session):
    if not session.get("expires"):
        return 0
    exp = datetime.fromisoformat(session["expires"])
    delta = exp - now()
    return max(0, delta.total_seconds() / 3600)

# ══════════════════════════════════════════════════════════════
#  DATA STORE
# ══════════════════════════════════════════════════════════════

class DataStore:
    def __init__(self):
        self._data = {
            "vouchers": {},
            "transactions": [],
            "settings": {
                "business_name": "Chanua Internet",
                "ssid": "Chanua Internet",
                "wifi_password": "chanua2024",
                "paybill": "123456",
                "admin_phone": "0712345678",
                "currency": "TZS",
                "whatsapp": "255712345678",
                "tagline": "Fast. Affordable. Unlimited.",
            }
        }
        self.load()

    def load(self):
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE) as f:
                    loaded = json.load(f)
                    self._data.update(loaded)
            except:
                pass

    def save(self):
        with open(DATA_FILE, "w") as f:
            json.dump(self._data, f, indent=2, default=str)

    # ── Vouchers ──
    def create_voucher(self, plan_key, method, phone="", name=""):
        plan = PLANS[plan_key]
        code = gen_voucher()
        expires = (now() + timedelta(hours=plan["duration_hours"])).isoformat()
        v = {
            "code": code, "plan": plan_key, "method": method,
            "phone": phone, "name": name,
            "amount": plan["price"],
            "currency": self.get_settings().get("currency", "TZS"),
            "created": now().isoformat(),
            "expires": expires,
            "used": False, "used_at": None, "used_by_ip": None,
            "active": False,
        }
        self._data["vouchers"][code] = v
        tx = {
            "code": code, "plan": plan_key, "method": method,
            "phone": phone, "name": name,
            "amount": plan["price"], "status": "PAID",
            "time": now().isoformat(),
        }
        self._data["transactions"].append(tx)
        self.save()
        return v

    def redeem_voucher(self, code, ip=""):
        code = code.strip().upper()
        v = self._data["vouchers"].get(code)
        if not v:
            return False, "Voucher not found."
        if v.get("active") and v.get("used_by_ip") == ip:
            return True, v   # same device reconnecting — allow
        if v.get("used") and v.get("used_by_ip") != ip:
            return False, "Voucher already used on another device."
        exp = datetime.fromisoformat(v["expires"])
        if exp < now():
            return False, "Voucher has expired."
        v["used"] = True
        v["active"] = True
        v["used_at"] = now().isoformat()
        v["used_by_ip"] = ip
        self.save()
        return True, v

    def check_ip_access(self, ip):
        """Check if an IP has a currently active valid voucher."""
        for v in self._data["vouchers"].values():
            if v.get("used_by_ip") == ip and v.get("active"):
                exp = datetime.fromisoformat(v["expires"])
                if exp > now():
                    return True, v
                else:
                    v["active"] = False
                    self.save()
        return False, None

    def all_vouchers(self):
        return list(self._data["vouchers"].values())

    def active_vouchers(self):
        result = []
        for v in self.all_vouchers():
            if v.get("active"):
                exp = datetime.fromisoformat(v["expires"])
                if exp > now():
                    result.append(v)
                else:
                    v["active"] = False
        return result

    def expire_voucher(self, code):
        if code in self._data["vouchers"]:
            self._data["vouchers"][code]["expires"] = now().isoformat()
            self._data["vouchers"][code]["active"] = False
            self.save()

    # ── Transactions ──
    def all_transactions(self):
        return list(self._data["transactions"])

    def total_revenue(self):
        return sum(t.get("amount", 0) for t in self._data["transactions"] if t.get("status") == "PAID")

    def today_revenue(self):
        today = now().strftime("%Y-%m-%d")
        return sum(
            t.get("amount", 0) for t in self._data["transactions"]
            if t.get("status") == "PAID" and t.get("time", "").startswith(today)
        )

    # ── Settings ──
    def get_settings(self):
        return self._data.get("settings", {})

    def save_settings(self, s):
        self._data["settings"] = s
        self.save()


# ══════════════════════════════════════════════════════════════
#  CAPTIVE PORTAL HTTP SERVER
# ══════════════════════════════════════════════════════════════

_db_ref = None   # set after DataStore init

def build_portal_html(db: DataStore):
    """Generate portal HTML files dynamically from settings."""
    s = db.get_settings()
    name = s.get("business_name", "Chanua Internet")
    tagline = s.get("tagline", "Fast & Affordable Internet")
    cur = s.get("currency", "TZS")
    paybill = s.get("paybill", "N/A")
    admin_phone = s.get("admin_phone", "N/A")
    whatsapp = s.get("whatsapp", "")

    os.makedirs(PORTAL_DIR, exist_ok=True)

    # ── index.html — Welcome / Voucher entry + Buy ──
    index_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{name}</title>
<style>
  *{{box-sizing:border-box;margin:0;padding:0;font-family:'Segoe UI',sans-serif}}
  body{{background:#f0f4f8;min-height:100vh;display:flex;flex-direction:column}}
  .split{{display:flex;min-height:100vh}}
  .hero{{flex:1.2;background:linear-gradient(135deg,#1a237e 0%,#0d47a1 60%,#1565c0 100%);
    display:flex;align-items:center;justify-content:center;padding:40px;position:relative;overflow:hidden}}
  .hero::before{{content:'';position:absolute;top:-50%;left:-50%;width:200%;height:200%;
    background:radial-gradient(circle,rgba(255,255,255,0.05) 0%,transparent 60%);animation:pulse 4s infinite}}
  @keyframes pulse{{0%,100%{{transform:scale(1)}}50%{{transform:scale(1.05)}}}}
  .hero-text{{color:white;text-align:center;z-index:1}}
  .hero-text h1{{font-size:2.8rem;font-weight:800;letter-spacing:-1px;margin-bottom:12px}}
  .hero-text p{{font-size:1.1rem;opacity:0.85;max-width:320px;line-height:1.6}}
  .panel{{flex:1;background:white;display:flex;flex-direction:column;align-items:center;
    justify-content:center;padding:50px 40px}}
  .logo{{font-size:2rem;font-weight:900;color:#1a237e;margin-bottom:6px;letter-spacing:-1px}}
  .logo span{{color:#1565c0}}
  .wifi-icon{{font-size:2.5rem;margin-bottom:12px}}
  .subtitle{{color:#546e7a;font-size:0.95rem;margin-bottom:32px;text-align:center}}
  .btn{{display:block;width:100%;padding:16px;border:none;border-radius:10px;
    font-size:1.05rem;font-weight:700;cursor:pointer;transition:all .2s;text-decoration:none;
    text-align:center;margin-bottom:12px}}
  .btn-primary{{background:#1565c0;color:white}}
  .btn-primary:hover{{background:#0d47a1;transform:translateY(-1px)}}
  .btn-success{{background:#2e7d32;color:white}}
  .btn-success:hover{{background:#1b5e20;transform:translateY(-1px)}}
  .btn-whatsapp{{background:#25d366;color:white;font-size:0.95rem}}
  .btn-whatsapp:hover{{background:#128c7e}}
  .divider{{display:flex;align-items:center;margin:20px 0;color:#90a4ae;font-size:0.85rem}}
  .divider::before,.divider::after{{content:'';flex:1;height:1px;background:#e0e0e0}}
  .divider::before{{margin-right:12px}}.divider::after{{margin-left:12px}}
  .voucher-box{{width:100%;background:#f8f9fa;border:2px solid #e3f2fd;border-radius:12px;padding:24px;margin-bottom:20px}}
  .voucher-box h3{{color:#1a237e;font-size:1.1rem;margin-bottom:14px;display:flex;align-items:center;gap:8px}}
  .input{{width:100%;padding:14px 16px;border:2px solid #e0e0e0;border-radius:8px;
    font-size:1rem;transition:border .2s;outline:none;letter-spacing:2px;text-transform:uppercase}}
  .input:focus{{border-color:#1565c0}}
  .error{{background:#ffebee;color:#c62828;padding:10px 14px;border-radius:8px;
    font-size:0.9rem;margin-top:10px;display:none}}
  @media(max-width:700px){{
    .split{{flex-direction:column}}
    .hero{{padding:40px 20px;min-height:220px}}
    .hero-text h1{{font-size:1.8rem}}
    .panel{{padding:30px 20px}}
  }}
</style>
</head>
<body>
<div class="split">
  <div class="hero">
    <div class="hero-text">
      <div style="font-size:3rem;margin-bottom:16px">📡</div>
      <h1>{name}</h1>
      <p>{tagline}</p>
      <div style="margin-top:24px;opacity:0.7;font-size:0.85rem">
        Unlimited downloads &amp; streaming
      </div>
    </div>
  </div>
  <div class="panel">
    <div class="wifi-icon">🛜</div>
    <div class="logo">{name.split()[0]}<span>{name.split()[1] if len(name.split())>1 else ''}</span></div>
    <p class="subtitle">Enjoy unlimited ultra fast and affordable<br>internet on your device.</p>

    <div class="voucher-box">
      <h3>🎫 I have a voucher</h3>
      <input class="input" id="vcode" type="text" placeholder="Enter voucher code e.g. CHAN-XXXX-XXXX" maxlength="14">
      <div class="error" id="verr"></div>
      <button class="btn btn-success" style="margin-top:12px" onclick="redeemVoucher()">✓ &nbsp;Connect to Internet</button>
    </div>

    <div class="divider">OR</div>

    <a href="/packages" class="btn btn-primary">📦 &nbsp;View Packages &amp; Buy</a>
    {'<a href="https://wa.me/'+whatsapp+'" class="btn btn-whatsapp" target="_blank">💬  Customer Care (WhatsApp)</a>' if whatsapp else ''}
  </div>
</div>
<script>
function redeemVoucher(){{
  const code = document.getElementById('vcode').value.trim();
  const err = document.getElementById('verr');
  if(!code){{ err.style.display='block'; err.textContent='Please enter your voucher code.'; return; }}
  err.style.display='none';
  fetch('/redeem?code='+encodeURIComponent(code))
    .then(r=>r.json())
    .then(data=>{{
      if(data.success){{
        window.location.href = '/success?code='+encodeURIComponent(code);
      }} else {{
        err.style.display='block';
        err.textContent = data.message || 'Invalid voucher.';
      }}
    }}).catch(()=>{{
      err.style.display='block'; err.textContent='Connection error. Try again.';
    }});
}}
document.getElementById('vcode').addEventListener('keypress', e=>{{ if(e.key==='Enter') redeemVoucher(); }});
</script>
</body>
</html>"""

    # ── packages.html — Pick a plan ──
    plan_cards = ""
    for key, plan in PLANS.items():
        plan_cards += f"""
        <div class="plan-card" onclick="selectPlan('{key}',{plan['price']},'{plan['label']}')"
             id="card-{key}" style="--plan-color:{plan['color']}">
          <div class="plan-name">{key}</div>
          <div class="plan-price">{cur} {plan['price']:,}</div>
          <div class="plan-desc">{plan['desc']}</div>
        </div>"""

    packages_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>Select Package — {name}</title>
<style>
  *{{box-sizing:border-box;margin:0;padding:0;font-family:'Segoe UI',sans-serif}}
  body{{background:#f5f5f5;min-height:100vh;display:flex;flex-direction:column;align-items:center;padding:30px 16px}}
  .logo{{display:flex;flex-direction:column;align-items:center;margin-bottom:24px}}
  .logo img{{width:60px;height:60px;background:#1a237e;border-radius:50%;
    display:flex;align-items:center;justify-content:center;font-size:2rem}}
  .logo-icon{{width:60px;height:60px;background:#1a237e;border-radius:50%;
    display:flex;align-items:center;justify-content:center;font-size:1.8rem;margin-bottom:8px}}
  h2{{color:#263238;font-size:1.6rem;font-weight:700;margin-bottom:6px}}
  .sub{{color:#607d8b;font-size:0.9rem;margin-bottom:28px;text-align:center}}
  .plans{{display:flex;flex-direction:column;gap:16px;width:100%;max-width:480px}}
  .plan-card{{background:var(--plan-color);color:white;border-radius:16px;padding:24px 28px;
    cursor:pointer;transition:all .2s;box-shadow:0 4px 15px rgba(0,0,0,0.15);
    border:3px solid transparent;user-select:none}}
  .plan-card:hover{{transform:translateY(-3px);box-shadow:0 8px 25px rgba(0,0,0,0.2)}}
  .plan-card.selected{{border:3px solid white;transform:scale(1.02)}}
  .plan-name{{font-size:1.6rem;font-weight:900;letter-spacing:1px}}
  .plan-price{{font-size:1.3rem;font-weight:700;margin:4px 0}}
  .plan-desc{{font-size:0.9rem;opacity:0.9}}
  .actions{{margin-top:24px;width:100%;max-width:480px;display:flex;flex-direction:column;gap:10px}}
  .btn{{padding:16px;border:none;border-radius:10px;font-size:1rem;font-weight:700;
    cursor:pointer;transition:all .2s;text-decoration:none;text-align:center}}
  .btn-next{{background:#1565c0;color:white}}
  .btn-next:hover{{background:#0d47a1}}
  .btn-back{{background:#f9a825;color:#333}}
  .btn-back:hover{{background:#f57f17}}
  .btn-wa{{background:#25d366;color:white}}
</style>
</head>
<body>
  <div class="logo">
    <div class="logo-icon">📡</div>
    <div style="font-weight:900;font-size:1.3rem;color:#1a237e">{name}</div>
  </div>
  <h2>Select your package</h2>
  <p class="sub">Download and stream as much as you like with our unlimited packages</p>
  <div class="plans">{plan_cards}</div>
  <div class="actions">
    <button class="btn btn-next" onclick="goNext()">Next →</button>
    <a href="/" class="btn btn-back">← Back to home</a>
    {'<a href="https://wa.me/'+whatsapp+'" class="btn btn-wa" target="_blank">💬 Customer Care</a>' if whatsapp else ''}
  </div>
<script>
let selected = null;
function selectPlan(key, price, label){{
  selected = {{key, price, label}};
  document.querySelectorAll('.plan-card').forEach(c=>c.classList.remove('selected'));
  document.getElementById('card-'+key).classList.add('selected');
}}
function goNext(){{
  if(!selected){{ alert('Please select a package first.'); return; }}
  window.location.href = '/payment?plan='+selected.key;
}}
</script>
</body>
</html>"""

    # ── payment.html — Choose mobile money ──
    mm_cards = ""
    mm_map = {{
        "mpesa":  ("M-Pesa",       "#c8102e", "#fff", "📱"),
        "tigo":   ("Tigo Pesa",    "#f5a623", "#fff", "🟡"),
        "airtel": ("Airtel Money", "#e2001a", "#fff", "📡"),
        "halo":   ("Halopesa",     "#f7941d", "#fff", "💰"),
    }}
    for k, (lbl, bg, fg, icon) in mm_map.items():
        mm_cards += f"""
        <div class="mm-card" id="mm-{k}" onclick="selectMM('{k}','{lbl}')"
             style="background:{bg}">
          <div style="font-size:2.5rem">{icon}</div>
          <div class="mm-name">{lbl}</div>
        </div>"""

    payment_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>Payment — {name}</title>
<style>
  *{{box-sizing:border-box;margin:0;padding:0;font-family:'Segoe UI',sans-serif}}
  body{{background:#f5f5f5;min-height:100vh;display:flex;flex-direction:column;align-items:center;padding:30px 16px}}
  .logo-icon{{width:56px;height:56px;background:#1a237e;border-radius:50%;
    display:flex;align-items:center;justify-content:center;font-size:1.6rem;margin-bottom:8px}}
  h2{{color:#263238;font-size:1.4rem;font-weight:700;margin-bottom:6px}}
  .sub{{color:#607d8b;font-size:0.9rem;margin-bottom:24px}}
  .mm-grid{{display:grid;grid-template-columns:1fr 1fr;gap:14px;width:100%;max-width:440px;margin-bottom:24px}}
  .mm-card{{border-radius:14px;padding:22px 16px;cursor:pointer;transition:all .2s;
    display:flex;flex-direction:column;align-items:center;gap:8px;
    border:3px solid transparent;user-select:none}}
  .mm-card:hover{{transform:scale(1.04)}}
  .mm-card.selected{{border:3px solid #1a237e;transform:scale(1.05)}}
  .mm-name{{color:white;font-weight:800;font-size:1rem}}
  .phone-section{{width:100%;max-width:440px;background:white;border-radius:14px;
    padding:20px;margin-bottom:20px;box-shadow:0 2px 10px rgba(0,0,0,0.08);display:none}}
  .phone-section.show{{display:block}}
  .phone-label{{color:#1a237e;font-weight:700;font-size:1rem;margin-bottom:6px}}
  .mm-icon{{font-size:3rem;display:block;text-align:center;margin-bottom:8px}}
  .input{{width:100%;padding:14px;border:2px solid #e0e0e0;border-radius:8px;
    font-size:1.1rem;outline:none;transition:border .2s}}
  .input:focus{{border-color:#1565c0}}
  .paybill-box{{background:#fff8e1;border:1px solid #ffe082;border-radius:10px;
    padding:14px;margin-top:14px;font-size:0.9rem;color:#5d4037}}
  .paybill-box strong{{color:#e65100;font-size:1rem}}
  .actions{{width:100%;max-width:440px;display:flex;flex-direction:column;gap:10px}}
  .btn{{padding:15px;border:none;border-radius:10px;font-size:1rem;font-weight:700;
    cursor:pointer;transition:all .2s;text-decoration:none;text-align:center}}
  .btn-submit{{background:#1565c0;color:white}}
  .btn-submit:hover{{background:#0d47a1}}
  .btn-back{{background:#f9a825;color:#333}}
  .btn-wa{{background:#25d366;color:white}}
</style>
</head>
<body>
  <div class="logo-icon">📡</div>
  <h2>Select payment option</h2>
  <p class="sub" id="plan-display">Loading...</p>
  <div class="mm-grid">{mm_cards}</div>

  <div class="phone-section" id="phone-section">
    <div class="mm-icon" id="mm-icon-big">📱</div>
    <div class="phone-label" id="phone-label">Enter phone number</div>
    <input class="input" id="phone" type="tel" placeholder="07XXXXXXXX" maxlength="12">
    <div class="paybill-box">
      <strong>⚠ Before clicking Submit:</strong><br>
      Send payment to Paybill: <strong>{paybill}</strong><br>
      Account No: <strong>{admin_phone}</strong><br>
      Then click Submit below — your voucher will be issued.
    </div>
  </div>

  <div class="actions">
    <button class="btn btn-submit" id="submit-btn" onclick="submitPayment()" style="display:none">Submit →</button>
    <button class="btn btn-back" onclick="history.back()">← Previous</button>
    {'<a href="https://wa.me/'+whatsapp+'" class="btn btn-wa" target="_blank">💬 Customer Care</a>' if whatsapp else ''}
  </div>

<script>
const params = new URLSearchParams(window.location.search);
const plan = params.get('plan') || 'SIKU';
const plans = {json.dumps({{k: v for k, v in PLANS.items()}})};
const p = plans[plan];
document.getElementById('plan-display').textContent =
  plan + ' — {cur} ' + (p ? p.price.toLocaleString() : '') + ' (' + (p ? p.desc : '') + ')';

let selectedMM = null;
const icons = {{mpesa:'📱',tigo:'🟡',airtel:'📡',halo:'💰'}};
const labels = {{mpesa:'M-Pesa',tigo:'Tigo Pesa',airtel:'Airtel Money',halo:'Halopesa'}};

function selectMM(key, label){{
  selectedMM = {{key, label}};
  document.querySelectorAll('.mm-card').forEach(c=>c.classList.remove('selected'));
  document.getElementById('mm-'+key).classList.add('selected');
  document.getElementById('phone-section').classList.add('show');
  document.getElementById('mm-icon-big').textContent = icons[key]||'📱';
  document.getElementById('phone-label').textContent = label + ' — Enter phone number';
  document.getElementById('submit-btn').style.display='block';
}}

function submitPayment(){{
  const phone = document.getElementById('phone').value.trim();
  if(!phone || phone.length < 9){{ alert('Please enter a valid phone number.'); return; }}
  window.location.href = '/confirm?plan='+plan+'&method='+selectedMM.label+'&phone='+encodeURIComponent(phone);
}}
</script>
</body>
</html>"""

    # ── confirm.html — POST-payment confirmation, show voucher ──
    confirm_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>Voucher — {name}</title>
<style>
  *{{box-sizing:border-box;margin:0;padding:0;font-family:'Segoe UI',sans-serif}}
  body{{background:#f5f5f5;min-height:100vh;display:flex;flex-direction:column;
    align-items:center;justify-content:center;padding:24px}}
  .card{{background:white;border-radius:20px;padding:36px 28px;max-width:420px;width:100%;
    box-shadow:0 8px 30px rgba(0,0,0,0.12);text-align:center}}
  .check{{font-size:4rem;margin-bottom:12px}}
  h2{{color:#2e7d32;font-size:1.5rem;margin-bottom:6px}}
  .sub{{color:#607d8b;font-size:0.9rem;margin-bottom:28px}}
  .voucher-display{{background:#e8f5e9;border:2px dashed #43a047;border-radius:12px;
    padding:20px;margin-bottom:20px}}
  .voucher-code{{font-size:2rem;font-weight:900;color:#1b5e20;letter-spacing:3px;
    font-family:monospace}}
  .voucher-label{{color:#388e3c;font-size:0.85rem;margin-bottom:8px}}
  .info-table{{width:100%;border-collapse:collapse;margin-bottom:20px;text-align:left}}
  .info-table td{{padding:8px 4px;border-bottom:1px solid #f0f0f0;font-size:0.9rem}}
  .info-table td:first-child{{color:#607d8b;width:45%}}
  .info-table td:last-child{{font-weight:600;color:#263238}}
  .btn{{display:block;width:100%;padding:14px;border:none;border-radius:10px;
    font-size:1rem;font-weight:700;cursor:pointer;text-decoration:none;
    text-align:center;margin-bottom:10px;transition:all .2s}}
  .btn-connect{{background:#1565c0;color:white}}
  .btn-connect:hover{{background:#0d47a1}}
  .btn-wa{{background:#25d366;color:white}}
  .note{{background:#fff3e0;border-radius:8px;padding:12px;font-size:0.85rem;
    color:#e65100;margin-bottom:16px}}
</style>
</head>
<body>
<div class="card">
  <div class="check">✅</div>
  <h2>Payment Confirmed!</h2>
  <p class="sub">Your internet access voucher is ready</p>

  <div class="voucher-display">
    <div class="voucher-label">YOUR VOUCHER CODE</div>
    <div class="voucher-code" id="vcode">Loading...</div>
  </div>

  <div class="note">📌 Save this code! You'll need it to reconnect if disconnected.</div>

  <table class="info-table" id="info-table"></table>

  <button class="btn btn-connect" onclick="connect()">🌐 Connect to Internet</button>
  {'<a href="https://wa.me/'+whatsapp+'" class="btn btn-wa" target="_blank">💬 Customer Care</a>' if whatsapp else ''}
</div>
<script>
const params = new URLSearchParams(window.location.search);
const code = params.get('code');
const plan = params.get('plan');
const method = params.get('method');
const phone = params.get('phone');
const expires = params.get('expires');
const amount = params.get('amount');

document.getElementById('vcode').textContent = code || '---';

const rows = [
  ['Package', plan], ['Payment', method], ['Phone', phone],
  ['Amount', 'TZS ' + parseInt(amount||0).toLocaleString()],
  ['Expires', expires],
];
const tbl = document.getElementById('info-table');
rows.forEach(([k,v])=>{{
  const tr = document.createElement('tr');
  tr.innerHTML = '<td>'+k+'</td><td>'+v+'</td>';
  tbl.appendChild(tr);
}});

function connect(){{
  const inp = document.createElement('input');
  inp.type='hidden'; inp.name='code'; inp.value=code;
  window.location.href = '/?voucher='+encodeURIComponent(code);
}}
</script>
</body>
</html>"""

    # ── success.html — Internet access granted ──
    success_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>Connected — {name}</title>
<style>
  *{{box-sizing:border-box;margin:0;padding:0;font-family:'Segoe UI',sans-serif}}
  body{{background:linear-gradient(135deg,#1a237e,#1565c0);min-height:100vh;
    display:flex;align-items:center;justify-content:center;padding:20px}}
  .card{{background:white;border-radius:20px;padding:40px 30px;max-width:400px;width:100%;
    text-align:center;box-shadow:0 20px 60px rgba(0,0,0,0.3)}}
  .icon{{font-size:4rem;margin-bottom:16px}}
  h2{{color:#1565c0;font-size:1.6rem;font-weight:800;margin-bottom:8px}}
  .sub{{color:#607d8b;margin-bottom:24px;line-height:1.6}}
  .plan-badge{{display:inline-block;background:#e3f2fd;color:#1565c0;
    padding:6px 16px;border-radius:20px;font-weight:700;font-size:0.95rem;margin-bottom:20px}}
  .timer{{background:#f8f9fa;border-radius:12px;padding:16px;margin-bottom:20px}}
  .timer-label{{font-size:0.8rem;color:#90a4ae;margin-bottom:4px}}
  .timer-val{{font-size:1.8rem;font-weight:900;color:#1565c0;font-family:monospace}}
  .btn{{display:block;width:100%;padding:14px;border:none;border-radius:10px;
    font-size:1rem;font-weight:700;cursor:pointer;text-decoration:none;
    text-align:center;background:#2e7d32;color:white;transition:all .2s}}
</style>
</head>
<body>
<div class="card">
  <div class="icon">🌐</div>
  <h2>You're Connected!</h2>
  <p class="sub">You now have full internet access.<br>Enjoy streaming &amp; browsing!</p>
  <div class="plan-badge" id="plan-badge">Loading...</div>
  <div class="timer">
    <div class="timer-label">TIME REMAINING</div>
    <div class="timer-val" id="timer">--:--:--</div>
  </div>
  <a href="https://google.com" class="btn">🚀 Start Browsing</a>
</div>
<script>
const params = new URLSearchParams(window.location.search);
const code = params.get('code');
let expiresAt = null;

fetch('/session_info?code='+encodeURIComponent(code||''))
  .then(r=>r.json())
  .then(d=>{{
    document.getElementById('plan-badge').textContent = d.plan || 'Active';
    if(d.expires) expiresAt = new Date(d.expires);
    tick();
  }});

function tick(){{
  if(!expiresAt) return;
  const diff = expiresAt - new Date();
  if(diff <= 0){{ document.getElementById('timer').textContent='EXPIRED'; return; }}
  const h=Math.floor(diff/3600000), m=Math.floor((diff%3600000)/60000), s=Math.floor((diff%60000)/1000);
  document.getElementById('timer').textContent =
    String(h).padStart(2,'0')+':'+String(m).padStart(2,'0')+':'+String(s).padStart(2,'0');
  setTimeout(tick, 1000);
}}
</script>
</body>
</html>"""

    # Write all files
    files = {
        "index.html": index_html,
        "packages.html": packages_html,
        "payment.html": payment_html,
        "confirm.html": confirm_html,
        "success.html": success_html,
    }
    for fname, content in files.items():
        with open(os.path.join(PORTAL_DIR, fname), "w", encoding="utf-8") as f:
            f.write(content)


class PortalHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # suppress console spam

    def send_html(self, content, code=200):
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(content.encode("utf-8"))

    def send_json(self, data, code=200):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def redirect(self, url):
        self.send_response(302)
        self.send_header("Location", url)
        self.end_headers()

    def serve_file(self, fname):
        path = os.path.join(PORTAL_DIR, fname)
        if os.path.exists(path):
            with open(path, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(content)
        else:
            self.send_html("<h1>404 Not Found</h1>", 404)

    def do_GET(self):
        db = _db_ref
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)

        client_ip = self.client_address[0]

        # Check if this IP already has access — serve success page
        if path not in ("/redeem", "/session_info", "/confirm", "/success") :
            ok, v = db.check_ip_access(client_ip)
            if ok and path == "/":
                self.redirect(f"/success?code={v['code']}")
                return

        if path == "/":
            self.serve_file("index.html")
        elif path == "/packages":
            self.serve_file("packages.html")
        elif path == "/payment":
            self.serve_file("payment.html")
        elif path == "/confirm":
            # Server-side voucher generation
            plan   = params.get("plan",   ["SIKU"])[0]
            method = params.get("method", ["M-Pesa"])[0]
            phone  = params.get("phone",  [""])[0]
            if plan not in PLANS:
                self.redirect("/packages")
                return
            v = db.create_voucher(plan, method, phone)
            plan_info = PLANS[plan]
            exp = datetime.fromisoformat(v["expires"]).strftime("%d/%m/%Y %H:%M")
            # Serve the confirm page with voucher data embedded
            with open(os.path.join(PORTAL_DIR, "confirm.html"), encoding="utf-8") as f:
                html = f.read()
            # Pass data via URL to the JS
            redir = (f"/confirm_show?code={quote(v['code'])}"
                     f"&plan={quote(plan)}&method={quote(method)}"
                     f"&phone={quote(phone)}&expires={quote(exp)}"
                     f"&amount={plan_info['price']}")
            self.redirect(redir)

        elif path == "/confirm_show":
            self.serve_file("confirm.html")

        elif path == "/redeem":
            code = params.get("code", [""])[0].strip().upper()
            ok, result = db.redeem_voucher(code, client_ip)
            if ok:
                self.send_json({"success": True})
            else:
                self.send_json({"success": False, "message": result})

        elif path == "/success":
            self.serve_file("success.html")

        elif path == "/session_info":
            code = params.get("code", [""])[0].strip().upper()
            v = db.get_session_by_code(code) if hasattr(db, 'get_session_by_code') else db._data["vouchers"].get(code)
            if v:
                self.send_json({"plan": v.get("plan",""), "expires": v.get("expires","")})
            else:
                self.send_json({"plan": "Unknown", "expires": ""})
        else:
            self.redirect("/")


def start_portal_server(db: DataStore):
    global _db_ref
    _db_ref = db
    build_portal_html(db)
    server = HTTPServer(("0.0.0.0", PORTAL_PORT), PortalHandler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server


# ══════════════════════════════════════════════════════════════
#  HOTSPOT MANAGER
# ══════════════════════════════════════════════════════════════

class HotspotManager:
    def __init__(self):
        self.running = False
        self.ssid = "Chanua Internet"
        self.password = "chanua2024"

    def set_credentials(self, ssid, password):
        self.ssid = ssid
        self.password = password

    def start(self):
        try:
            r1 = subprocess.run(
                ["netsh", "wlan", "set", "hostednetwork",
                 "mode=allow", f"ssid={self.ssid}", f"key={self.password}"],
                capture_output=True, text=True)
            if r1.returncode != 0:
                return False, r1.stderr.strip() or "Setup failed."
            r2 = subprocess.run(["netsh", "wlan", "start", "hostednetwork"],
                                capture_output=True, text=True)
            if "started" in r2.stdout.lower() or r2.returncode == 0:
                self.running = True
                return True, "Hotspot started."
            return False, r2.stderr.strip() or r2.stdout.strip() or "Failed."
        except Exception as e:
            return False, str(e)

    def stop(self):
        try:
            subprocess.run(["netsh", "wlan", "stop", "hostednetwork"],
                           capture_output=True, text=True)
            self.running = False
            return True, "Stopped."
        except Exception as e:
            return False, str(e)

    def get_client_count(self):
        try:
            r = subprocess.run(["netsh", "wlan", "show", "hostednetwork"],
                               capture_output=True, text=True)
            m = re.search(r"Number of clients\s*:\s*(\d+)", r.stdout, re.IGNORECASE)
            is_running = "started" in r.stdout.lower()
            if not is_running:
                self.running = False
            return int(m.group(1)) if m else 0
        except:
            return 0

    def get_arp_clients(self):
        try:
            r = subprocess.run(["arp", "-a"], capture_output=True, text=True)
            clients = []
            for line in r.stdout.splitlines():
                m = re.match(r"\s+([\d.]+)\s+([\w-]+)\s+(\w+)", line)
                if m:
                    ip, mac, kind = m.groups()
                    if kind.lower() == "dynamic":
                        clients.append({"ip": ip, "mac": mac})
            return clients
        except:
            return []


# ══════════════════════════════════════════════════════════════
#  STYLED WIDGET HELPERS
# ══════════════════════════════════════════════════════════════

def lbl(parent, text, size=10, bold=False, color=TEXT, bg=BG, **kw):
    w = "bold" if bold else "normal"
    return tk.Label(parent, text=text, font=("Segoe UI", size, w),
                    bg=bg, fg=color, **kw)

def entry(parent, var=None, width=24, show=None):
    kw = dict(textvariable=var, width=width, bg=BG3, fg=WHITE,
              insertbackground=WHITE, relief="flat",
              font=("Segoe UI", 10), bd=8)
    if show:
        kw["show"] = show
    return tk.Entry(parent, **kw)

def btn(parent, text, color=ACCENT, fg=BG, cmd=None, size=10, px=12, py=8):
    return tk.Button(parent, text=text,
                     font=("Segoe UI", size, "bold"),
                     bg=color, fg=fg, activebackground=color,
                     relief="flat", bd=0, padx=px, pady=py,
                     cursor="hand2", command=cmd)

def sep(parent):
    return tk.Frame(parent, bg=BORDER, height=1)

def card(parent, **kw):
    return tk.Frame(parent, bg=BG2, **kw)


# ══════════════════════════════════════════════════════════════
#  SELL VOUCHER DIALOG  (admin manually sells)
# ══════════════════════════════════════════════════════════════

class SellVoucherDialog(tk.Toplevel):
    def __init__(self, parent, db, on_done):
        super().__init__(parent)
        self.db = db
        self.on_done = on_done
        self.plan_var   = tk.StringVar(value="SIKU")
        self.method_var = tk.StringVar(value="M-Pesa")
        self.phone_var  = tk.StringVar()
        self.name_var   = tk.StringVar()

        self.title("➕ Sell Voucher")
        self.geometry("460x560")
        self.resizable(True, True)
        self.configure(bg=BG)
        self.grab_set()
        self.transient(parent)
        self._build()

    def _build(self):
        # Header
        hdr = tk.Frame(self, bg=BG2, pady=16)
        hdr.pack(fill="x")
        lbl(hdr, "➕ Sell Internet Access", 16, bold=True, color=ACCENT, bg=BG2).pack()
        s = self.db.get_settings()
        lbl(hdr, s.get("business_name","Chanua Internet"), 9, color=MUTED, bg=BG2).pack()

        body = tk.Frame(self, bg=BG, padx=20, pady=12)
        body.pack(fill="both", expand=True)

        # Name & phone
        for label, var, ph in [("Customer Name (optional)", self.name_var, "e.g. John Doe"),
                                ("Phone Number", self.phone_var, "e.g. 0712345678")]:
            lbl(body, label, 9, color=MUTED, bg=BG).pack(anchor="w", pady=(8,2))
            e = entry(body, var=var, width=45)
            e.pack(fill="x")

        # Plan selection
        lbl(body, "Package", 9, color=MUTED, bg=BG).pack(anchor="w", pady=(12,4))
        cur = self.db.get_settings().get("currency","TZS")
        self.plan_btns = {}
        pf = tk.Frame(body, bg=BG); pf.pack(fill="x")
        for key, plan in PLANS.items():
            b = tk.Button(pf, text=f"{key}\n{plan['price']:,} {cur}\n({plan['label']})",
                          font=("Segoe UI", 9, "bold"),
                          bg=plan["color"], fg=WHITE, activebackground=plan["color"],
                          relief="flat", bd=0, padx=6, pady=8, cursor="hand2",
                          command=lambda k=key: self._sel_plan(k))
            b.pack(side="left", expand=True, fill="x", padx=3)
            self.plan_btns[key] = b
        self._sel_plan("SIKU")

        # Mobile money
        lbl(body, "Payment Method", 9, color=MUTED, bg=BG).pack(anchor="w", pady=(12,4))
        self.mm_btns = {}
        mf = tk.Frame(body, bg=BG); mf.pack(fill="x")
        for name, info in MOBILE_MONEY.items():
            b = tk.Button(mf, text=name, font=("Segoe UI", 9, "bold"),
                          bg=BG3, fg=TEXT, activebackground=info["color"],
                          relief="flat", bd=0, padx=6, pady=7, cursor="hand2",
                          command=lambda n=name, c=info["color"]: self._sel_mm(n, c))
            b.pack(side="left", expand=True, fill="x", padx=2)
            self.mm_btns[name] = (b, info["color"])
        self._sel_mm("M-Pesa", MOBILE_MONEY["M-Pesa"]["color"])

        # Summary
        self.summary = lbl(body, "", 11, bold=True, color=GREEN, bg=BG)
        self.summary.pack(pady=(14,0))
        self._upd_summary()

        # Buttons
        btn(body, "🎫  GENERATE VOUCHER", color=GREEN, fg=BG, size=12, px=14, py=12,
            cmd=self._generate).pack(fill="x", pady=(12,4))
        btn(body, "✕  Cancel", color=BG3, fg=MUTED, size=9, py=7,
            cmd=self.destroy).pack(fill="x")

    def _sel_plan(self, key):
        self.plan_var.set(key)
        for k, b in self.plan_btns.items():
            b.config(relief="sunken" if k == key else "flat",
                     bd=3 if k==key else 0)
        self._upd_summary()

    def _sel_mm(self, name, color):
        self.method_var.set(name)
        for n, (b, c) in self.mm_btns.items():
            b.config(bg=c if n==name else BG3, fg=WHITE if n==name else TEXT)
        self._upd_summary()

    def _upd_summary(self):
        plan = self.plan_var.get()
        info = PLANS.get(plan, {})
        cur  = self.db.get_settings().get("currency","TZS")
        self.summary.config(
            text=f"{plan} ({info.get('label','')})  •  {info.get('price',0):,} {cur}  via  {self.method_var.get()}"
        )

    def _generate(self):
        phone = self.phone_var.get().strip()
        name  = self.name_var.get().strip()
        plan  = self.plan_var.get()
        meth  = self.method_var.get()
        if phone and len(phone) < 9:
            messagebox.showwarning("Input", "Phone number seems too short.", parent=self)
            return
        v = self.db.create_voucher(plan, meth, phone, name)
        self.destroy()
        self.on_done(v)


# ══════════════════════════════════════════════════════════════
#  VOUCHER RECEIPT DIALOG
# ══════════════════════════════════════════════════════════════

class VoucherReceipt(tk.Toplevel):
    def __init__(self, parent, v, db):
        super().__init__(parent)
        self.title("🎫 Voucher Receipt")
        self.geometry("400x480")
        self.resizable(True, True)
        self.configure(bg=BG)
        self.grab_set()
        self.transient(parent)
        self._build(v, db)

    def _build(self, v, db):
        cur = db.get_settings().get("currency","TZS")
        name = db.get_settings().get("business_name","Chanua Internet")

        tk.Frame(self, bg=GREEN, height=5).pack(fill="x")
        hdr = tk.Frame(self, bg=BG, pady=18)
        hdr.pack(fill="x")
        lbl(hdr, "✅ Voucher Generated!", 16, bold=True, color=GREEN, bg=BG).pack()
        lbl(hdr, name, 9, color=MUTED, bg=BG).pack()

        # Voucher code big display
        vc = tk.Frame(self, bg=BG2, pady=16, padx=16)
        vc.pack(fill="x", padx=20, pady=8)
        lbl(vc, "VOUCHER CODE", 8, color=MUTED, bg=BG2).pack()
        lbl(vc, v["code"], 22, bold=True, color=YELLOW, bg=BG2,
            font=("Consolas", 22, "bold")).pack(pady=4)
        lbl(vc, "Customer enters this on the portal to get internet", 8,
            color=MUTED, bg=BG2).pack()

        # Details
        body = tk.Frame(self, bg=BG, padx=20)
        body.pack(fill="both", expand=True)
        plan_info = PLANS.get(v["plan"], {})
        rows = [
            ("Plan",    f"{v['plan']} — {plan_info.get('label','')}"),
            ("Amount",  f"{v['amount']:,} {cur}"),
            ("Payment", v.get("method","-")),
            ("Phone",   v.get("phone","-") or "-"),
            ("Name",    v.get("name","-") or "-"),
            ("Expires", fmt_dt(v["expires"])),
        ]
        for label, val in rows:
            r = tk.Frame(body, bg=BG); r.pack(fill="x", pady=3)
            lbl(r, f"{label}:", 9, color=MUTED, bg=BG, width=9, anchor="w").pack(side="left")
            lbl(r, val, 10, bold=True, color=TEXT, bg=BG).pack(side="left")

        btn(body, "   Close   ", color=ACCENT, fg=BG, px=14, py=9,
            cmd=self.destroy).pack(pady=14)


# ══════════════════════════════════════════════════════════════
#  SETTINGS DIALOG
# ══════════════════════════════════════════════════════════════

class SettingsDialog(tk.Toplevel):
    def __init__(self, parent, db, on_save):
        super().__init__(parent)
        self.db = db; self.on_save = on_save
        self.title("⚙ Settings")
        self.geometry("480x500")
        self.resizable(True, True)
        self.configure(bg=BG)
        self.grab_set(); self.transient(parent)
        self._build()

    def _build(self):
        s = self.db.get_settings()
        body = tk.Frame(self, bg=BG, padx=24, pady=20)
        body.pack(fill="both", expand=True)
        lbl(body, "⚙ Business & Hotspot Settings", 14, bold=True, color=ACCENT, bg=BG).pack(anchor="w", pady=(0,16))

        fields = [
            ("Business / Network Name",    "business_name"),
            ("Wi-Fi SSID (hotspot name)",  "ssid"),
            ("Wi-Fi Password",             "wifi_password"),
            ("Paybill / Till Number",      "paybill"),
            ("Admin Phone (account no.)",  "admin_phone"),
            ("WhatsApp Number (with code)","whatsapp"),
            ("Currency",                   "currency"),
            ("Tagline",                    "tagline"),
        ]
        self.vars = {}
        for label, key in fields:
            lbl(body, label, 9, color=MUTED, bg=BG).pack(anchor="w", pady=(6,1))
            var = tk.StringVar(value=s.get(key,""))
            entry(body, var=var, width=50).pack(fill="x")
            self.vars[key] = var

        btn(body, "💾  Save Settings", color=GREEN, fg=BG, size=11, px=14, py=11,
            cmd=self._save).pack(fill="x", pady=(18,0))

    def _save(self):
        new_s = {k: v.get().strip() for k, v in self.vars.items()}
        self.db.save_settings(new_s)
        self.on_save()
        messagebox.showinfo("Saved", "Settings saved! Restart hotspot for SSID changes.", parent=self)
        self.destroy()


# ══════════════════════════════════════════════════════════════
#  MAIN ADMIN APP
# ══════════════════════════════════════════════════════════════

class AdminApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.db      = DataStore()
        self.hotspot = HotspotManager()
        self.portal  = None
        self.start_t = None
        self.monitoring = False

        s = self.db.get_settings()
        self.hotspot.set_credentials(s.get("ssid","Chanua Internet"),
                                     s.get("wifi_password","chanua2024"))

        self.title("📡 Chanua Internet — Admin Dashboard")
        self.geometry("820x680")
        self.minsize(700, 550)
        self.configure(bg=BG)

        self._build_ui()
        self._start_monitor()
        # Start portal server
        try:
            self.portal = start_portal_server(self.db)
            self._log("✓ Captive portal server started on port 8080")
        except Exception as e:
            self._log(f"⚠ Portal server error: {e}")

    # ── Layout ────────────────────────────────────────────────

    def _build_ui(self):
        # Top bar
        topbar = tk.Frame(self, bg="#080d18", pady=10)
        topbar.pack(fill="x")
        lbl(topbar, "📡  Chanua Internet", 16, bold=True, color=ACCENT, bg="#080d18").pack(side="left", padx=18)
        self.ip_lbl = lbl(topbar, f"Portal: http://{get_local_ip()}:{PORTAL_PORT}",
                          9, color=MUTED, bg="#080d18")
        self.ip_lbl.pack(side="left", padx=10)
        btn(topbar, "🌐 Open Portal", color=BG3, fg=TEXT, px=10, py=5,
            cmd=lambda: webbrowser.open(f"http://{get_local_ip()}:{PORTAL_PORT}")).pack(side="right", padx=6)
        btn(topbar, "⚙ Settings", color=BG3, fg=TEXT, px=10, py=5,
            cmd=self._open_settings).pack(side="right", padx=2)

        if not is_admin():
            w = tk.Frame(self, bg="#3d1500", pady=5)
            w.pack(fill="x")
            lbl(w, "⚠  Run as Administrator for full hotspot control", 9,
                bold=True, color="#ffaa33", bg="#3d1500").pack()

        # Notebook
        style = ttk.Style()
        style.theme_use("default")
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=BG3, foreground=MUTED,
                        font=("Segoe UI", 10, "bold"), padding=[16, 8])
        style.map("TNotebook.Tab",
                  background=[("selected", ACCENT)],
                  foreground=[("selected", BG)])

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True)

        tabs = {
            "tab_hotspot":  "  🔥 Hotspot  ",
            "tab_vouchers": "  🎫 Vouchers  ",
            "tab_sessions": "  👥 Active Sessions  ",
            "tab_revenue":  "  💰 Revenue  ",
        }
        for attr, label in tabs.items():
            f = tk.Frame(nb, bg=BG)
            setattr(self, attr, f)
            nb.add(f, text=label)

        self._build_hotspot_tab()
        self._build_vouchers_tab()
        self._build_sessions_tab()
        self._build_revenue_tab()

    # ── Hotspot Tab ───────────────────────────────────────────

    def _build_hotspot_tab(self):
        p = self.tab_hotspot

        # Two-column layout
        left  = tk.Frame(p, bg=BG); left.pack(side="left", fill="both", expand=True, padx=(14,6), pady=14)
        right = tk.Frame(p, bg=BG); right.pack(side="left", fill="both", expand=True, padx=(6,14), pady=14)

        # ── Left: settings + controls ──
        cf = tk.LabelFrame(left, text=" Wi-Fi Credentials ", font=("Segoe UI", 10, "bold"),
                           bg=BG, fg=ACCENT, bd=1, relief="groove", padx=14, pady=12)
        cf.pack(fill="x", pady=(0,10))

        for label, attr, show in [
            ("Network Name (SSID)", "ssid_var", None),
            ("Password",            "pass_var", "●"),
        ]:
            lbl(cf, label, 9, color=MUTED, bg=BG).pack(anchor="w", pady=(4,1))
            s = self.db.get_settings()
            var = tk.StringVar(value=s.get("ssid" if "SSID" in label else "wifi_password",""))
            setattr(self, attr, var)
            row = tk.Frame(cf, bg=BG); row.pack(fill="x", pady=(0,2))
            e = entry(row, var=var, width=26, show=show)
            e.pack(side="left", fill="x", expand=True)
            if show:
                self.pass_entry = e
                sv = tk.BooleanVar()
                tk.Checkbutton(row, text="Show", variable=sv, bg=BG, fg=MUTED,
                               activebackground=BG, selectcolor=BG,
                               font=("Segoe UI", 9),
                               command=lambda v=sv, en=e: en.config(show="" if v.get() else "●")
                               ).pack(side="left", padx=6)

        bf = tk.Frame(left, bg=BG); bf.pack(fill="x", pady=6)
        self.start_btn = btn(bf, "▶  START HOTSPOT", color="#1a7a3a", fg=WHITE,
                             size=11, px=10, py=11, cmd=self._start_hotspot)
        self.start_btn.pack(side="left", expand=True, fill="x", padx=(0,5))
        self.stop_btn = btn(bf, "⏹  STOP", color=RED, fg=WHITE,
                            size=11, px=10, py=11, cmd=self._stop_hotspot)
        self.stop_btn.config(state="disabled")
        self.stop_btn.pack(side="left", expand=True, fill="x")

        # Status
        sf = tk.LabelFrame(left, text=" Status ", font=("Segoe UI", 10, "bold"),
                           bg=BG, fg=ACCENT, bd=1, relief="groove", padx=14, pady=10)
        sf.pack(fill="x", pady=(0,10))
        sr = tk.Frame(sf, bg=BG); sr.pack(fill="x")
        self.status_dot   = lbl(sr, "●", 20, color="#333", bg=BG)
        self.status_dot.pack(side="left")
        self.status_lbl   = lbl(sr, "Stopped", 14, bold=True, color=RED, bg=BG)
        self.status_lbl.pack(side="left", padx=8)
        self.clients_lbl  = lbl(sf, "Connected clients: 0", 9, color=MUTED, bg=BG)
        self.clients_lbl.pack(anchor="w")
        self.uptime_lbl   = lbl(sf, "Uptime: --", 9, color=MUTED, bg=BG)
        self.uptime_lbl.pack(anchor="w")

        # Portal info
        pf2 = tk.LabelFrame(left, text=" Captive Portal ", font=("Segoe UI", 10, "bold"),
                            bg=BG, fg=ACCENT, bd=1, relief="groove", padx=14, pady=10)
        pf2.pack(fill="x", pady=(0,10))
        ip = get_local_ip()
        lbl(pf2, f"Portal URL: http://{ip}:{PORTAL_PORT}", 9, color=GREEN, bg=BG).pack(anchor="w")
        lbl(pf2, "Customers are redirected here when they connect.", 8, color=MUTED, bg=BG).pack(anchor="w", pady=(2,4))
        btn(pf2, "🌐 Open in Browser", color=ACCENT, fg=BG, px=10, py=6,
            cmd=lambda: webbrowser.open(f"http://{ip}:{PORTAL_PORT}")).pack(anchor="w")

        # Log
        lf = tk.LabelFrame(left, text=" Log ", font=("Segoe UI", 10, "bold"),
                           bg=BG, fg=ACCENT, bd=1, relief="groove", padx=8, pady=4)
        lf.pack(fill="both", expand=True, pady=(0,0))
        self.log_text = tk.Text(lf, bg="#0a0f1a", fg=GREEN, font=("Consolas", 8),
                                relief="flat", state="disabled")
        sb = ttk.Scrollbar(lf, command=self.log_text.yview)
        self.log_text.config(yscrollcommand=sb.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        # ── Right: connected devices ──
        df = tk.LabelFrame(right, text=" Connected Devices ", font=("Segoe UI", 10, "bold"),
                           bg=BG, fg=ACCENT, bd=1, relief="groove", padx=8, pady=8)
        df.pack(fill="both", expand=True)

        cols = ("IP Address", "MAC Address", "Access")
        self.dev_tree = ttk.Treeview(df, columns=cols, show="headings")
        self._style_tree()
        for col, w in zip(cols, [160, 160, 80]):
            self.dev_tree.heading(col, text=col)
            self.dev_tree.column(col, anchor="center", width=w)
        dsb = ttk.Scrollbar(df, command=self.dev_tree.yview)
        self.dev_tree.config(yscrollcommand=dsb.set)
        self.dev_tree.pack(side="left", fill="both", expand=True)
        dsb.pack(side="right", fill="y")

    # ── Vouchers Tab ──────────────────────────────────────────

    def _build_vouchers_tab(self):
        p = self.tab_vouchers

        bar = tk.Frame(p, bg=BG); bar.pack(fill="x", padx=14, pady=10)
        lbl(bar, "🎫 Voucher Management", 14, bold=True, color=ACCENT, bg=BG).pack(side="left")
        btn(bar, "➕ Sell New Voucher", color=GREEN, fg=BG, px=12, py=7,
            cmd=self._sell_voucher).pack(side="right")
        btn(bar, "🔄 Refresh", color=BG3, fg=TEXT, px=10, py=7,
            cmd=self._refresh_vouchers).pack(side="right", padx=6)

        # Filter bar
        fb = tk.Frame(p, bg=BG2, padx=12, pady=8)
        fb.pack(fill="x", padx=14, pady=(0,8))
        lbl(fb, "Filter:", 9, color=MUTED, bg=BG2).pack(side="left", padx=(0,6))
        self.filter_var = tk.StringVar()
        fe = entry(fb, var=self.filter_var, width=20)
        fe.pack(side="left")
        self.filter_var.trace("w", lambda *a: self._refresh_vouchers())
        lbl(fb, "  Status:", 9, color=MUTED, bg=BG2).pack(side="left", padx=(12,6))
        self.status_filter = tk.StringVar(value="All")
        ttk.Combobox(fb, textvariable=self.status_filter, width=10,
                     values=["All","Active","Unused","Expired"],
                     state="readonly").pack(side="left")
        self.status_filter.trace("w", lambda *a: self._refresh_vouchers())

        cols = ("Code", "Plan", "Amount", "Method", "Phone", "Status", "Expires")
        self.voucher_tree = ttk.Treeview(p, columns=cols, show="headings")
        self._style_tree()
        widths = [130, 70, 90, 100, 110, 80, 130]
        for col, w in zip(cols, widths):
            self.voucher_tree.heading(col, text=col)
            self.voucher_tree.column(col, anchor="center", width=w)

        vsb = ttk.Scrollbar(p, orient="vertical", command=self.voucher_tree.yview)
        self.voucher_tree.config(yscrollcommand=vsb.set)
        self.voucher_tree.pack(side="left", fill="both", expand=True, padx=(14,0), pady=(0,14))
        vsb.pack(side="right", fill="y", padx=(0,14), pady=(0,14))

        # Right-click
        self.vcx = tk.Menu(self, tearoff=0, bg=BG2, fg=TEXT)
        self.vcx.add_command(label="🚫 Expire Voucher", command=self._expire_voucher)
        self.vcx.add_command(label="👁 View Details",   command=self._view_voucher)
        self.voucher_tree.bind("<Button-3>", lambda e: self._ctx(e, self.voucher_tree, self.vcx))

        self._refresh_vouchers()

    # ── Sessions Tab ──────────────────────────────────────────

    def _build_sessions_tab(self):
        p = self.tab_sessions

        bar = tk.Frame(p, bg=BG); bar.pack(fill="x", padx=14, pady=10)
        lbl(bar, "👥 Currently Active Sessions", 14, bold=True, color=ACCENT, bg=BG).pack(side="left")
        btn(bar, "🔄 Refresh", color=BG3, fg=TEXT, px=10, py=7,
            cmd=self._refresh_sessions).pack(side="right")

        cols = ("Code", "Plan", "Phone", "Method", "IP Address", "Time Left", "Expires")
        self.sess_tree = ttk.Treeview(p, columns=cols, show="headings")
        self._style_tree()
        widths = [130, 70, 110, 100, 120, 90, 130]
        for col, w in zip(cols, widths):
            self.sess_tree.heading(col, text=col)
            self.sess_tree.column(col, anchor="center", width=w)

        ssb = ttk.Scrollbar(p, orient="vertical", command=self.sess_tree.yview)
        self.sess_tree.config(yscrollcommand=ssb.set)
        self.sess_tree.pack(side="left", fill="both", expand=True, padx=(14,0), pady=(0,14))
        ssb.pack(side="right", fill="y", padx=(0,14), pady=(0,14))

        scx = tk.Menu(self, tearoff=0, bg=BG2, fg=TEXT)
        scx.add_command(label="🚫 Disconnect / Expire", command=self._expire_session)
        self.sess_tree.bind("<Button-3>", lambda e: self._ctx(e, self.sess_tree, scx))

        self._refresh_sessions()

    # ── Revenue Tab ───────────────────────────────────────────

    def _build_revenue_tab(self):
        p = self.tab_revenue

        # Summary cards
        self.rev_total_var = tk.StringVar(value="0")
        self.rev_today_var = tk.StringVar(value="0")
        self.rev_count_var = tk.StringVar(value="0")
        self.rev_active_var = tk.StringVar(value="0")

        cr = tk.Frame(p, bg=BG); cr.pack(fill="x", padx=14, pady=(14,8))
        for title, var, color in [
            ("Total Revenue",       self.rev_total_var, GREEN),
            ("Today's Revenue",     self.rev_today_var, ACCENT),
            ("Total Transactions",  self.rev_count_var, YELLOW),
            ("Active Sessions",     self.rev_active_var, ORANGE),
        ]:
            c = tk.Frame(cr, bg=BG2, padx=14, pady=14)
            c.pack(side="left", expand=True, fill="both", padx=4)
            lbl(c, title, 8, color=MUTED, bg=BG2).pack()
            tk.Label(c, textvariable=var, font=("Segoe UI", 16, "bold"),
                     bg=BG2, fg=color).pack()

        sep(p).pack(fill="x", padx=14, pady=6)

        bar = tk.Frame(p, bg=BG); bar.pack(fill="x", padx=14, pady=(0,6))
        lbl(bar, "💰 Transaction History", 13, bold=True, color=ACCENT, bg=BG).pack(side="left")
        btn(bar, "🔄 Refresh", color=BG3, fg=TEXT, px=10, py=6,
            cmd=self._refresh_revenue).pack(side="right")

        cols = ("Date/Time", "Code", "Plan", "Method", "Phone", "Amount", "Status")
        self.rev_tree = ttk.Treeview(p, columns=cols, show="headings")
        self._style_tree()
        widths = [130, 130, 70, 100, 110, 100, 70]
        for col, w in zip(cols, widths):
            self.rev_tree.heading(col, text=col)
            self.rev_tree.column(col, anchor="center", width=w)

        rsb = ttk.Scrollbar(p, orient="vertical", command=self.rev_tree.yview)
        self.rev_tree.config(yscrollcommand=rsb.set)
        self.rev_tree.pack(side="left", fill="both", expand=True, padx=(14,0), pady=(0,14))
        rsb.pack(side="right", fill="y", padx=(0,14), pady=(0,14))

        self._refresh_revenue()

    # ── Style helper ──────────────────────────────────────────

    def _style_tree(self):
        style = ttk.Style()
        style.theme_use("default")
        style.configure("Treeview",
                        background=BG2, foreground=TEXT, rowheight=26,
                        fieldbackground=BG2, font=("Segoe UI", 9))
        style.configure("Treeview.Heading",
                        background=BG3, foreground=ACCENT,
                        font=("Segoe UI", 9, "bold"))
        style.map("Treeview", background=[("selected", "#003a6a")])

    # ── Log ───────────────────────────────────────────────────

    def _log(self, msg):
        ts = now().strftime("%H:%M:%S")
        self.log_text.config(state="normal")
        self.log_text.insert("end", f"[{ts}] {msg}\n")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    # ── Hotspot actions ───────────────────────────────────────

    def _start_hotspot(self):
        ssid = self.ssid_var.get().strip()
        pwd  = self.pass_var.get().strip()
        if not ssid:
            messagebox.showwarning("Error", "SSID cannot be empty."); return
        if len(pwd) < 8:
            messagebox.showwarning("Error", "Password must be ≥ 8 characters."); return
        self.hotspot.set_credentials(ssid, pwd)
        # Also update saved settings
        s = self.db.get_settings()
        s["ssid"] = ssid; s["wifi_password"] = pwd
        self.db.save_settings(s)
        self._log(f"Starting hotspot '{ssid}'...")
        self.start_btn.config(state="disabled", text="Starting...")
        def run():
            ok, msg = self.hotspot.start()
            self.after(0, lambda: self._on_start(ok, msg))
        threading.Thread(target=run, daemon=True).start()

    def _on_start(self, ok, msg):
        if ok:
            self._log("✓ Hotspot is now running!")
            self.status_dot.config(fg=GREEN)
            self.status_lbl.config(text="Running", fg=GREEN)
            self.start_btn.config(state="disabled")
            self.stop_btn.config(state="normal")
            self.start_t = time.time()
            # Rebuild portal with current settings
            build_portal_html(self.db)
        else:
            self._log(f"✗ Failed: {msg}")
            messagebox.showerror("Error",
                f"Could not start hotspot:\n{msg}\n\n"
                "Ensure you're running as Administrator and Wi-Fi adapter supports hosted networks.")
            self.start_btn.config(state="normal", text="▶  START HOTSPOT")

    def _stop_hotspot(self):
        self._log("Stopping hotspot...")
        self.stop_btn.config(state="disabled")
        def run():
            ok, msg = self.hotspot.stop()
            self.after(0, lambda: self._on_stop(ok, msg))
        threading.Thread(target=run, daemon=True).start()

    def _on_stop(self, ok, msg):
        self._log("✓ Hotspot stopped." if ok else f"✗ {msg}")
        self.status_dot.config(fg="#333")
        self.status_lbl.config(text="Stopped", fg=RED)
        self.start_btn.config(state="normal", text="▶  START HOTSPOT")
        self.stop_btn.config(state="disabled")
        self.uptime_lbl.config(text="Uptime: --")
        self.start_t = None
        for item in self.dev_tree.get_children():
            self.dev_tree.delete(item)

    # ── Voucher actions ───────────────────────────────────────

    def _sell_voucher(self):
        SellVoucherDialog(self, self.db, self._on_sold)

    def _on_sold(self, v):
        VoucherReceipt(self, v, self.db)
        self._refresh_vouchers()
        self._refresh_revenue()
        self._log(f"✓ Voucher {v['code']} created ({v['plan']} via {v['method']})")

    def _refresh_vouchers(self):
        for item in self.voucher_tree.get_children():
            self.voucher_tree.delete(item)
        query  = self.filter_var.get().lower() if hasattr(self,"filter_var") else ""
        status_f = self.status_filter.get() if hasattr(self,"status_filter") else "All"
        cur = self.db.get_settings().get("currency","TZS")
        for v in reversed(self.db.all_vouchers()):
            exp = datetime.fromisoformat(v["expires"])
            if v.get("active") and exp > now():
                status = "Active"
            elif v.get("used") and exp < now():
                status = "Expired"
            elif not v.get("used"):
                status = "Unused"
            else:
                status = "Expired"
            if status_f != "All" and status != status_f:
                continue
            if query and query not in (v.get("code","") + v.get("phone","") + v.get("plan","")).lower():
                continue
            self.voucher_tree.insert("", "end", iid=v["code"], values=(
                v["code"], v["plan"], f"{v['amount']:,} {cur}",
                v.get("method","-"), v.get("phone","-") or "-",
                status, fmt_dt(exp)
            ))

    def _expire_voucher(self):
        sel = self.voucher_tree.selection()
        if not sel: return
        code = sel[0]
        if messagebox.askyesno("Confirm", f"Expire voucher {code}?"):
            self.db.expire_voucher(code)
            self._refresh_vouchers()
            self._log(f"Voucher {code} expired.")

    def _view_voucher(self):
        sel = self.voucher_tree.selection()
        if not sel: return
        v = self.db._data["vouchers"].get(sel[0])
        if v:
            VoucherReceipt(self, v, self.db)

    # ── Sessions actions ──────────────────────────────────────

    def _refresh_sessions(self):
        for item in self.sess_tree.get_children():
            self.sess_tree.delete(item)
        for v in self.db.active_vouchers():
            exp  = datetime.fromisoformat(v["expires"])
            diff = exp - now()
            h    = int(diff.total_seconds()//3600)
            m    = int((diff.total_seconds()%3600)//60)
            self.sess_tree.insert("", "end", iid=v["code"], values=(
                v["code"], v["plan"],
                v.get("phone","-") or "-",
                v.get("method","-"),
                v.get("used_by_ip","-") or "-",
                f"{h}h {m}m",
                fmt_dt(exp)
            ))

    def _expire_session(self):
        sel = self.sess_tree.selection()
        if not sel: return
        code = sel[0]
        if messagebox.askyesno("Confirm", f"Disconnect session {code}?"):
            self.db.expire_voucher(code)
            self._refresh_sessions()
            self._log(f"Session {code} disconnected.")

    # ── Revenue actions ───────────────────────────────────────

    def _refresh_revenue(self):
        for item in self.rev_tree.get_children():
            self.rev_tree.delete(item)
        cur = self.db.get_settings().get("currency","TZS")
        for tx in reversed(self.db.all_transactions()):
            self.rev_tree.insert("", "end", values=(
                fmt_dt(tx["time"]), tx.get("code","-"),
                tx.get("plan","-"), tx.get("method","-"),
                tx.get("phone","-") or "-",
                f"{tx.get('amount',0):,} {cur}",
                tx.get("status","-")
            ))
        self.rev_total_var.set(f"{self.db.total_revenue():,} {cur}")
        self.rev_today_var.set(f"{self.db.today_revenue():,} {cur}")
        count = len([t for t in self.db.all_transactions() if t.get("status")=="PAID"])
        self.rev_count_var.set(str(count))
        self.rev_active_var.set(str(len(self.db.active_vouchers())))

    # ── Settings ──────────────────────────────────────────────

    def _open_settings(self):
        def on_save():
            s = self.db.get_settings()
            self.ssid_var.set(s.get("ssid",""))
            self.pass_var.set(s.get("wifi_password",""))
            self.hotspot.set_credentials(s.get("ssid",""), s.get("wifi_password",""))
            build_portal_html(self.db)
        SettingsDialog(self, self.db, on_save)

    # ── Context menu ──────────────────────────────────────────

    def _ctx(self, event, tree, menu):
        row = tree.identify_row(event.y)
        if row:
            tree.selection_set(row)
            menu.post(event.x_root, event.y_root)

    # ── Monitor loop ──────────────────────────────────────────

    def _start_monitor(self):
        self.monitoring = True
        self._monitor_loop()

    def _monitor_loop(self):
        if not self.monitoring:
            return
        if self.hotspot.running:
            if self.start_t:
                e = int(time.time() - self.start_t)
                self.uptime_lbl.config(
                    text=f"Uptime: {e//3600:02d}:{(e%3600)//60:02d}:{e%60:02d}")
            count = self.hotspot.get_client_count()
            self.clients_lbl.config(text=f"Connected clients: {count}")

            clients = self.hotspot.get_arp_clients()
            for item in self.dev_tree.get_children():
                self.dev_tree.delete(item)
            for c in clients:
                ok, _ = self.db.check_ip_access(c["ip"])
                access = "✓ Paid" if ok else "⛔ No access"
                self.dev_tree.insert("", "end",
                    values=(c["ip"], c["mac"], access))

        self.after(5000, self._monitor_loop)

    def on_close(self):
        self.monitoring = False
        if self.hotspot.running:
            if messagebox.askyesno("Exit", "Hotspot is running. Stop it before exiting?"):
                self.hotspot.stop()
        self.destroy()


# ══════════════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    if not is_admin():
        try:
            ctypes.windll.shell32.ShellExecuteW(
                None, "runas", sys.executable, " ".join(sys.argv), None, 1)
        except:
            pass
        sys.exit()

    app = AdminApp()
    app.protocol("WM_DELETE_WINDOW", app.on_close)
    app.mainloop()

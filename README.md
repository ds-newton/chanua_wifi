# 📡 Chanua Internet — Setup & Usage Guide

## What This System Does

Your PC becomes a **paid Wi-Fi hotspot** just like a real ISP:

1. Customer sees **"Chanua Internet"** Wi-Fi and connects (it's open — no password needed)
2. They try to browse but **get redirected to your portal page**
3. They choose a package (SIKU/WIKI/MWEZI), select mobile money, and pay
4. They receive a **voucher code** (e.g. `CHAN-A3F2-9KX1`)
5. They enter the voucher on the portal → **internet access granted for the paid duration**

---

## 📁 Files

```
chanua_internet/
├── admin_app.py        ← Run this (Admin Dashboard)
├── chanua_data.json    ← Auto-created: all vouchers & transactions
├── portal/             ← Auto-created: customer-facing web pages
│   ├── index.html      ← Welcome + voucher entry page
│   ├── packages.html   ← SIKU / WIKI / MWEZI plan selection
│   ├── payment.html    ← Mobile money selection + phone entry
│   ├── confirm.html    ← Shows generated voucher code
│   └── success.html    ← "You're connected!" page with countdown
└── README.md           ← This file
```

---

## 🚀 How to Run

### Step 1 — Requirements
- Windows 10 or 11
- Python 3.8+ installed
- No external libraries needed (uses only built-in Python)

### Step 2 — Run as Administrator
Right-click `admin_app.py` → **"Run with Python"**
OR open Command Prompt as Admin and run:
```
python admin_app.py
```
The app will auto-request Admin privileges.

### Step 3 — Configure Settings
Click **⚙ Settings** in the top bar and fill in:
- Business Name (shown on portal)
- Wi-Fi SSID: `Chanua Internet` (or your preferred name)
- Wi-Fi Password (for the hosted network config — customers don't need this)
- **Paybill / Till Number** (your M-Pesa / Tigo Pesa number)
- Admin Phone (used as account reference for payments)
- WhatsApp number (with country code, e.g. `255712345678`)
- Currency: `TZS`

### Step 4 — Start Hotspot
Go to **🔥 Hotspot tab** → click **▶ START HOTSPOT**

### Step 5 — Setup Internet Connection Sharing (ICS)
After hotspot starts, you need to share your fibre connection:
1. Press **Win + R** → type `ncpa.cpl` → Enter
2. Right-click your **Ethernet/Fibre** adapter → Properties
3. Go to **Sharing** tab
4. ✅ Check "Allow other network users to connect through this computer's Internet connection"
5. Select the **hosted network adapter** from the dropdown
6. Click OK

---

## 📦 Packages

| Package | Price  | Duration |
|---------|--------|----------|
| SIKU    | 1,000 TZS | 1 Day   |
| WIKI    | 5,000 TZS | 1 Week  |
| MWEZI   | 18,000 TZS | 1 Month |

You can modify prices in `admin_app.py` under the `PLANS` dictionary.

---

## 💳 Payment Flow

**Customer self-service (automatic):**
1. Connects to Wi-Fi → redirected to portal
2. Selects package → selects mobile money → enters phone
3. Portal shows Paybill number and instructs them to pay
4. They pay via their phone's M-Pesa/Tigo/Airtel app
5. They click Submit → voucher code is generated & shown
6. They enter the code on the home page → internet unlocked

**Admin manual sale:**
- Go to **🎫 Vouchers tab** → click **➕ Sell New Voucher**
- Enter customer details, select plan & payment method
- Click Generate → show/read the voucher code to the customer

---

## 🌐 Portal URL

After starting, the portal runs at:
```
http://192.168.137.1:8080
```
(The IP shown in the admin app top bar)

Customers are automatically redirected to this URL when they open any website.
> **Note:** For full automatic redirection (captive portal), you need to configure DNS/routing — see Advanced Setup below.

---

## ⚙ Advanced: Full Captive Portal Redirect

For customers to be *automatically redirected* when they open a browser:

**Option A — Router-based (best):**
- Set your hotspot gateway's DNS to point all HTTP to `192.168.137.1:8080`

**Option B — Windows Firewall (simpler):**
Run this in Admin Command Prompt after starting hotspot:
```cmd
netsh interface portproxy add v4tov4 listenport=80 listenaddress=192.168.137.1 connectport=8080 connectaddress=192.168.137.1
```
To remove:
```cmd
netsh interface portproxy delete v4tov4 listenport=80 listenaddress=192.168.137.1
```

---

## 📊 Admin Dashboard Tabs

| Tab | What it shows |
|-----|--------------|
| 🔥 Hotspot | Start/stop hotspot, see connected devices, live uptime |
| 🎫 Vouchers | All vouchers — filter by status, expire manually, view details |
| 👥 Active Sessions | Currently connected paid users with time remaining |
| 💰 Revenue | Total/today revenue, full transaction history |

---

## 🔧 Troubleshooting

**Hotspot won't start:**
- Ensure running as Administrator
- Check Device Manager → your Wi-Fi adapter → enable "Microsoft Wi-Fi Direct Virtual Adapter"
- Some adapters don't support hosted networks (check with: `netsh wlan show drivers | findstr "Hosted network"`)

**Portal not accessible:**
- Try: `http://192.168.137.1:8080` directly in browser
- Ensure Windows Firewall allows port 8080

**Customers can't get redirected automatically:**
- Use the portproxy command from Advanced Setup above

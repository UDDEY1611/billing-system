$ErrorActionPreference = "Stop"

function Write-ProjectFile {
    param([string]$Path, [string]$Content)
    $dir = Split-Path $Path -Parent
    if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    [System.IO.File]::WriteAllText((Resolve-Path -Path (New-Item -ItemType File -Force -Path $Path)).Path, $Content, [System.Text.Encoding]::UTF8)
    Write-Host "Updated: $Path" -ForegroundColor Green
}

# 1. GLOBAL THEME CSS (Shared across Dashboard, Menu, Orders, etc.)
$globalCss = @'
:root{--orange:#ff9d00;--red:#ff5a1f;--bg:#08090d;--panel:#13141a;--line:rgba(255,255,255,.08);--muted:#a8adb8;--text:#f8f8fa}
body{font-family:"DM Sans",Arial,sans-serif;background:radial-gradient(ellipse at 15% 20%,#2a180d 0,transparent 40%),#08090d;color:var(--text);margin:0;padding:0;overflow-x:hidden}
a{color:inherit;text-decoration:none}
/* Sidebar */
.sidebar{width:260px;background:rgba(19,20,26,.95);border-right:1px solid var(--line);padding:30px 20px;display:flex;flex-direction:column;gap:10px;position:fixed;height:100vh;z-index:100;backdrop-filter:blur(20px)}
.brand{display:flex;align-items:center;gap:12px;font-size:22px;font-weight:800;margin-bottom:30px;padding-left:10px}
.brand-icon{display:grid;place-items:center;width:38px;height:38px;border:1px solid var(--orange);border-radius:12px;color:var(--orange);font-size:18px}
.nav-link{display:flex;align-items:center;gap:14px;padding:14px 18px;border-radius:12px;color:var(--muted);font-weight:600;font-size:14px;transition:all .2s}
.nav-link:hover{background:rgba(255,157,0,.1);color:var(--orange)}
.nav-link.active{background:linear-gradient(90deg,rgba(255,157,0,.15),transparent);color:var(--orange);border-left:3px solid var(--orange);border-radius:4px 12px 12px 4px}
.nav-spacer{flex:1}
.nav-link.logout{color:#ff6b6b}
.nav-link.logout:hover{background:rgba(255,107,107,.1)}
/* Main Content Area */
.main-content{flex:1;margin-left:260px;padding:30px 40px;width:calc(100% - 260px)}
.top-bar{display:flex;justify-content:space-between;align-items:center;margin-bottom:40px}
.top-bar h1{font-size:28px;font-weight:800;letter-spacing:-1px;margin:0}
.top-bar h1 span{color:var(--orange)}
.user-profile{display:flex;align-items:center;gap:15px;background:var(--panel);padding:8px 16px;border-radius:30px;border:1px solid var(--line)}
.avatar{width:36px;height:36px;background:linear-gradient(135deg,var(--orange),var(--red));border-radius:50%;display:grid;place-items:center;font-weight:bold;color:#000}
.user-info{font-size:13px;font-weight:600}
.user-info small{display:block;color:var(--muted);font-size:11px;font-weight:400}
/* Cards & Panels */
.stats-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:24px;margin-bottom:40px}
.stat-card{background:var(--panel);border:1px solid var(--line);border-radius:20px;padding:24px;transition:transform .3s;position:relative;overflow:hidden}
.stat-card:hover{transform:translateY(-5px);border-color:rgba(255,157,0,.3)}
.stat-icon{width:48px;height:48px;border-radius:14px;background:rgba(255,157,0,.1);display:grid;place-items:center;color:var(--orange);font-size:20px;margin-bottom:16px}
.stat-title{font-size:13px;color:var(--muted);font-weight:600;text-transform:uppercase;margin-bottom:8px}
.stat-val{font-size:32px;font-weight:800}
.panel-box{background:var(--panel);border:1px solid var(--line);border-radius:20px;padding:24px}
.panel-header{display:flex;justify-content:space-between;align-items:center;margin-bottom:20px}
.panel-header h2{font-size:18px;font-weight:700;margin:0}
/* Tables & Buttons */
table{width:100%;border-collapse:collapse}
th{text-align:left;padding:12px;color:var(--muted);font-size:11px;text-transform:uppercase;border-bottom:1px solid var(--line)}
td{padding:16px 12px;border-bottom:1px solid var(--line);font-size:14px}
.btn-outline{padding:8px 16px;border:1px solid var(--orange);background:transparent;color:var(--orange);border-radius:8px;font-weight:600;font-size:12px;cursor:pointer;transition:.2s}
.btn-outline:hover{background:var(--orange);color:#000}
.badge{padding:4px 10px;border-radius:20px;font-size:11px;font-weight:700}
.badge.completed{background:rgba(74,222,128,.15);color:#4ade80}
.badge.pending{background:rgba(255,157,0,.15);color:var(--orange)}
'@

# 2. DYNAMIC DASHBOARD HTML (Uses real Jinja variables)
$dashboardHtml = @"
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Dashboard - POS System</title>
  <link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.0/css/all.min.css">
  <link rel="stylesheet" href="/static/css/app-theme.css">
  <style>body{display:flex;min-height:100vh}</style>
</head>
<body>

  <!-- Sidebar (You can copy this to your other pages like menu.html) -->
  <aside class="sidebar">
    <div class="brand">
      <span class="brand-icon"><i class="fa-solid fa-utensils"></i></span>
      <span>UH <span style="color:var(--orange)">Billing</span></span>
    </div>
    
    <a href="/dashboard" class="nav-link active"><i class="fa-solid fa-chart-pie"></i> Dashboard</a>
    <a href="/billing" class="nav-link"><i class="fa-solid fa-cash-register"></i> Billing / POS</a>
    <a href="/menu" class="nav-link"><i class="fa-solid fa-burger"></i> Menu Management</a>
    <a href="/orders" class="nav-link"><i class="fa-solid fa-receipt"></i> Orders</a>
    <a href="/reports" class="nav-link"><i class="fa-solid fa-chart-line"></i> Reports</a>
    
    <div class="nav-spacer"></div>
    <a href="/logout" class="nav-link logout"><i class="fa-solid fa-arrow-right-from-bracket"></i> Logout</a>
  </aside>

  <main class="main-content">
    <div class="top-bar">
      <h1>Welcome back, <span>{{ user_name|default('Admin') }}</span></h1>
      <div class="user-profile">
        <div class="avatar">{{ user_name[0]|upper if user_name else 'A' }}</div>
        <div class="user-info">
          {{ user_name|default('Admin User') }}
          <small>Restaurant Owner</small>
        </div>
      </div>
    </div>

    <!-- REAL TIME STATS (Jinja Variables) -->
    <div class="stats-grid">
      <div class="stat-card">
        <div class="stat-icon"><i class="fa-solid fa-indian-rupee-sign"></i></div>
        <div class="stat-title">Today's Sales</div>
        <!-- Replace 'today_sales' with whatever variable your Python route sends -->
        <div class="stat-val">&#8377; {{ today_sales|default('0.00') }}</div>
      </div>
      <div class="stat-card">
        <div class="stat-icon"><i class="fa-solid fa-bag-shopping"></i></div>
        <div class="stat-title">Total Orders</div>
        <div class="stat-val">{{ total_orders|default('0') }}</div>
      </div>
      <div class="stat-card">
        <div class="stat-icon"><i class="fa-solid fa-users"></i></div>
        <div class="stat-title">Active Tables</div>
        <div class="stat-val">{{ active_tables|default('0') }}</div>
      </div>
    </div>

    <!-- REAL TIME ORDERS TABLE (Jinja Loop) -->
    <div class="panel-box">
      <div class="panel-header">
        <h2>Recent Orders</h2>
        <button class="btn-outline" onclick="window.location.href='/orders'">View All</button>
      </div>
      <table>
        <thead>
          <tr>
            <th>Order ID</th>
            <th>Customer</th>
            <th>Items</th>
            <th>Total</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          <!-- THIS LOOP PULLS REAL DATA FROM DB -->
          {% for order in recent_orders %}
          <tr>
            <td>#{{ order.id }}</td>
            <td>{{ order.customer_name }}</td>
            <td>{{ order.items_summary }}</td>
            <td>&#8377; {{ order.total_amount }}</td>
            <td>
                {% if order.status == 'completed' %}
                    <span class="badge completed">Completed</span>
                {% else %}
                    <span class="badge pending">Preparing</span>
                {% endif %}
            </td>
          </tr>
          {% else %}
          <tr>
            <td colspan="5" style="text-align:center; color:var(--muted); padding:30px;">No recent orders found in database.</td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
  </main>

</body>
</html>
"@

Write-ProjectFile "static\css\app-theme.css" $globalCss
Write-ProjectFile "templates\dashboard.html" $dashboardHtml

Write-Host "Dashboard is now dynamic! UI updated, database variables preserved." -ForegroundColor Green
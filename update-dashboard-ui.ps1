$ErrorActionPreference = "Stop"

function Write-ProjectFile {
    param([string]$Path, [string]$Content)
    $dir = Split-Path $Path -Parent
    if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    Set-Content -Path $Path -Value $Content -Encoding UTF8
    Write-Host "Updated: $Path" -ForegroundColor Green
}

# --- 1. DASHBOARD CSS ---
$dashCss = @'
:root{--orange:#ff9d00;--gold:#ffd166;--red:#ff5a1f;--bg:#08090d;--panel:#13141a;--line:rgba(255,255,255,.08);--muted:#a8adb8;--text:#f8f8fa}
*{box-sizing:border-box;margin:0;padding:0}body{font-family:"DM Sans",Arial,sans-serif;background:radial-gradient(ellipse at 15% 20%,#2a180d 0,transparent 40%),#08090d;color:var(--text);display:flex;min-height:100vh;overflow-x:hidden}
a{color:inherit;text-decoration:none}

/* Sidebar */
.sidebar{width:260px;background:rgba(19,20,26,.95);border-right:1px solid var(--line);padding:30px 20px;display:flex;flex-direction:column;gap:10px;position:fixed;height:100vh;z-index:100;backdrop-filter:blur(20px)}
.brand{display:flex;align-items:center;gap:12px;font-size:22px;font-weight:800;margin-bottom:30px;padding-left:10px}
.brand-icon{display:grid;place-items:center;width:38px;height:38px;border:1px solid var(--orange);border-radius:12px;color:var(--orange);font-size:18px}
.nav-link{display:flex;align-items:center;gap:14px;padding:14px 18px;border-radius:12px;color:var(--muted);font-weight:600;font-size:14px;transition:all .2s}
.nav-link:hover{background:rgba(255,157,0,.1);color:var(--orange)}
.nav-link.active{background:linear-gradient(90deg,rgba(255,157,0,.15),transparent);color:var(--orange);border-left:3px solid var(--orange);border-radius:4px 12px 12px 4px}
.nav-link i{width:20px;text-align:center;font-size:16px}
.nav-spacer{flex:1}
.nav-link.logout{color:#ff6b6b}
.nav-link.logout:hover{background:rgba(255,107,107,.1);color:#ff6b6b}

/* Main Content */
.main-content{flex:1;margin-left:260px;padding:30px 40px;width:calc(100% - 260px)}
.top-bar{display:flex;justify-content:space-between;align-items:center;margin-bottom:40px}
.top-bar h1{font-size:28px;font-weight:800;letter-spacing:-1px}
.top-bar h1 span{color:var(--orange)}
.user-profile{display:flex;align-items:center;gap:15px;background:var(--panel);padding:8px 16px;border-radius:30px;border:1px solid var(--line)}
.avatar{width:36px;height:36px;background:linear-gradient(135deg,var(--orange),var(--red));border-radius:50%;display:grid;place-items:center;font-weight:bold;color:#000}
.user-info{font-size:13px;font-weight:600}
.user-info small{display:block;color:var(--muted);font-size:11px;font-weight:400}

/* Dashboard Stats */
.stats-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:24px;margin-bottom:40px}
.stat-card{background:var(--panel);border:1px solid var(--line);border-radius:20px;padding:24px;position:relative;overflow:hidden;transition:transform .3s,box-shadow .3s}
.stat-card:hover{transform:translateY(-5px);box-shadow:0 15px 30px rgba(0,0,0,.5);border-color:rgba(255,157,0,.3)}
.stat-card::before{content:'';position:absolute;top:-50%;left:-50%;width:100%;height:100%;background:radial-gradient(circle,rgba(255,157,0,.1),transparent 70%);opacity:0;transition:opacity .3s}
.stat-card:hover::before{opacity:1}
.stat-icon{width:48px;height:48px;border-radius:14px;background:rgba(255,157,0,.1);display:grid;place-items:center;color:var(--orange);font-size:20px;margin-bottom:16px}
.stat-title{font-size:13px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:.5px;margin-bottom:8px}
.stat-val{font-size:32px;font-weight:800}
.stat-val small{font-size:14px;color:#4ade80;font-weight:600;margin-left:10px}

/* Recent Orders Table */
.panel-box{background:var(--panel);border:1px solid var(--line);border-radius:20px;padding:24px}
.panel-header{display:flex;justify-content:space-between;align-items:center;margin-bottom:20px}
.panel-header h2{font-size:18px;font-weight:700}
.btn-outline{padding:8px 16px;border:1px solid var(--orange);background:transparent;color:var(--orange);border-radius:8px;font-weight:600;font-size:12px;cursor:pointer;transition:.2s}
.btn-outline:hover{background:var(--orange);color:#000}
table{width:100%;border-collapse:collapse}
th{text-align:left;padding:12px;color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:1px;border-bottom:1px solid var(--line)}
td{padding:16px 12px;border-bottom:1px solid var(--line);font-size:14px}
.badge{padding:4px 10px;border-radius:20px;font-size:11px;font-weight:700}
.badge.completed{background:rgba(74,222,128,.15);color:#4ade80}
.badge.pending{background:rgba(255,157,0,.15);color:var(--orange)}
'@

# --- 2. LOGOUT PAGE HTML (Matching UI) ---
$logoutHtml = @'
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
  <title>FoodiePOS | Signed Out</title>
  <link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.0/css/all.min.css">
  <style>
    :root{--orange:#ff9d00;--red:#ff5a1f}
    *{box-sizing:border-box;margin:0;padding:0}
    body{font-family:"DM Sans",Arial,sans-serif;background:radial-gradient(ellipse at 15% 20%,#38200d 0,transparent 36%),#08090d;color:#fff;min-height:100vh;display:flex;align-items:center;justify-content:center}
    .card{background:#13141a;border:1px solid rgba(255,178,40,.2);border-radius:28px;padding:50px 40px;text-align:center;max-width:420px;box-shadow:0 25px 80px rgba(0,0,0,.7);animation:pop .5s ease}
    @keyframes pop{from{opacity:0;transform:scale(.95)}to{opacity:1;transform:scale(1)}}
    .icon-box{width:80px;height:80px;background:rgba(255,157,0,.1);border-radius:50%;display:grid;place-items:center;margin:0 auto 20px;color:var(--orange);font-size:32px}
    h1{font-size:28px;font-weight:800;margin-bottom:10px}
    p{color:#a8adb8;font-size:15px;margin-bottom:30px;line-height:1.6}
    .btn{display:inline-block;background:linear-gradient(100deg,#ffc12e,#ff8b00 55%,#ff572e);color:#17100a;font-weight:800;font-size:15px;padding:16px 32px;border-radius:12px;text-decoration:none;transition:.2s;width:100%}
    .btn:hover{transform:translateY(-2px);box-shadow:0 10px 20px rgba(255,120,30,.4)}
  </style>
</head>
<body>
  <div class="card">
    <div class="icon-box"><i class="fa-solid fa-door-open"></i></div>
    <h1>Signed Out</h1>
    <p>You have successfully logged out of your FoodiePOS workspace. Your data is safe.</p>
    <a href="/login" class="btn">Return to Login</a>
  </div>
</body>
</html>
'@

# --- 3. DASHBOARD HTML ---
$dashboardHtml = @'
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
  <title>FoodiePOS | Dashboard</title>
  <link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.0/css/all.min.css">
  <link rel="stylesheet" href="/static/css/dashboard.css">
</head>
<body>

  <!-- Sidebar -->
  <aside class="sidebar">
    <div class="brand">
      <span class="brand-icon"><i class="fa-solid fa-utensils"></i></span>
      <span>Foodie<span style="color:var(--orange)">POS</span></span>
    </div>
    
    <a href="/dashboard" class="nav-link active"><i class="fa-solid fa-chart-pie"></i> Dashboard</a>
    <a href="/billing" class="nav-link"><i class="fa-solid fa-cash-register"></i> Billing / POS</a>
    <a href="/menu" class="nav-link"><i class="fa-solid fa-burger"></i> Menu Management</a>
    <a href="/orders" class="nav-link"><i class="fa-solid fa-receipt"></i> Orders</a>
    <a href="/reports" class="nav-link"><i class="fa-solid fa-chart-line"></i> Reports</a>
    
    <div class="nav-spacer"></div>
    
    <!-- Logout Button -->
    <a href="/logout" class="nav-link logout"><i class="fa-solid fa-arrow-right-from-bracket"></i> Logout</a>
  </aside>

  <!-- Main Content -->
  <main class="main-content">
    <div class="top-bar">
      <h1>Welcome back, <span>Admin</span></h1>
      <div class="user-profile">
        <div class="avatar">A</div>
        <div class="user-info">
          Admin User
          <small>Restaurant Owner</small>
        </div>
      </div>
    </div>

    <!-- Stats Grid -->
    <div class="stats-grid">
      <div class="stat-card">
        <div class="stat-icon"><i class="fa-solid fa-indian-rupee-sign"></i></div>
        <div class="stat-title">Today's Sales</div>
        <div class="stat-val">₹ 24,500 <small><i class="fa-solid fa-arrow-up"></i> 12%</small></div>
      </div>
      <div class="stat-card">
        <div class="stat-icon"><i class="fa-solid fa-bag-shopping"></i></div>
        <div class="stat-title">Total Orders</div>
        <div class="stat-val">142 <small><i class="fa-solid fa-arrow-up"></i> 8%</small></div>
      </div>
      <div class="stat-card">
        <div class="stat-icon"><i class="fa-solid fa-users"></i></div>
        <div class="stat-title">Active Tables</div>
        <div class="stat-val">18 / 24</div>
      </div>
    </div>

    <!-- Recent Orders -->
    <div class="panel-box">
      <div class="panel-header">
        <h2>Recent Orders</h2>
        <button class="btn-outline">View All</button>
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
          <tr>
            <td>#ORD-001</td>
            <td>Rahul Sharma</td>
            <td>2x Chicken Biryani, 1x Coke</td>
            <td>₹ 450</td>
            <td><span class="badge completed">Completed</span></td>
          </tr>
          <tr>
            <td>#ORD-002</td>
            <td>Priya Patel</td>
            <td>1x Veg Pizza, 2x Garlic Bread</td>
            <td>₹ 380</td>
            <td><span class="badge pending">Preparing</span></td>
          </tr>
          <tr>
            <td>#ORD-003</td>
            <td>Amit Kumar</td>
            <td>3x Fried Chicken, 2x Pepsi</td>
            <td>₹ 620</td>
            <td><span class="badge completed">Completed</span></td>
          </tr>
        </tbody>
      </table>
    </div>
  </main>

</body>
</html>
'@

# Execute writes
Write-ProjectFile "static\css\dashboard.css" $dashCss
Write-ProjectFile "templates\dashboard.html" $dashboardHtml
Write-ProjectFile "templates\logout.html" $logoutHtml

Write-Host "Dashboard and Logout pages successfully generated with matching UI!" -ForegroundColor Green
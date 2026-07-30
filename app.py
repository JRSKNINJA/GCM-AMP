import asyncio
import json
import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse

load_dotenv()

STATE_FILE = os.getenv("STATE_FILE", "../Polytest/state.json")
DB_FILE = os.getenv("DB_FILE", "trades.db")
_ws_clients: list[WebSocket] = []


def init_db():
    con = sqlite3.connect(DB_FILE)
    con.execute("""
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cycle INTEGER,
            timestamp TEXT,
            status TEXT,
            signal INTEGER,
            btc_price REAL,
            amount_usdc REAL,
            market TEXT,
            risk_score INTEGER,
            fear_greed INTEGER
        )
    """)
    try:
        # Dedupe guard: without this, INSERT OR IGNORE never ignores and every
        # dashboard restart re-inserts the current cycle as a duplicate row.
        con.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_trades_cycle ON trades(cycle)")
    except sqlite3.IntegrityError:
        pass  # pre-existing duplicates from before the index — keep serving
    con.commit()
    con.close()


def record_trade(state: dict):
    execution = state.get("execution", {})
    if execution.get("status") in ("paper_trade", "executed", "blocked", "no_trade"):
        con = sqlite3.connect(DB_FILE)
        con.execute(
            "INSERT OR IGNORE INTO trades (cycle,timestamp,status,signal,btc_price,amount_usdc,market,risk_score,fear_greed) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                state.get("cycle", 0),
                state.get("timestamp", datetime.now().isoformat()),
                execution.get("status", ""),
                state.get("signal", 0),
                state.get("btc_price", 0),
                execution.get("amount_usdc", 0),
                execution.get("market", "")[:200] if execution.get("market") else "",
                state.get("risk_score", 0),
                state.get("fear_greed_value", 50),
            ),
        )
        con.commit()
        con.close()


def get_trades(limit: int = 20) -> list[dict]:
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT * FROM trades ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    con.close()
    return [dict(r) for r in rows]


def get_equity_curve(limit: int = 50) -> list[dict]:
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT timestamp, btc_price FROM trades ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    con.close()
    return [dict(r) for r in reversed(rows)]


def read_state() -> dict:
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except Exception:
        return {
            "cycle": 0,
            "timestamp": datetime.now().isoformat(),
            "execution": {"status": "no_data"},
            "risk_score": 0,
            "signal": 0,
            "btc_price": 0,
        }


async def state_watcher():
    last_cycle = -1
    while True:
        try:
            state = read_state()
            cycle = state.get("cycle", 0)
            if cycle != last_cycle:
                last_cycle = cycle
                record_trade(state)
                msg = json.dumps(state, default=str)
                # Iterate a snapshot: the endpoint coroutine mutates _ws_clients
                # concurrently while send_text is suspended
                for ws in list(_ws_clients):
                    try:
                        await ws.send_text(msg)
                    except Exception:
                        if ws in _ws_clients:
                            _ws_clients.remove(ws)
        except Exception:
            pass
        await asyncio.sleep(15)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    asyncio.create_task(state_watcher())
    yield


app = FastAPI(title="GCM Asset Management Portal", lifespan=lifespan)


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    _ws_clients.append(ws)
    try:
        state = read_state()
        await ws.send_text(json.dumps(state, default=str))
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        if ws in _ws_clients:
            _ws_clients.remove(ws)


@app.get("/api/status")
async def status():
    return read_state()


@app.get("/api/trades")
async def trades():
    return {"trades": get_trades()}


@app.get("/api/health")
async def health():
    return {"status": "ok", "timestamp": datetime.now().isoformat()}


@app.get("/", response_class=HTMLResponse)
async def dashboard():
    state = read_state()
    trades_list = get_trades(20)
    equity = get_equity_curve(50)

    signal = state.get("signal", 0)
    btc_price = state.get("btc_price", 0)
    risk_score = state.get("risk_score", 0)
    cycle = state.get("cycle", 0)
    ts = state.get("timestamp", "")[:19].replace("T", " ")
    exec_status = state.get("execution", {}).get("status", "unknown")
    trade_amount = state.get("execution", {}).get("amount_usdc", 0)
    market = state.get("execution", {}).get("market", "—")
    try:
        fear_greed = max(0, min(100, int(state.get("fear_greed_value", 50) or 50)))
    except (TypeError, ValueError):
        fear_greed = 50

    signal_label = {1: "BUY", -1: "SELL", 0: "FLAT"}.get(signal, "FLAT")
    signal_color = {1: "#00c853", -1: "#d50000", 0: "#9e9e9e"}.get(signal, "#9e9e9e")
    risk_color = "#00c853" if risk_score < 30 else "#ff6d00" if risk_score < 70 else "#d50000"

    equity_labels = json.dumps([r["timestamp"][:16] for r in equity])
    equity_values = json.dumps([r["btc_price"] for r in equity])

    trade_rows = ""
    for t in trades_list:
        s_emoji = {"paper_trade": "📄", "executed": "✅", "blocked": "🚫", "no_trade": "⏸", "error": "❌"}.get(t["status"], "❓")
        sig_label = {1: "BUY", -1: "SELL", 0: "FLAT"}.get(t["signal"], "FLAT")
        trade_rows += f"""<tr>
          <td>#{t['cycle']}</td>
          <td>{t['timestamp'][:16]}</td>
          <td>{s_emoji} {t['status']}</td>
          <td style="color:{'#00c853' if t['signal']==1 else '#d50000' if t['signal']==-1 else '#9e9e9e'}">{sig_label}</td>
          <td>${t['btc_price']:,.0f}</td>
          <td>${t['amount_usdc']:,.2f}</td>
          <td>{t['risk_score']}/100</td>
        </tr>"""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>GCM Asset Management Portal</title>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
  <style>
    *{{box-sizing:border-box;margin:0;padding:0}}
    body{{font-family:'Segoe UI',system-ui,sans-serif;background:#0d1117;color:#e6edf3;min-height:100vh}}
    header{{background:#161b22;border-bottom:1px solid #30363d;padding:16px 32px;display:flex;align-items:center;gap:12px}}
    header h1{{font-size:1.2rem;font-weight:600}}
    .live-dot{{width:8px;height:8px;border-radius:50%;background:#00c853;animation:pulse 2s infinite;margin-left:auto}}
    @keyframes pulse{{0%,100%{{opacity:1}}50%{{opacity:0.3}}}}
    .badge{{background:#21262d;border:1px solid #30363d;border-radius:12px;padding:4px 10px;font-size:.75rem;color:#8b949e}}
    .grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:16px;padding:24px 32px}}
    .card{{background:#161b22;border:1px solid #30363d;border-radius:12px;padding:18px}}
    .card-label{{font-size:.7rem;color:#8b949e;text-transform:uppercase;letter-spacing:.06em;margin-bottom:6px}}
    .card-value{{font-size:1.6rem;font-weight:700}}
    .card-sub{{font-size:.75rem;color:#8b949e;margin-top:4px}}
    .section{{padding:0 32px 24px}}
    .section h2{{font-size:.8rem;color:#8b949e;text-transform:uppercase;letter-spacing:.06em;margin-bottom:12px}}
    .chart-wrap{{background:#161b22;border:1px solid #30363d;border-radius:12px;padding:20px;height:280px}}
    table{{width:100%;border-collapse:collapse;background:#161b22;border:1px solid #30363d;border-radius:12px;overflow:hidden}}
    th{{font-size:.7rem;color:#8b949e;text-transform:uppercase;letter-spacing:.05em;padding:10px 14px;text-align:left;border-bottom:1px solid #30363d}}
    td{{padding:10px 14px;font-size:.82rem;border-bottom:1px solid #21262d}}
    tr:last-child td{{border-bottom:none}}
    .market-box{{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:14px;font-size:.9rem;word-break:break-word}}
    footer{{text-align:center;padding:20px;color:#484f58;font-size:.72rem;border-top:1px solid #21262d;margin-top:8px}}
    .fg-bar{{height:8px;border-radius:4px;background:linear-gradient(to right,#00c853,#ff6d00,#d50000);margin-top:8px;position:relative}}
    .fg-needle{{position:absolute;top:-4px;width:3px;height:16px;background:#fff;border-radius:2px;transform:translateX(-50%);left:{fear_greed}%}}
  </style>
</head>
<body>
  <header>
    <h1>GCM Asset Management Portal</h1>
    <span class="badge">BTC/Polymarket</span>
    <span class="badge">Cycle #{cycle}</span>
    <div class="live-dot" title="Live WebSocket"></div>
  </header>

  <div class="grid">
    <div class="card">
      <div class="card-label">BTC Price</div>
      <div class="card-value" id="btc-price">${btc_price:,.0f}</div>
      <div class="card-sub">BTCUSDT · Binance</div>
    </div>
    <div class="card">
      <div class="card-label">Signal</div>
      <div class="card-value" id="signal" style="color:{signal_color}">{signal_label}</div>
      <div class="card-sub">RSI + MACD + BB + Macro</div>
    </div>
    <div class="card">
      <div class="card-label">Risk Score</div>
      <div class="card-value" id="risk" style="color:{risk_color}">{risk_score}/100</div>
      <div class="card-sub">{'LOW' if risk_score<30 else 'MEDIUM' if risk_score<70 else 'HIGH'}</div>
    </div>
    <div class="card">
      <div class="card-label">Execution</div>
      <div class="card-value" style="font-size:1.1rem" id="exec-status">{exec_status.upper()}</div>
      <div class="card-sub" id="exec-amount">${trade_amount:,.2f} USDC</div>
    </div>
    <div class="card">
      <div class="card-label">Fear & Greed</div>
      <div class="card-value" id="fg-val">{fear_greed}</div>
      <div class="fg-bar"><div class="fg-needle" id="fg-needle"></div></div>
    </div>
    <div class="card">
      <div class="card-label">Last Update</div>
      <div class="card-value" style="font-size:1rem" id="ts">{ts}</div>
      <div class="card-sub">{ts[11:] if ts else ''}</div>
    </div>
  </div>

  <div class="section">
    <h2>BTC Price History (last 50 cycles)</h2>
    <div class="chart-wrap">
      <canvas id="priceChart"></canvas>
    </div>
  </div>

  <div class="section">
    <h2>Last Market</h2>
    <div class="market-box" id="market-box">{market}</div>
  </div>

  <div class="section">
    <h2>Trade History</h2>
    <table>
      <thead><tr><th>Cycle</th><th>Time</th><th>Status</th><th>Signal</th><th>BTC Price</th><th>Amount</th><th>Risk</th></tr></thead>
      <tbody id="trade-tbody">{trade_rows}</tbody>
    </table>
  </div>

  <footer>GCM Asset Management Portal · Powered by Claude Fable 5 Multi-Agent System</footer>

  <script>
    const ctx = document.getElementById('priceChart').getContext('2d');
    const chart = new Chart(ctx, {{
      type: 'line',
      data: {{
        labels: {equity_labels},
        datasets: [{{
          label: 'BTC Price',
          data: {equity_values},
          borderColor: '#f7931a',
          backgroundColor: 'rgba(247,147,26,0.08)',
          borderWidth: 2,
          pointRadius: 2,
          tension: 0.3,
          fill: true,
        }}]
      }},
      options: {{
        responsive: true,
        maintainAspectRatio: false,
        plugins: {{ legend: {{ display: false }} }},
        scales: {{
          x: {{ ticks: {{ color: '#8b949e', maxTicksLimit: 6 }}, grid: {{ color: '#21262d' }} }},
          y: {{ ticks: {{ color: '#8b949e', callback: v => '$' + v.toLocaleString() }}, grid: {{ color: '#21262d' }} }}
        }}
      }}
    }});

    // WebSocket real-time updates
    const wsUrl = 'ws://' + location.host + '/ws';
    let ws;
    function connectWS() {{
      ws = new WebSocket(wsUrl);
      ws.onmessage = e => {{
        const s = JSON.parse(e.data);
        const sigMap = {{1:'BUY', '-1':'SELL', '0':'FLAT'}};
        const sigColorMap = {{1:'#00c853', '-1':'#d50000', '0':'#9e9e9e'}};
        const sig = s.signal || 0;
        document.getElementById('btc-price').textContent = '$' + (s.btc_price||0).toLocaleString(undefined,{{maximumFractionDigits:0}});
        const sigEl = document.getElementById('signal');
        sigEl.textContent = sigMap[sig] || 'FLAT';
        sigEl.style.color = sigColorMap[sig] || '#9e9e9e';
        document.getElementById('risk').textContent = (s.risk_score||0) + '/100';
        document.getElementById('exec-status').textContent = (s.execution?.status || 'unknown').toUpperCase();
        document.getElementById('exec-amount').textContent = '$' + ((s.execution?.amount_usdc)||0).toFixed(2) + ' USDC';
        document.getElementById('ts').textContent = (s.timestamp||'').slice(0,19).replace('T',' ');
        document.getElementById('market-box').textContent = s.execution?.market || '—';
        if(s.fear_greed_value != null) {{
          const fg = Math.max(0, Math.min(100, Number(s.fear_greed_value) || 50));
          document.getElementById('fg-val').textContent = fg;
          document.getElementById('fg-needle').style.left = fg + '%';
        }}
      }};
      ws.onclose = () => setTimeout(connectWS, 3000);
    }}
    connectWS();
  </script>
</body>
</html>"""
    return HTMLResponse(content=html)


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)

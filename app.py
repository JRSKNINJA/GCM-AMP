import json
import os
from datetime import datetime

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

load_dotenv()

app = FastAPI(title="GCM Asset Management Portal")
STATE_FILE = os.getenv("STATE_FILE", "../Polytest/state.json")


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


@app.get("/api/status")
async def status():
    return read_state()


@app.get("/api/health")
async def health():
    return {"status": "ok", "timestamp": datetime.now().isoformat()}


@app.get("/", response_class=HTMLResponse)
async def dashboard():
    state = read_state()

    signal_map = {1: ("BUY", "#00c853"), -1: ("SELL", "#d50000"), 0: ("FLAT", "#9e9e9e")}
    signal_label, signal_color = signal_map.get(state.get("signal", 0), ("FLAT", "#9e9e9e"))

    exec_status = state.get("execution", {}).get("status", "unknown")
    risk_score = state.get("risk_score", 0)
    risk_color = "#00c853" if risk_score < 30 else "#ff6d00" if risk_score < 70 else "#d50000"
    btc_price = state.get("btc_price", 0)
    cycle = state.get("cycle", 0)
    ts = state.get("timestamp", "N/A")
    trade_amount = state.get("execution", {}).get("amount_usdc", 0)
    market = state.get("execution", {}).get("market", "N/A")

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>GCM Asset Management Portal</title>
  <meta http-equiv="refresh" content="30">
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ font-family: 'Segoe UI', system-ui, sans-serif; background: #0d1117; color: #e6edf3; min-height: 100vh; }}
    header {{ background: #161b22; border-bottom: 1px solid #30363d; padding: 16px 32px; display: flex; align-items: center; gap: 16px; }}
    header h1 {{ font-size: 1.25rem; font-weight: 600; }}
    .badge {{ background: #21262d; border: 1px solid #30363d; border-radius: 12px; padding: 4px 12px; font-size: 0.75rem; color: #8b949e; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; padding: 32px; }}
    .card {{ background: #161b22; border: 1px solid #30363d; border-radius: 12px; padding: 20px; }}
    .card-label {{ font-size: 0.75rem; color: #8b949e; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 8px; }}
    .card-value {{ font-size: 1.75rem; font-weight: 700; }}
    .card-sub {{ font-size: 0.8rem; color: #8b949e; margin-top: 6px; }}
    .section {{ padding: 0 32px 32px; }}
    .section h2 {{ font-size: 0.75rem; color: #8b949e; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 12px; }}
    .market-box {{ background: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 16px; word-break: break-word; }}
    footer {{ text-align: center; padding: 24px; color: #484f58; font-size: 0.75rem; border-top: 1px solid #21262d; }}
  </style>
</head>
<body>
  <header>
    <h1>GCM Asset Management Portal</h1>
    <span class="badge">BTC/Polymarket Bot</span>
    <span class="badge" style="margin-left:auto">Auto-refresh 30s</span>
  </header>

  <div class="grid">
    <div class="card">
      <div class="card-label">BTC Price</div>
      <div class="card-value">${btc_price:,.0f}</div>
      <div class="card-sub">BTCUSDT &middot; Binance</div>
    </div>
    <div class="card">
      <div class="card-label">Signal</div>
      <div class="card-value" style="color:{signal_color}">{signal_label}</div>
      <div class="card-sub">RSI / MACD / BB / Trend</div>
    </div>
    <div class="card">
      <div class="card-label">Risk Score</div>
      <div class="card-value" style="color:{risk_color}">{risk_score}/100</div>
      <div class="card-sub">{'LOW' if risk_score < 30 else 'MEDIUM' if risk_score < 70 else 'HIGH'} risk</div>
    </div>
    <div class="card">
      <div class="card-label">Execution</div>
      <div class="card-value" style="font-size:1.2rem">{exec_status.upper()}</div>
      <div class="card-sub">${trade_amount:,.2f} USDC</div>
    </div>
    <div class="card">
      <div class="card-label">Cycle</div>
      <div class="card-value">#{cycle}</div>
      <div class="card-sub">{ts[:19].replace('T', ' ')}</div>
    </div>
  </div>

  <div class="section">
    <h2>Last Market</h2>
    <div class="market-box">{market}</div>
  </div>

  <footer>GCM Asset Management Portal &mdash; Claude Multi-Agent System</footer>
</body>
</html>"""
    return HTMLResponse(content=html)


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)

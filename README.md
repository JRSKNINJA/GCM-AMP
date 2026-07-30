# GCM Asset Management Portal

Real-time monitoring dashboard for the BTC/Polymarket multi-agent trading bot.

## Stack

- **FastAPI** — API + server-rendered dashboard
- **WebSocket** live updates (polls bot state every 15s, pushes to browsers)
- **SQLite** trade history + Chart.js price chart
- **State** read from the bot's `state.json`

## Run

```bash
pip install -r requirements.txt
python app.py
# http://localhost:8000
```

Or via Docker Compose from the Polytest repo (runs bot + dashboard together):

```bash
cd ../Polytest && docker compose up -d --build
```

## Dashboard

Shows live:
- BTC price (from Binance via the bot) + price history chart
- Trading signal (BUY / SELL / FLAT)
- Risk score (0–100)
- Execution status + USDC trade size
- Fear & Greed gauge
- Trade history table (last 20 cycles)

## API

| Endpoint | Description |
|---|---|
| `GET /` | HTML dashboard |
| `GET /api/status` | JSON bot state |
| `GET /api/trades` | Recorded trade history |
| `GET /api/health` | Health check |
| `WS /ws` | Live state push |

## Configuration

| Variable | Default | Description |
|---|---|---|
| `STATE_FILE` | `../Polytest/state.json` | Path to bot state file |
| `DB_FILE` | `trades.db` | Dashboard trade-history DB |
| `PORT` | `8000` | HTTP port |

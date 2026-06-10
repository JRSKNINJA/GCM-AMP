# GCM Asset Management Portal

Real-time monitoring dashboard for the BTC/Polymarket multi-agent trading bot.

## Stack

- **FastAPI** — API + server-rendered dashboard
- **Auto-refresh** every 30 seconds
- **State** read from `../Polytest/state.json`

## Run

```bash
cp .env.example .env
pip install -r requirements.txt
python app.py
# http://localhost:8000
```

## Dashboard

Shows live:
- BTC price (from Binance via the bot)
- Trading signal (BUY / SELL / FLAT)
- Risk score (0–100)
- Execution status + USDC trade size
- Last Polymarket market traded
- Cycle count + last-run timestamp

## API

| Endpoint | Description |
|---|---|
| `GET /` | HTML dashboard |
| `GET /api/status` | JSON bot state |
| `GET /api/health` | Health check |

## Configuration

| Variable | Default | Description |
|---|---|---|
| `STATE_FILE` | `../Polytest/state.json` | Path to bot state file |
| `PORT` | `8000` | HTTP port |


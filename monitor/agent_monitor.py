import json
from datetime import datetime
from pathlib import Path


class AgentMonitor:
    def __init__(self, state_file: str = "../Polytest/state.json"):
        self.state_file = Path(state_file)

    def get_state(self) -> dict:
        try:
            return json.loads(self.state_file.read_text())
        except Exception:
            return {}

    def is_healthy(self) -> bool:
        state = self.get_state()
        ts = state.get("timestamp", "")
        if not ts:
            return False
        try:
            age = (datetime.now() - datetime.fromisoformat(ts)).total_seconds()
            return age < 7200
        except Exception:
            return False

    def summary(self) -> str:
        s = self.get_state()
        return (
            f"Cycle #{s.get('cycle', 0)} | "
            f"BTC: ${s.get('btc_price', 0):,.0f} | "
            f"Signal: {s.get('signal', 0)} | "
            f"Risk: {s.get('risk_score', 0)}/100 | "
            f"Exec: {s.get('execution', {}).get('status', 'unknown')}"
        )

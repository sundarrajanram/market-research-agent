"""Require SnapTrade for scheduled reports. Allow local JSON for offline use."""
import json
import os


def load_portfolio(filepath=None):
    if filepath is None and (os.getenv("GITHUB_ACTIONS") or os.getenv("SNAPTRADE_CLIENT_ID")):
        from data_sources.snaptrade_loader import load_portfolio_from_snaptrade
        holdings = load_portfolio_from_snaptrade()
        if not holdings:
            raise RuntimeError("No SnapTrade stock holdings available. Refusing saved portfolio.")
        print(f"Loaded {len(holdings)} positions from SnapTrade")
        return holdings

    # Fall back to local file
    if filepath is None:
        filepath = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "portfolio.json")

    try:
        with open(filepath, "r") as f:
            data = json.load(f)
        holdings = data.get("holdings", [])
        print(f"    Loaded {len(holdings)} holdings from portfolio.json (fallback)")
        return holdings
    except FileNotFoundError:
        print("    portfolio.json not found — no portfolio loaded")
        return []
    except json.JSONDecodeError as e:
        print(f"    Error reading portfolio.json: {e}")
        return []

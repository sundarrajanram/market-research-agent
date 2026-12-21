"""Load portfolio from Robinhood via Snaptrade API."""
import os
from snaptrade_client import SnapTrade


def load_portfolio_from_snaptrade():
    """Pull current holdings from Robinhood via Snaptrade."""
    client_id = os.getenv("SNAPTRADE_CLIENT_ID")
    consumer_key = os.getenv("SNAPTRADE_CONSUMER_KEY")
    user_id = os.getenv("SNAPTRADE_USER_ID")
    user_secret = os.getenv("SNAPTRADE_USER_SECRET")

    if not all([client_id, consumer_key, user_id, user_secret]):
        return None

    try:
        snaptrade = SnapTrade(
            consumer_key=consumer_key,
            client_id=client_id,
        )

        # Get accounts
        accounts = snaptrade.account_information.list_user_accounts(
            user_id=user_id,
            user_secret=user_secret,
        )

        eligible = [a for a in accounts.body
                    if "robinhood" in str(a.get("institution_name", "")).lower()
                    and (a.get("meta") or {}).get("type") != "DIGITALASSET"]
        if len(eligible) != 1:
            print(f"Expected one Robinhood investment account, found {len(eligible)}")
            return None
        account = eligible[0]
        account_id = account["id"]
        sync = (account.get("sync_status") or {}).get("holdings") or {}
        stamp = sync.get("last_successful_sync")
        if not stamp:
            print("No verified holdings sync timestamp")
            return None
        from datetime import datetime, timezone, timedelta
        synced = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        print(f"Robinhood holdings synced {synced.isoformat()}")
        if datetime.now(timezone.utc) - synced > timedelta(hours=36):
            print("SnapTrade holdings are over 36 hours old. Check connection.")
            return None

        # Get positions
        positions = snaptrade.account_information.get_user_account_positions(
            user_id=user_id,
            user_secret=user_secret,
            account_id=account_id,
        )

        holdings = []
        for pos in positions.body:
            symbol = pos["symbol"]["symbol"]["symbol"]
            units = pos.get("units", 0)
            if units and float(units) > 0:
                # Snaptrade uses MOG.A format, yfinance uses MOG-A
                symbol = symbol.replace(".", "-")
                holdings.append({
                    "symbol": symbol,
                    "shares": float(units),
                })

        return holdings

    except Exception as e:
        print(f"    SnapTrade request failed: {type(e).__name__}")
        return None

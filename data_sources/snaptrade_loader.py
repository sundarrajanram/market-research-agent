"""Load portfolio from Robinhood via Snaptrade API."""
import os
import re
from snaptrade_client import SnapTrade


def is_individual(account):
    meta = account.get("meta") or {}
    labels = [account.get(k) for k in ("name", "display_name", "raw_type", "registration_type")]
    labels.extend(meta.get(k) for k in ("type", "account_type", "registration_type"))
    words = set(re.findall("[a-z]+", " ".join(str(x) for x in labels if x).lower()))
    exclude = {"ira", "roth", "retirement", "traditional", "joint", "custodial",
               "trust", "crypto", "digitalasset", "managed", "strategies", "rollover", "sep"}
    return ("robinhood" in str(account.get("institution_name", "")).lower()
            and not account.get("is_paper")
            and str(account.get("status", "")).lower() not in {"closed", "inactive"}
            and str(account.get("account_category", "")).upper() not in {"DEPOSIT", "LOC"}
            and "individual" in words and not words.intersection(exclude))


def account_labels(account):
    fields = ("name", "display_name", "nickname", "account_name", "account_nickname")
    return {str(source.get(k) or "").strip().casefold()
            for source in (account, account.get("meta") or {}) for k in fields}


def select_investing(accounts):
    eligible = [a for a in accounts if is_individual(a)]
    matches = []
    other = []
    for account in eligible:
        labels = account_labels(account)
        if any(re.search(r"\bmcp\b", label) for label in labels):
            continue
        other.append(account)
        if any(re.fullmatch(r"(?:(?:robinhood|individual|brokerage)[ \-:()]+)*investing[ )]*", label)
               for label in labels):
            matches.append(account)
    if len(matches) == 1:
        print("Matched requested brokerage nickname")
        return matches[0]
    print(f"Account selection ambiguous: {len(matches)} nickname matches, {len(other)} candidates")
    return None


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

        account = select_investing(accounts.body)
        if account is None:
            return None
        account_id = account["id"]
        sync = (account.get("sync_status") or {}).get("holdings") or {}
        stamp = sync.get("last_successful_sync")
        if not stamp:
            print("No verified holdings sync timestamp")
            return None
        from datetime import datetime, timezone, timedelta
        synced = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        print(f"Individual Robinhood holdings synced {synced.isoformat()}")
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

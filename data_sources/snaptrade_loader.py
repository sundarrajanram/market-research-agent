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


def get_positions(api, account, user_id, user_secret):
    from datetime import datetime, timezone, timedelta
    sync = (account.get("sync_status") or {}).get("holdings") or {}
    stamp = sync.get("last_successful_sync")
    if not stamp:
        raise ValueError("Missing holdings timestamp")
    synced = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    print(f"Individual Robinhood holdings synced {synced.isoformat()}")
    if datetime.now(timezone.utc) - synced > timedelta(hours=36):
        raise ValueError("Stale account")
    rows = api.get_user_account_positions(
        user_id=user_id, user_secret=user_secret, account_id=account["id"]
    ).body
    holdings = []
    for row in rows:
        units = float(row["units"])
        if units < 0:
            raise ValueError("Unexpected short position")
        if units > 0:
            symbol = row["symbol"]["symbol"]["symbol"]
            holdings.append({"symbol": symbol.replace(".", "-"), "shares": units})
    return holdings


def select_investing(accounts, api, user_id, user_secret):
    import hashlib
    eligible = [a for a in accounts if is_individual(a)]
    if len(eligible) != 2 or len({a["id"] for a in eligible}) != 2:
        return None
    funded = []
    for account in eligible:
        holdings = get_positions(api, account, user_id, user_secret)
        if holdings:
            if any(re.search(r"\bmcp\b", label) for label in account_labels(account)):
                return None
            funded.append((account, holdings))
        elif "investing" in account_labels(account):
            return None
    if len(funded) != 1:
        print("Expected exactly one populated account")
        return None
    account, holdings = funded[0]
    tag = hashlib.sha256(("portfolio-selector-v1:" + str(account["id"])).encode()).hexdigest()
    print("Unique populated account selector", tag)
    return holdings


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

        return select_investing(accounts.body, snaptrade.account_information, user_id, user_secret)
    except Exception as e:
        print(f"    SnapTrade request failed: {type(e).__name__}")
        return None

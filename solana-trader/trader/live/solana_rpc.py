"""Minimal Solana JSON-RPC client (only what the bot needs)."""
from __future__ import annotations

import itertools
import time

import requests

LAMPORTS_PER_SOL = 1_000_000_000


class RpcError(RuntimeError):
    pass


class SolanaRPC:
    def __init__(self, url: str, timeout: float = 20.0, session: requests.Session | None = None):
        self.url = url
        self.timeout = timeout
        self.http = session or requests.Session()
        self._ids = itertools.count(1)

    def call(self, method: str, params: list | None = None, retries: int = 3):
        payload = {"jsonrpc": "2.0", "id": next(self._ids), "method": method, "params": params or []}
        last = None
        for attempt in range(retries):
            try:
                r = self.http.post(self.url, json=payload, timeout=self.timeout)
                if r.status_code == 429:
                    raise RpcError("rate limited")
                r.raise_for_status()
                body = r.json()
                if "error" in body:
                    raise RpcError(f"{method}: {body['error']}")
                return body["result"]
            except (requests.RequestException, RpcError, ValueError) as e:
                last = e
                if isinstance(e, RpcError) and "rate limited" not in str(e):
                    raise
                time.sleep(1.5 * (attempt + 1))
        raise RpcError(f"{method} failed after {retries} attempts: {last}")

    def sol_balance(self, owner: str) -> float:
        res = self.call("getBalance", [owner, {"commitment": "confirmed"}])
        return res["value"] / LAMPORTS_PER_SOL

    def token_balance(self, owner: str, mint: str) -> float:
        res = self.call("getTokenAccountsByOwner",
                        [owner, {"mint": mint}, {"encoding": "jsonParsed", "commitment": "confirmed"}])
        total = 0.0
        for acc in res["value"]:
            info = acc["account"]["data"]["parsed"]["info"]["tokenAmount"]
            total += int(info["amount"]) / 10 ** int(info["decimals"])
        return total

    def send_transaction(self, tx_b64: str) -> str:
        return self.call("sendTransaction", [tx_b64, {
            "encoding": "base64", "skipPreflight": False,
            "preflightCommitment": "confirmed", "maxRetries": 5,
        }], retries=1)

    def confirm(self, signature: str, timeout: float = 90.0, poll: float = 2.0) -> bool:
        """True if confirmed, raises if the transaction failed on-chain, False on timeout."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            res = self.call("getSignatureStatuses", [[signature], {"searchTransactionHistory": True}])
            st = res["value"][0]
            if st is not None:
                if st.get("err"):
                    raise RpcError(f"transaction {signature} failed: {st['err']}")
                if st.get("confirmationStatus") in ("confirmed", "finalized"):
                    return True
            time.sleep(poll)
        return False

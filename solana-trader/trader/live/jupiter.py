"""Jupiter aggregator client: quote + build swap transaction, plus safe signing.

Phantom's in-app swap charges ~0.85%; routing through Jupiter directly with the
same wallet costs a few basis points plus the Solana network fee.
"""
from __future__ import annotations

import base64

import requests
from solders.keypair import Keypair
from solders.transaction import VersionedTransaction

SOL_MINT = "So11111111111111111111111111111111111111112"
USDC_MINT = "EPjFWJd5Wb4RLZxvg2jiNZgKR3wR1rUEdezB6jSGD7nP"
DECIMALS = {SOL_MINT: 9, USDC_MINT: 6}

PUBLIC_BASE = "https://lite-api.jup.ag/swap/v1"   # free, rate-limited
KEYED_BASE = "https://api.jup.ag/swap/v1"         # with x-api-key (portal.jup.ag)


class JupiterError(RuntimeError):
    pass


class Jupiter:
    def __init__(self, api_key: str | None = None, base_url: str | None = None,
                 timeout: float = 20.0, session: requests.Session | None = None):
        self.base = base_url or (KEYED_BASE if api_key else PUBLIC_BASE)
        self.http = session or requests.Session()
        self.timeout = timeout
        self.headers = {"x-api-key": api_key} if api_key else {}

    def quote(self, input_mint: str, output_mint: str, amount_atomic: int, slippage_bps: int = 50) -> dict:
        if amount_atomic <= 0:
            raise JupiterError("amount must be positive")
        r = self.http.get(f"{self.base}/quote", params={
            "inputMint": input_mint, "outputMint": output_mint,
            "amount": str(int(amount_atomic)), "slippageBps": int(slippage_bps),
            "restrictIntermediateTokens": "true",
        }, headers=self.headers, timeout=self.timeout)
        if r.status_code != 200:
            raise JupiterError(f"quote HTTP {r.status_code}: {r.text[:300]}")
        q = r.json()
        if "outAmount" not in q:
            raise JupiterError(f"bad quote: {str(q)[:300]}")
        return q

    def swap_transaction(self, quote: dict, user_pubkey: str, max_priority_lamports: int = 2_000_000) -> str:
        r = self.http.post(f"{self.base}/swap", json={
            "quoteResponse": quote,
            "userPublicKey": user_pubkey,
            "wrapAndUnwrapSol": True,
            "dynamicComputeUnitLimit": True,
            "prioritizationFeeLamports": {"priorityLevelWithMaxLamports": {
                "maxLamports": int(max_priority_lamports), "priorityLevel": "high"}},
        }, headers=self.headers, timeout=self.timeout)
        if r.status_code != 200:
            raise JupiterError(f"swap HTTP {r.status_code}: {r.text[:300]}")
        body = r.json()
        if "swapTransaction" not in body:
            raise JupiterError(f"bad swap response: {str(body)[:300]}")
        return body["swapTransaction"]


def quote_price_usd(quote: dict) -> float:
    """USDC per SOL implied by a SOL<->USDC quote."""
    i, o = quote["inputMint"], quote["outputMint"]
    ia = int(quote["inAmount"]) / 10 ** DECIMALS[i]
    oa = int(quote["outAmount"]) / 10 ** DECIMALS[o]
    if i == SOL_MINT and o == USDC_MINT:
        return oa / ia
    if i == USDC_MINT and o == SOL_MINT:
        return ia / oa
    raise JupiterError("not a SOL/USDC quote")


def sign_transaction(tx_b64: str, keypair: Keypair) -> str:
    """Sign a Jupiter-built transaction after checking it only needs OUR signature
    and that we are the fee payer (refuse anything else)."""
    tx = VersionedTransaction.from_bytes(base64.b64decode(tx_b64))
    msg = tx.message
    n_sig = msg.header.num_required_signatures
    keys = msg.account_keys
    if n_sig != 1 or keys[0] != keypair.pubkey():
        raise JupiterError("refusing to sign: transaction fee payer/signers do not match the bot wallet")
    signed = VersionedTransaction(msg, [keypair])
    return base64.b64encode(bytes(signed)).decode()

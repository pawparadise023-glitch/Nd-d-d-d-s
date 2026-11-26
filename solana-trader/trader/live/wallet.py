"""Load the Phantom wallet keypair.

Phantom: Settings -> (your account) -> Show Private Key. It is a base58 string
encoding the 64-byte ed25519 secret key. Put it in the environment variable
PHANTOM_PRIVATE_KEY (see .env.example) — never in the code, never in git.

Strongly recommended: create a NEW account in Phantom used only by this bot,
and fund it with what you accept to lose.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from solders.keypair import Keypair


class WalletError(RuntimeError):
    pass


def load_keypair(env_var: str = "PHANTOM_PRIVATE_KEY", keyfile_env: str = "SOLANA_KEYPAIR_FILE") -> Keypair:
    secret = os.environ.get(env_var, "").strip()
    path = os.environ.get(keyfile_env, "").strip()
    if secret:
        return parse_secret(secret)
    if path:
        return parse_secret(Path(path).expanduser().read_text().strip())
    raise WalletError(f"Set {env_var} (Phantom private key, base58) or {keyfile_env} (solana-keygen JSON file).")


def parse_secret(secret: str) -> Keypair:
    """Accept a Phantom base58 private key or a solana-keygen JSON byte array."""
    try:
        if secret.startswith("["):
            data = bytes(json.loads(secret))
            if len(data) != 64:
                raise ValueError("expected 64 bytes")
            return Keypair.from_bytes(data)
        return Keypair.from_base58_string(secret)
    except Exception as e:
        raise WalletError(f"Invalid private key format ({type(e).__name__}). "
                          "Expected Phantom base58 export or a 64-number JSON array.") from None

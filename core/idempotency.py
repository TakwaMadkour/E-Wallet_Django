import hashlib
import json


def request_fingerprint(operation, wallet_ids, amount_minor, extra=None) -> str:
    """
    SHA-256 fingerprint of a financial request. Same idempotency key + same fingerprint
    = a safe retry. Same key + different fingerprint = a client bug (conflict).
    """
    payload = {
        "operation": operation,
        "wallet_ids": list(wallet_ids),
        "amount_minor": int(amount_minor),
        "extra": extra or {},
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()

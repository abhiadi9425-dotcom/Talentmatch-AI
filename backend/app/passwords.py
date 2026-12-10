from hashlib import scrypt, sha256
from hmac import compare_digest
from secrets import token_bytes

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128


def token_digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def _derive(password: str, salt: bytes) -> bytes:
    return scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024)


def hash_password(password: str) -> str:
    salt = token_bytes(16)
    return f"{salt.hex()}:{_derive(password, salt).hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    # Spend the same derivation work for an unknown username.
    salt, digest = (stored or ("00" * 16 + ":" + "00" * 32)).split(":")
    matches = compare_digest(_derive(password, bytes.fromhex(salt)), bytes.fromhex(digest))
    return stored is not None and matches

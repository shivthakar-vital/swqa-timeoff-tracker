"""
Who you are on this Mac, and the override key that changes it.

Once someone picks their name it stays picked: changing it needs the team's
override key, which admins set in Settings. Only a salted, slow hash of the key
goes in the sheet, never the key itself.

This keeps honest people from picking the wrong name, or someone else's on a
shared Mac. It isn't a lock against someone determined: anyone holding the
Google key file can edit the sheet directly.
"""

import hashlib
import hmac
import os

ROUNDS = 200_000


def make_hash(key):
    """What to store for `key`: "pbkdf2$<salt>$<hash>"."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", key.encode(), salt, ROUNDS)
    return f"pbkdf2${salt.hex()}${digest.hex()}"


def check(key, stored):
    """Whether `key` matches a stored hash. False when no key is set."""
    try:
        kind, salt, want = (stored or "").split("$")
    except ValueError:
        return False
    if kind != "pbkdf2" or not key:
        return False
    got = hashlib.pbkdf2_hmac("sha256", key.encode(), bytes.fromhex(salt), ROUNDS)
    return hmac.compare_digest(got.hex(), want)


def locked(cfg, team):
    """Is this Mac's name fixed? Yes once one is picked and that person is still on the sheet."""
    me = (cfg.get("me") or "").strip()
    return bool(me) and team.person(me) is not None

"""
What this Mac remembers: the sheet link, the key file, who you are, and a few
preferences. Nothing here is shared; the sheet is the shared part.

Lives in ~/Library/Application Support/Expedition beside the other apps' settings.
The key file is copied in here, readable only by you, so the original can be
deleted from Downloads.
"""

import json, os, shutil, sys

APP_FOLDER = "Expedition"


def _data_dir():
    if sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    elif os.name == "nt":
        base = os.environ.get("APPDATA", os.path.expanduser("~"))
    else:
        base = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
    return os.path.join(base, APP_FOLDER)


DATA_DIR = os.environ.get("EXPEDITION_DATA_DIR") or _data_dir()
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
CREDS_FILE = os.path.join(DATA_DIR, "service_account.json")
CACHE_FILE = os.path.join(DATA_DIR, "last_sheet.json")

# The Armoury keeps a key for the same Google project. If it is on this Mac,
# setup can offer it rather than asking for the file again.
OTHER_KEYS = [os.path.expanduser("~/Library/Application Support/QaveInventory/service_account.json")]

DEFAULTS = {
    "sheet_url": "",
    "me": "",                 # which row in the sheet is you
    "auto_update": True,      # check, download, then ask. Never installs on its own.
    "page": "timeline",
    "zoom": "quarter",
}


def load():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_FILE) as fh:
            found = json.load(fh)
        if isinstance(found, dict):
            cfg.update(found)
    except (OSError, ValueError):
        pass
    return cfg


def save(cfg):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        tmp = CONFIG_FILE + ".part"
        with open(tmp, "w") as fh:
            json.dump(cfg, fh, indent=2)
        os.replace(tmp, CONFIG_FILE)
    except OSError:
        pass


def install_key(src):
    """Copy a service-account key in, private to this user."""
    os.makedirs(DATA_DIR, exist_ok=True)
    if os.path.abspath(src) != os.path.abspath(CREDS_FILE):
        shutil.copy(src, CREDS_FILE + ".part")
        os.replace(CREDS_FILE + ".part", CREDS_FILE)
    os.chmod(CREDS_FILE, 0o600)


def found_key():
    """A key already on this Mac that setup can offer, or ""."""
    if os.path.exists(CREDS_FILE):
        return CREDS_FILE
    return next((p for p in OTHER_KEYS if os.path.exists(p)), "")


def ready(cfg):
    return bool(cfg.get("sheet_url")) and os.path.exists(CREDS_FILE) and bool(cfg.get("me"))

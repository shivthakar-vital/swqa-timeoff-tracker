"""
The app's name, version and where its releases live.

Bump APP_VERSION for each release, then push a matching tag (v1.0.0); the release
build checks that they match.
"""

APP_TITLE   = "Expedition"
APP_VERSION = "1.2.1"         # bump this for each release, then push a matching tag (v1.0.0)
REFRESH_MS  = 60_000          # pull changes from the sheet every minute
REPO        = "shivthakar-vital/swqa-timeoff-tracker"
ZIP_NAME    = "Expedition-mac.zip"
INSTALL_CMD = f"curl -fsSL https://raw.githubusercontent.com/{REPO}/main/install.sh | bash"

# Updates: look for a new release this often while the app is open, and again
# whenever it comes to the front if the last look was longer ago than this.
CHECK_EVERY_S = 10 * 60
RECHECK_ON_FOCUS_S = 2 * 60

"""Constants for the Jumbo integration."""
from __future__ import annotations

from datetime import timedelta

DOMAIN = "jumbo"
PLATFORMS = ["sensor", "todo"]

CONF_COOKIES = "cookies"
CONF_NAME = "name"

SCAN_INTERVAL = timedelta(minutes=5)

MANUFACTURER = "Jumbo Supermarkten"

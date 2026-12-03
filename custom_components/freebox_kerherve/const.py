"""Constantes de Freebox Kerherve."""

from __future__ import annotations

import socket

DOMAIN = "freebox_kerherve"

CONF_MACS = "macs"

DEFAULT_HOST = "mafreebox.freebox.fr"
DEFAULT_PORT = 443
API_VERSION = "v6"

# Application distincte de l'intégration Freebox officielle : son jeton et
# ses droits (contrôle parental) se gèrent à part dans Freebox OS.
APP_DESC = {
    "app_id": "fr.kerherve.ha",
    "app_name": "Home Assistant Kerherve",
    "app_version": "0.1.0",
    "device_name": socket.gethostname(),
}

SCAN_INTERVAL_SECONDS = 30
# Délai laissé pour appuyer sur ✓ en façade de la Freebox.
LINK_TIMEOUT_SECONDS = 120

# Les filtres créés par l'intégration portent cette description :
# on les supprime au rétablissement, sans toucher aux règles de Freebox OS.
FILTER_DESC_PREFIX = "HA Kerherve"

MODE_ALLOWED = "allowed"
MODE_DENIED = "denied"

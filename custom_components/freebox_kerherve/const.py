"""Constantes de Freebox Kerherve."""

from __future__ import annotations

import socket

DOMAIN = "freebox_kerherve"

CONF_MACS = "macs"

DEFAULT_HOST = "mafreebox.freebox.fr"
DEFAULT_PORT = 443
API_VERSION = "v8"  # contrôle d'accès par profils (le contrôle parental v6 est refusé : « deprecated »)

# Application distincte de l'intégration Freebox officielle : son jeton et
# ses droits (contrôle parental) se gèrent à part dans Freebox OS.
APP_DESC = {
    "app_id": "fr.kerherve.ha",
    "app_name": "Home Assistant Kerherve",
    "app_version": "1",  # ne jamais changer : freebox-api redemanderait l autorisation en façade
    "device_name": socket.gethostname(),
}

SCAN_INTERVAL_SECONDS = 30
SLOW_SCAN_INTERVAL_SECONDS = 300
# Délai laissé pour appuyer sur ✓ en façade de la Freebox.
LINK_TIMEOUT_SECONDS = 120

# Les filtres créés par l'intégration portent cette description :
# on les supprime au rétablissement, sans toucher aux règles de Freebox OS.
FILTER_DESC_PREFIX = "HA Kerherve"
PROFILE_ICON = "/resources/images/profile/profile_01.png"

MODE_ALLOWED = "allowed"
MODE_DENIED = "denied"

EVENT_NEW_DEVICE = "freebox_kerherve_nouvel_appareil"

SERVICE_GUEST_WIFI = "wifi_invite"
SERVICE_DOWNLOAD = "telecharger"
SERVICE_OPEN_URL = "ouvrir_url"
SERVICE_CHANNEL = "chaine"

# MakerDash – Einstellungen aus settings.toml (schreibt die App)

import os
import board


def cfg_str(name, standard):
    try:
        v = os.getenv(name)
    except Exception:
        v = None
    return standard if v is None else str(v)


def cfg_int(name, standard):
    try:
        return int(cfg_str(name, str(standard)))
    except ValueError:
        return standard


def cfg_pin(name, standard):
    """Pin aus settings.toml; "" oder "-" = nicht angeschlossen (None)."""
    n = cfg_str(name, standard)
    if n in ("", "-"):
        return None
    return getattr(board, n, getattr(board, standard) if standard else None)

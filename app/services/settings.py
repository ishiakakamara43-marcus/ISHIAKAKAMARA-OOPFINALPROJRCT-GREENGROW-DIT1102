"""Persistent farm & application settings backed by PostgreSQL app_settings."""
from __future__ import annotations

DEFAULT_SETTINGS: dict[str, str] = {
    "farm_name": "GreenGrow Farm",
    "farm_location": "Kambia, Sierra Leone",
    "farm_size_ha": "10",
    "contact_email": "info@greengrow.com",
    "language": "English",
    "timezone": "GMT +0:00",
    "date_format": "YYYY-MM-DD",
    "time_format": "12 Hour",
    "currency": "USD ($)",
    "theme": "Light Mode",
    "notif_tasks": "true",
    "notif_harvest": "true",
    "notif_climate": "true",
    "notif_low_stock": "true",
    "notif_system_updates": "true",
    "notif_marketing": "false",
}

CURRENCY_SYMBOLS: dict[str, str] = {
    "USD ($)": "$",
    "SLE (Le)": "Le ",
    "EUR (€)": "€",
    "GBP (£)": "£",
}


class SettingsService:
    """Clean facade over Store settings with typed defaults."""

    def __init__(self, store):
        self.store = store

    def get(self, key: str) -> str:
        return self.store.get_setting(key, DEFAULT_SETTINGS.get(key, ""))

    def get_bool(self, key: str) -> bool:
        return self.get(key).lower() in ("true", "1", "yes", "on")

    def set(self, key: str, value) -> None:
        if isinstance(value, bool):
            value = "true" if value else "false"
        self.store.set_setting(key, str(value))

    def save_many(self, values: dict[str, object]) -> None:
        changes = []
        for k, v in values.items():
            old = self.get(k)
            self.set(k, v)
            new = self.get(k)
            if old != new:
                changes.append(f"{k}: {old or '-'} → {new or '-'}")
        actor = getattr(self.store, "actor", None)
        audit = getattr(self.store, "audit", None)
        if changes and actor is not None and audit is not None:
            audit.record(actor, "Settings changed", "Settings", None, "", "; ".join(changes))

    def currency_symbol(self) -> str:
        return CURRENCY_SYMBOLS.get(self.get("currency"), "$")

    def format_money(self, amount: float, decimals: int = 0) -> str:
        sym = self.currency_symbol()
        if decimals == 0:
            return f"{sym}{amount:,.0f}"
        return f"{sym}{amount:,.{decimals}f}"

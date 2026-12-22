DOMAIN = "guntamagic"

# Stabile Keys für Home Assistant
CONF_IP_ADDRESS = "ip_address"
CONF_KEY = "api_key"
CONF_NAME = "name"
CONF_MAPPING = "mapping"
CONF_MAPPING_FILE = "mapping_file"

# Optional: Labels für Dropdown
CONF_MAPPING_OPTIONS = {
    "modbus_mapping_biostar.json": "Biostar",
    "modbus_mapping_bmk_hybrid.json": "BMK Hybrid",
    "modbus_mapping_bmk.json": "BMK",
    "modbus_mapping_bmk_vario.json": "BMK Vario",
    "modbus_mapping_powerchip.json": "Powerchip",
}


def settings_key(entry_id: str) -> str:
    """Schlüssel des Modbus-Einstellungs-Koordinators in hass.data[DOMAIN]."""
    return f"{entry_id}_settings"

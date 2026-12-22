"""Guntamagic button platform — Warmwasser-Nachladung."""
from __future__ import annotations

import logging

from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.entity import DeviceInfo

from .const import DOMAIN, CONF_MAPPING, CONF_NAME, settings_key
from .control import GuntamagicWriteError, async_write_setting
from .modbus import (
    DHW_COUNT,
    REG_ADD_DHW_RELOAD,
    REG_DHW_RELOAD,
    GuntamagicSettingsCoordinator,
)
from .sensor import load_mapping

_LOGGER = logging.getLogger(__name__)

# Temperaturwert, den die Steuerung für nicht vorhandene Fühler liefert
NOT_PRESENT_VALUE = -20.0

# (name_key-Präfix des Temperaturfühlers, Web-Synonym, Modbus-Register,
#  Feld im Einstellungs-Koordinator, Anzeigename)
_DHW_KINDS = (
    ("hot_water_", "BK{n}06", REG_DHW_RELOAD, "dhw_reload", "Warmwasser {n} nachladen"),
    (
        "additional_hot_water_",
        "ZK{n}06",
        REG_ADD_DHW_RELOAD,
        "add_dhw_reload",
        "Zusatz-Warmwasser {n} nachladen",
    ),
)


def _sensor_present(coordinator, register_id: str | None) -> bool:
    """True, wenn der zugehörige Temperaturfühler einen echten Wert liefert."""
    if register_id is None or not coordinator.data:
        return False
    value = coordinator.data.get(register_id)
    try:
        return float(value) > NOT_PRESENT_VALUE
    except (TypeError, ValueError):
        return False


async def async_setup_entry(hass, entry, async_add_entities):
    """Richtet die Nachlade-Tasten für vorhandene Warmwasserkreise ein."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    settings: GuntamagicSettingsCoordinator | None = hass.data[DOMAIN].get(
        settings_key(entry.entry_id)
    )
    entity_name = entry.data.get(CONF_NAME, "Guntamagic")
    mapping = await load_mapping(entry.data.get(CONF_MAPPING, ""))
    if not mapping:
        return

    by_name_key = {details.get("name_key"): reg_id for reg_id, details in mapping.items()}
    entities: list[GuntamagicDhwReloadButton] = []
    for prefix, syn, register, field, name in _DHW_KINDS:
        for n in range(DHW_COUNT):
            if not _sensor_present(coordinator, by_name_key.get(f"{prefix}{n}")):
                continue
            entities.append(
                GuntamagicDhwReloadButton(
                    coordinator=coordinator,
                    entry=entry,
                    entity_name=entity_name,
                    display_name=name.format(n=n),
                    syn=syn.format(n=n),
                    settings=settings,
                    settings_field=field,
                    index=n,
                    modbus_register=register + n,
                )
            )

    async_add_entities(entities)


class GuntamagicDhwReloadButton(ButtonEntity):
    """Stößt das Nachladen eines Warmwasserkreises an."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:water-boiler"

    def __init__(
        self,
        coordinator,
        entry,
        entity_name: str,
        display_name: str,
        syn: str,
        settings: GuntamagicSettingsCoordinator | None,
        settings_field: str,
        index: int,
        modbus_register: int,
    ) -> None:
        self.coordinator = coordinator
        self._entry = entry
        self._entity_name = entity_name
        self._syn = syn
        self._settings = settings
        self._settings_field = settings_field
        self._index = index
        self._modbus_register = modbus_register
        self._attr_name = display_name
        self._attr_unique_id = f"{DOMAIN}_{entity_name}_{syn}_button"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self._settings is not None:
            self.async_on_remove(
                self._settings.async_add_listener(self.async_write_ha_state)
            )

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success

    @property
    def extra_state_attributes(self) -> dict[str, object] | None:
        if self._settings is None:
            return None
        value = self._settings.value(self._settings_field, self._index)
        if value is None:
            return None
        return {"reload_active": value == 1}

    async def async_press(self) -> None:
        try:
            await async_write_setting(
                self.coordinator.hass,
                self._entry,
                1,
                syn=self._syn,
                settings=self._settings,
                register=self._modbus_register,
            )
        except GuntamagicWriteError as err:
            _LOGGER.error("Nachladen %s fehlgeschlagen: %s", self._syn, err)
            return
        if self._settings is not None:
            await self._settings.async_request_refresh()

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._entry.entry_id)},
            name=self._entity_name,
            manufacturer="Guntamatic",
            model=self._entry.data.get(CONF_MAPPING, "Unbekannt"),
            sw_version="1.0",
        )

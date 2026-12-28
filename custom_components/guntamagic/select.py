"""Guntamagic select platform — Reglerprogramm & Heizkreisprogramme."""
from __future__ import annotations

import logging

from homeassistant.components.select import SelectEntity
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN, CONF_MAPPING, CONF_NAME, settings_key
from .control import GuntamagicWriteError, async_write_setting
from .modbus import (
    REG_BOILER_RELEASE,
    REG_HC_PROGRAM,
    REG_PROGRAM,
    GuntamagicSettingsCoordinator,
)
from .sensor import load_mapping

_LOGGER = logging.getLogger(__name__)

# Mapping-Dateien, die HANDBETRIEB unterstützen (lt. Dok.: PC/BC/BS/PRO)
MAPPINGS_WITH_HANDBETRIEB: set[str] = {
    "modbus_mapping_biostar.json",
    "modbus_mapping_powerchip.json",
}

# Reglerprogramm-Optionen: option_key → API-Wert
PROGRAM_OPTIONS: dict[str, int] = {
    "off":       0,
    "normal":    1,
    "hot_water": 2,
    "heating":   3,
    "setback":   4,
}
PROGRAM_OPTION_MANUAL: dict[str, int] = {"manual": 8}

# Kesselfreigabe-Optionen (laut Schnittstellenbeschreibung, Register 0x0202)
BOILER_RELEASE_OPTIONS: dict[str, int] = {
    "auto":       0,
    "off":        1,
    "continuous": 2,
}

# Heizkreisprogramm-Optionen
HC_PROGRAM_OPTIONS: dict[str, int] = {
    "off":     0,
    "normal":  1,
    "heating": 2,
    "setback": 3,
}

# Rückwärts-Mapping: API-String (lowercase) → option_key
# Die API gibt bei string-Typen Kurzformen zurück (max. 4 Zeichen via Modbus),
# über HTTP können auch Langformen kommen.
_API_STRING_MAP: dict[str, str] = {
    "aus":        "off",
    "normal":     "normal",
    "nrml":       "normal",
    "norm":       "normal",
    "warmwasser": "hot_water",
    "warm":       "hot_water",
    "ww":         "hot_water",
    "heizen":     "heating",
    "heiz":       "heating",
    "absenken":   "setback",
    "abse":       "setback",
    "abs":        "setback",
    "handbetrieb": "manual",
    "hand":        "manual",
}

# program_hc{n} → HTTP-Synonym HK{n}01
_HC_KEY_TO_SYN: dict[str, str] = {
    f"program_hc{i}": f"HK{i}01" for i in range(9)
}


def _api_value_to_option(api_value: object) -> str | None:
    """Konvertiert einen API-Rückgabewert (String) in einen option_key."""
    if api_value is None:
        return None
    lower = str(api_value).lower().strip()
    if lower in _API_STRING_MAP:
        return _API_STRING_MAP[lower]
    # Präfix-Matching als Fallback
    for prefix, key in _API_STRING_MAP.items():
        if lower.startswith(prefix):
            return key
    return None


def _find_register_id(mapping: dict, name_key: str) -> str | None:
    """Gibt die Register-ID (String) für einen name_key zurück."""
    for reg_id, details in mapping.items():
        if details.get("name_key") == name_key:
            return reg_id
    return None


async def async_setup_entry(hass, entry, async_add_entities):
    """Richtet Guntamagic Select-Entitäten ein."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    settings: GuntamagicSettingsCoordinator | None = hass.data[DOMAIN].get(
        settings_key(entry.entry_id)
    )
    entity_name = entry.data.get(CONF_NAME, "Guntamagic")
    mapping_file_name = entry.data.get(CONF_MAPPING, "")

    mapping = await load_mapping(mapping_file_name)
    if not mapping:
        _LOGGER.error("Mapping konnte nicht geladen werden: %s", mapping_file_name)
        return

    has_handbetrieb = mapping_file_name in MAPPINGS_WITH_HANDBETRIEB
    mapping_name_keys = {details.get("name_key") for details in mapping.values()}
    entities: list[SelectEntity] = []

    # Reglerprogramm – vorhanden, wenn "program" im Mapping ist
    if "program" in mapping_name_keys:
        options = dict(PROGRAM_OPTIONS)
        if has_handbetrieb:
            options.update(PROGRAM_OPTION_MANUAL)
        entities.append(
            GuntamagicProgramSelect(
                coordinator=coordinator,
                entry=entry,
                entity_name=entity_name,
                translation_key="program_select",
                display_name=None,          # Name kommt aus Translation
                options=options,
                syn="PR001",
                register_id=_find_register_id(mapping, "program"),
                read_back=True,
                settings=settings,
                settings_field="program",
                modbus_register=REG_PROGRAM,
            )
        )

    # Heizkreisprogramme – eines pro vorhandenem program_hc{n}
    for hc_key, syn in _HC_KEY_TO_SYN.items():
        if hc_key in mapping_name_keys:
            hc_index = int(hc_key.replace("program_hc", ""))
            entities.append(
                GuntamagicProgramSelect(
                    coordinator=coordinator,
                    entry=entry,
                    entity_name=entity_name,
                    translation_key="program_hc_select",
                    display_name=f"Programm HK {hc_index}",
                    options=dict(HC_PROGRAM_OPTIONS),
                    syn=syn,
                    register_id=_find_register_id(mapping, hc_key),
                    # Der Datenwert "Programm HK{n}" ist der Zustand des
                    # Heizkreises (HEIZEN, ABSENKEN, AUS; beim BMK Hybrid
                    # auch BOILER, ABTAUEN, NACHLAUF), nicht das eingestellte
                    # Programm. Ohne Modbus wird der zuletzt gesetzte Wert
                    # angezeigt.
                    read_back=False,
                    settings=settings,
                    settings_field="hc_program",
                    settings_index=hc_index,
                    modbus_register=REG_HC_PROGRAM + hc_index,
                )
            )

    # Kesselfreigabe – nur über Modbus les- und schaltbar
    if settings is not None and settings.last_update_success:
        entities.append(
            GuntamagicBoilerReleaseSelect(
                coordinator=coordinator,
                entry=entry,
                entity_name=entity_name,
                settings=settings,
            )
        )

    async_add_entities(entities)


class GuntamagicSelectBase(SelectEntity, RestoreEntity):
    """Gemeinsame Logik: Wert per Modbus lesen, sonst Ersatzwert."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator,
        entry,
        entity_name: str,
        translation_key: str,
        display_name: str | None,
        options: dict[str, int],
        unique_suffix: str,
        settings: GuntamagicSettingsCoordinator | None = None,
        settings_field: str | None = None,
        settings_index: int | None = None,
        modbus_register: int | None = None,
    ) -> None:
        self.coordinator = coordinator
        self._entry = entry
        self._entity_name = entity_name
        self._options = options          # {option_key: api_value}
        self._settings = settings
        self._settings_field = settings_field
        self._settings_index = settings_index
        self._modbus_register = modbus_register
        # Zuletzt erfolgreich gesetzte (bzw. wiederhergestellte) Option
        self._selected_option: str | None = None

        self._attr_translation_key = translation_key
        if display_name is not None:
            self._attr_name = display_name
        self._attr_unique_id = f"{DOMAIN}_{entity_name}_{unique_suffix}_select"
        self._attr_options = list(options.keys())

    # ------------------------------------------------------------------
    # HA lifecycle
    # ------------------------------------------------------------------

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state in self._options:
            self._selected_option = last_state.state
        self.async_on_remove(
            self.coordinator.async_add_listener(self.async_write_ha_state)
        )
        if self._settings is not None:
            self.async_on_remove(
                self._settings.async_add_listener(self.async_write_ha_state)
            )

    @property
    def should_poll(self) -> bool:
        return False

    # ------------------------------------------------------------------
    # Werte
    # ------------------------------------------------------------------

    def _settings_option(self) -> str | None:
        """Eingestellte Option laut Modbus oder None."""
        if self._settings is None or self._settings_field is None:
            return None
        value = self._settings.value(self._settings_field, self._settings_index)
        if value is None:
            return None
        for option, api_value in self._options.items():
            if api_value == value:
                return option
        return None

    def _fallback_option(self) -> str | None:
        return self._selected_option

    @property
    def current_option(self) -> str | None:
        option = self._settings_option()
        if option is not None:
            return option
        return self._fallback_option()

    @property
    def assumed_state(self) -> bool:
        return self._settings_option() is None

    async def _async_write(self, value: int) -> None:
        raise NotImplementedError

    async def async_select_option(self, option: str) -> None:
        """Sendet die gewählte Option an den Kessel."""
        if option not in self._options:
            _LOGGER.error(
                "Ungültige Option '%s' für %s – erlaubt: %s",
                option, self.entity_id, list(self._options.keys()),
            )
            return
        try:
            await self._async_write(self._options[option])
        except GuntamagicWriteError as err:
            _LOGGER.error(
                "Fehler beim Setzen von %s=%s: %s", self.entity_id, option, err
            )
            return

        self._selected_option = option
        self.async_write_ha_state()

        # Koordinatoren aktualisieren, damit der gelesene Wert sofort stimmt
        if self._settings is not None:
            await self._settings.async_request_refresh()
        await self.coordinator.async_request_refresh()

    # ------------------------------------------------------------------
    # Geräteinformation
    # ------------------------------------------------------------------

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._entry.entry_id)},
            name=self._entity_name,
            manufacturer="Guntamatic",
            model=self._entry.data.get(CONF_MAPPING, "Unbekannt"),
            sw_version="1.0",
        )


class GuntamagicProgramSelect(GuntamagicSelectBase):
    """Select-Entität für Reglerprogramm oder Heizkreisprogramm."""

    def __init__(
        self,
        coordinator,
        entry,
        entity_name: str,
        translation_key: str,
        display_name: str | None,
        options: dict[str, int],
        syn: str,
        register_id: str | None,
        read_back: bool = True,
        settings: GuntamagicSettingsCoordinator | None = None,
        settings_field: str | None = None,
        settings_index: int | None = None,
        modbus_register: int | None = None,
    ) -> None:
        super().__init__(
            coordinator=coordinator,
            entry=entry,
            entity_name=entity_name,
            translation_key=translation_key,
            display_name=display_name,
            options=options,
            unique_suffix=syn,
            settings=settings,
            settings_field=settings_field,
            settings_index=settings_index,
            modbus_register=modbus_register,
        )
        self._syn = syn
        self._register_id = register_id
        # True: der Web-Datenwert ist das eingestellte Programm (Reglerprogramm)
        self._read_back = read_back

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success

    def _device_raw_value(self) -> object | None:
        if not self.coordinator.data or self._register_id is None:
            return None
        return self.coordinator.data.get(self._register_id)

    def _device_option(self) -> str | None:
        option = _api_value_to_option(self._device_raw_value())
        if option is not None and option in self._options:
            return option
        return None

    def _fallback_option(self) -> str | None:
        if self._read_back:
            return self._device_option()
        # Gerät liefert nur den Betriebszustand: gesetzten Wert anzeigen
        return self._selected_option

    @property
    def extra_state_attributes(self) -> dict[str, object] | None:
        raw = self._device_raw_value()
        if raw is None:
            return None
        return {"device_value": raw}

    async def _async_write(self, value: int) -> None:
        await async_write_setting(
            self.coordinator.hass,
            self._entry,
            value,
            syn=self._syn,
            settings=self._settings,
            register=self._modbus_register,
        )


class GuntamagicBoilerReleaseSelect(GuntamagicSelectBase):
    """Kesselfreigabe (AUTO / AUS / DAUER), über Modbus."""

    def __init__(
        self,
        coordinator,
        entry,
        entity_name: str,
        settings: GuntamagicSettingsCoordinator,
    ) -> None:
        super().__init__(
            coordinator=coordinator,
            entry=entry,
            entity_name=entity_name,
            translation_key="boiler_release_select",
            display_name=None,
            options=dict(BOILER_RELEASE_OPTIONS),
            unique_suffix="boiler_release",
            settings=settings,
            settings_field="boiler_release",
            modbus_register=REG_BOILER_RELEASE,
        )

    @property
    def available(self) -> bool:
        return self._settings_option() is not None

    async def _async_write(self, value: int) -> None:
        # Die Web-Synonyme (PK002 / K0010) gelten nicht für alle Geräte –
        # beim BMK lehnt die Steuerung sie ab. Modbus funktioniert überall.
        await async_write_setting(
            self.coordinator.hass,
            self._entry,
            value,
            syn=None,
            settings=self._settings,
            register=self._modbus_register,
        )

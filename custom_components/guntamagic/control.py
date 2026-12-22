"""Gemeinsames Schreiben von Einstellungen (Web-Schnittstelle oder Modbus)."""
from __future__ import annotations

import logging

import aiohttp

from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import CONF_IP_ADDRESS, CONF_KEY
from .modbus import GuntamagicSettingsCoordinator, GuntamaticModbusError

_LOGGER = logging.getLogger(__name__)


class GuntamagicWriteError(Exception):
    """Eine Einstellung konnte nicht geschrieben werden."""


async def _async_http_parset(hass, entry, syn: str, value: int) -> None:
    ip = entry.data[CONF_IP_ADDRESS]
    key = entry.data[CONF_KEY]
    url = f"http://{ip}/ext/parset.cgi?syn={syn}&value={value}&key={key}"
    session = async_get_clientsession(hass)
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status != 200:
                raise GuntamagicWriteError(f"HTTP {resp.status}")
            result = await resp.json(content_type=None)
    except GuntamagicWriteError:
        raise
    except Exception as err:  # noqa: BLE001
        raise GuntamagicWriteError(f"Verbindungsfehler: {err}") from err

    if isinstance(result, dict) and "err" in result:
        raise GuntamagicWriteError(str(result["err"]))
    _LOGGER.debug("%s=%s gesetzt: %s", syn, value, result)


async def async_write_setting(
    hass,
    entry,
    value: int,
    *,
    syn: str | None,
    settings: GuntamagicSettingsCoordinator | None,
    register: int | None,
) -> None:
    """Schreibt einen Wert über die Web-Schnittstelle, ersatzweise über Modbus.

    Die Web-Schnittstelle (parset.cgi) ist der dokumentierte Weg für alle
    Geräte. Manche Werte (z. B. die Kesselfreigabe beim BMK) lassen sich dort
    nicht setzen; dann wird – sofern verfügbar – das Modbus-Register
    geschrieben.
    """
    http_error: GuntamagicWriteError | None = None
    if syn is not None:
        try:
            await _async_http_parset(hass, entry, syn, value)
        except GuntamagicWriteError as err:
            http_error = err
        else:
            return

    if settings is not None and register is not None:
        try:
            await settings.client.write_register(register, value)
        except GuntamaticModbusError as err:
            raise GuntamagicWriteError(
                f"Web: {http_error}; Modbus: {err}" if http_error else str(err)
            ) from err
        return

    raise http_error or GuntamagicWriteError("Kein Schreibweg verfügbar")

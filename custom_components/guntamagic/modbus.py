"""Minimaler Modbus/TCP-Client für die Guntamatic-Einstellungsregister.

Die Web-Schnittstelle (daqdata.cgi) liefert für Reglerprogramm und
Heizkreise nur den aktuellen Zustand (z. B. HEIZEN, BOILER, ABTAUEN),
nicht das eingestellte Programm. Laut Guntamatic-Schnittstellen-
beschreibung (WEB/HTTP MODBUS/TCP) lassen sich die Einstellungen über
Modbus/TCP (Port 502) mit Funktion 03 lesen und mit Funktion 06 schreiben:

    0x0200          Reglerprogramm
    0x0202          Kesselfreigabe (0 AUTO, 1 AUS, 2 DAUER)
    0x0210 + n      Heizkreisprogramm HK n (0 AUS, 1 NORMAL, 2 HEIZEN, 3 ABSENKEN)
    0x0230 + n      Warmwasser-Nachladung WW n (0 NORMAL, 1 NACHLADEN)
    0x0240 + n      Zusatz-Warmwasser-Nachladung ZWW n (0 NORMAL, 1 NACHLADEN)

Vor dem Zugriff wird der Schlüssel als ASCII mit Funktion 16 ab Adresse
0x0100 geschrieben (mit 0x0000 abgeschlossen). Die Steuerung erlaubt nur
eine Modbus-Verbindung gleichzeitig; deshalb wird jede Abfrage in einer
kurzen Verbindung erledigt und danach sofort geschlossen.
"""
from __future__ import annotations

import asyncio
import logging
import struct
from datetime import timedelta

from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

_LOGGER = logging.getLogger(__name__)

MODBUS_PORT = 502
MODBUS_TIMEOUT = 5
SETTINGS_SCAN_INTERVAL = timedelta(seconds=60)

REG_KEY = 0x0100
REG_PROGRAM = 0x0200
REG_BOILER_RELEASE = 0x0202
REG_HC_PROGRAM = 0x0210
REG_DHW_RELOAD = 0x0230
REG_ADD_DHW_RELOAD = 0x0240

HC_COUNT = 9
DHW_COUNT = 3

# Ein Lock pro Gerät: die Steuerung akzeptiert nur eine Modbus-Verbindung.
_LOCKS: dict[str, asyncio.Lock] = {}


class GuntamaticModbusError(Exception):
    """Fehler bei der Modbus-Kommunikation."""


def _lock_for(host: str) -> asyncio.Lock:
    lock = _LOCKS.get(host)
    if lock is None:
        lock = _LOCKS[host] = asyncio.Lock()
    return lock


def build_key_payload(key: str) -> bytes:
    """Schlüssel als ASCII, auf gerade Länge gebracht und mit 0x0000 abgeschlossen."""
    raw = key.strip().encode("ascii")
    if len(raw) % 2:
        raw += b"\x00"
    return raw + b"\x00\x00"


class _Connection:
    """Eine einzelne Modbus/TCP-Verbindung."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._reader = reader
        self._writer = writer
        self._tid = 0

    async def request(self, pdu: bytes) -> bytes:
        self._tid = (self._tid + 1) & 0xFFFF
        self._writer.write(struct.pack(">HHHB", self._tid, 0, len(pdu) + 1, 0) + pdu)
        await self._writer.drain()
        header = await self._reader.readexactly(7)
        tid, _proto, length, _unit = struct.unpack(">HHHB", header)
        body = await self._reader.readexactly(length - 1)
        if tid != self._tid:
            raise GuntamaticModbusError(f"Unerwartete Transaktionsnummer {tid}")
        if body[0] & 0x80:
            raise GuntamaticModbusError(
                f"Modbus-Ausnahme {body[1] if len(body) > 1 else '?'} "
                f"für Funktion {body[0] & 0x7F}"
            )
        if body[0] != pdu[0]:
            raise GuntamaticModbusError(f"Unerwarteter Funktionscode {body[0]}")
        return body

    async def login(self, key: str) -> None:
        payload = build_key_payload(key)
        count = len(payload) // 2
        await self.request(
            struct.pack(">BHHB", 16, REG_KEY, count, len(payload)) + payload
        )

    async def read(self, address: int, count: int) -> list[int]:
        body = await self.request(struct.pack(">BHH", 3, address, count))
        byte_count = body[1]
        if byte_count != count * 2:
            raise GuntamaticModbusError(
                f"Falsche Datenlänge {byte_count} beim Lesen von {address:#06x}"
            )
        return list(struct.unpack(f">{count}H", body[2 : 2 + byte_count]))

    async def write(self, address: int, value: int) -> None:
        await self.request(struct.pack(">BHH", 6, address, value))

    async def close(self) -> None:
        self._writer.close()
        try:
            await self._writer.wait_closed()
        except Exception:  # noqa: BLE001 - Schließen darf nie fehlschlagen
            pass


class GuntamaticModbusClient:
    """Liest und schreibt die Einstellungsregister über Modbus/TCP."""

    def __init__(self, host: str, key: str, port: int = MODBUS_PORT) -> None:
        self.host = host
        self.port = port
        self._key = key

    async def _run(self, func):
        async with _lock_for(self.host):
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port), MODBUS_TIMEOUT
                )
            except (OSError, asyncio.TimeoutError) as err:
                raise GuntamaticModbusError(
                    f"Keine Modbus-Verbindung zu {self.host}:{self.port}: {err}"
                ) from err
            conn = _Connection(reader, writer)
            try:
                await asyncio.wait_for(conn.login(self._key), MODBUS_TIMEOUT)
                return await asyncio.wait_for(func(conn), MODBUS_TIMEOUT * 3)
            except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError) as err:
                raise GuntamaticModbusError(f"Modbus-Fehler bei {self.host}: {err}") from err
            finally:
                await conn.close()

    async def read_settings(self) -> dict[str, object]:
        """Liest alle Einstellungen. Nicht lesbare Bereiche werden zu None."""

        async def _read(conn: _Connection) -> dict[str, object]:
            async def optional(address: int, count: int) -> list[int] | None:
                try:
                    return await conn.read(address, count)
                except GuntamaticModbusError as err:
                    _LOGGER.debug("Register %#06x nicht lesbar: %s", address, err)
                    return None

            program = await conn.read(REG_PROGRAM, 1)
            release = await optional(REG_BOILER_RELEASE, 1)
            return {
                "program": program[0],
                "boiler_release": release[0] if release else None,
                "hc_program": await optional(REG_HC_PROGRAM, HC_COUNT),
                "dhw_reload": await optional(REG_DHW_RELOAD, DHW_COUNT),
                "add_dhw_reload": await optional(REG_ADD_DHW_RELOAD, DHW_COUNT),
            }

        return await self._run(_read)

    async def write_register(self, address: int, value: int) -> None:
        """Schreibt einen einzelnen Einstellungswert."""

        async def _write(conn: _Connection) -> None:
            await conn.write(address, value)

        await self._run(_write)


class GuntamagicSettingsCoordinator(DataUpdateCoordinator):
    """Fragt die eingestellten Programme regelmäßig per Modbus ab."""

    def __init__(self, hass, client: GuntamaticModbusClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name="guntamagic_settings",
            update_interval=SETTINGS_SCAN_INTERVAL,
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, object]:
        try:
            return await self.client.read_settings()
        except GuntamaticModbusError as err:
            raise UpdateFailed(str(err)) from err

    def value(self, field: str, index: int | None = None) -> int | None:
        """Gibt einen gelesenen Wert zurück oder None, wenn unbekannt."""
        if not self.last_update_success or not self.data:
            return None
        value = self.data.get(field)
        if index is None:
            return value if isinstance(value, int) else None
        if isinstance(value, list) and index < len(value):
            return value[index]
        return None

"""
Tests für die Guntamagic Integration.
Prüft dass alle name_keys in den Mapping-Dateien in allen Sprachdateien übersetzt sind.
Prüft außerdem die Select-Logik (Programm-Auswahl).
"""
import json
import os
import sys
import types
import pytest

# Pfade relativ zur Testdatei
INTEGRATION_DIR = os.path.join(os.path.dirname(__file__), "..", "custom_components", "guntamagic")
TRANSLATIONS_DIR = os.path.join(INTEGRATION_DIR, "translations")

MAPPING_FILES = [
    "modbus_mapping_biostar.json",
    "modbus_mapping_bmk.json",
    "modbus_mapping_bmk_hybrid.json",
    "modbus_mapping_bmk_vario.json",
    "modbus_mapping_powerchip.json",
]

LANGUAGE_FILES = ["de.json", "en.json", "it.json", "fr.json"]


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def get_all_name_keys():
    """Sammelt alle name_keys aus allen Mapping-Dateien."""
    keys = {}
    for mapping_file in MAPPING_FILES:
        path = os.path.join(INTEGRATION_DIR, mapping_file)
        mapping = load_json(path)
        for reg, details in mapping.items():
            key = details.get("name_key")
            if key:
                if key not in keys:
                    keys[key] = []
                keys[key].append(mapping_file)
    return keys


def get_translated_keys(lang_file):
    """Liest alle übersetzten Keys aus einer Sprachdatei."""
    path = os.path.join(TRANSLATIONS_DIR, lang_file)
    data = load_json(path)
    return set(data.get("entity", {}).get("sensor", {}).keys())


class TestMappingFiles:

    def test_all_mapping_files_exist(self):
        """Alle Mapping-Dateien müssen vorhanden sein."""
        for mapping_file in MAPPING_FILES:
            path = os.path.join(INTEGRATION_DIR, mapping_file)
            assert os.path.exists(path), f"Mapping-Datei fehlt: {mapping_file}"

    def test_all_language_files_exist(self):
        """Alle Sprachdateien müssen vorhanden sein."""
        for lang_file in LANGUAGE_FILES:
            path = os.path.join(TRANSLATIONS_DIR, lang_file)
            assert os.path.exists(path), f"Sprachdatei fehlt: {lang_file}"

    def test_mapping_files_valid_json(self):
        """Alle Mapping-Dateien müssen valides JSON sein."""
        for mapping_file in MAPPING_FILES:
            path = os.path.join(INTEGRATION_DIR, mapping_file)
            try:
                load_json(path)
            except json.JSONDecodeError as e:
                pytest.fail(f"Ungültiges JSON in {mapping_file}: {e}")

    def test_language_files_valid_json(self):
        """Alle Sprachdateien müssen valides JSON sein."""
        for lang_file in LANGUAGE_FILES:
            path = os.path.join(TRANSLATIONS_DIR, lang_file)
            try:
                load_json(path)
            except json.JSONDecodeError as e:
                pytest.fail(f"Ungültiges JSON in {lang_file}: {e}")

    def test_all_mappings_have_index(self):
        """Jeder Mapping-Eintrag muss ein 'index'-Feld haben."""
        for mapping_file in MAPPING_FILES:
            path = os.path.join(INTEGRATION_DIR, mapping_file)
            mapping = load_json(path)
            for reg, details in mapping.items():
                assert "index" in details, (
                    f"Fehlendes 'index'-Feld in {mapping_file}, Register {reg}"
                )

    def test_all_mappings_have_name_key(self):
        """Jeder Mapping-Eintrag muss ein 'name_key'-Feld haben."""
        for mapping_file in MAPPING_FILES:
            path = os.path.join(INTEGRATION_DIR, mapping_file)
            mapping = load_json(path)
            for reg, details in mapping.items():
                assert "name_key" in details, (
                    f"Fehlendes 'name_key'-Feld in {mapping_file}, Register {reg}"
                )

    def test_no_duplicate_indices_per_mapping(self):
        """Innerhalb einer Mapping-Datei darf kein Index doppelt vorkommen."""
        for mapping_file in MAPPING_FILES:
            path = os.path.join(INTEGRATION_DIR, mapping_file)
            mapping = load_json(path)
            indices = [details["index"] for details in mapping.values() if "index" in details]
            duplicates = [i for i in set(indices) if indices.count(i) > 1]
            assert not duplicates, (
                f"Doppelte Indices in {mapping_file}: {duplicates}"
            )

    @pytest.mark.parametrize("lang_file", LANGUAGE_FILES)
    def test_all_name_keys_translated(self, lang_file):
        """Alle name_keys müssen in jeder Sprachdatei übersetzt sein."""
        all_keys = get_all_name_keys()
        translated = get_translated_keys(lang_file)

        missing = {
            key: mappings
            for key, mappings in all_keys.items()
            if key not in translated
        }

        assert not missing, (
            f"Fehlende Übersetzungen in {lang_file}:\n" +
            "\n".join(f"  '{k}' (verwendet in: {', '.join(v)})" for k, v in sorted(missing.items()))
        )

    @pytest.mark.parametrize("lang_file", LANGUAGE_FILES)
    def test_no_empty_translations(self, lang_file):
        """Kein übersetzter Name darf leer sein."""
        path = os.path.join(TRANSLATIONS_DIR, lang_file)
        data = load_json(path)
        sensors = data.get("entity", {}).get("sensor", {})

        empty = [key for key, val in sensors.items() if not val.get("name", "").strip()]
        assert not empty, (
            f"Leere Übersetzungen in {lang_file}: {empty}"
        )


# ---------------------------------------------------------------------------
# Hilfsfunktionen, die select.py-Logik ohne HA-Import prüfen
# ---------------------------------------------------------------------------

# Direkt die Konstanten aus select.py importieren ohne homeassistant-Abhängigkeit
def _load_select_module():
    """Lädt select.py direkt per Dateipfad, ohne guntamagic/__init__.py auszuführen."""
    import types
    import importlib.util

    # Minimale Mocks für homeassistant-Module, die select.py direkt importiert
    for mod_name in [
        "homeassistant",
        "homeassistant.components",
        "homeassistant.components.select",
        "homeassistant.helpers",
        "homeassistant.helpers.aiohttp_client",
        "homeassistant.helpers.entity",
        "homeassistant.helpers.restore_state",
        "homeassistant.helpers.update_coordinator",
    ]:
        if mod_name not in sys.modules:
            sys.modules[mod_name] = types.ModuleType(mod_name)

    sys.modules["homeassistant.components.select"].SelectEntity = type(
        "SelectEntity", (), {}
    )
    sys.modules["homeassistant.helpers.entity"].DeviceInfo = dict
    sys.modules["homeassistant.helpers.restore_state"].RestoreEntity = type(
        "RestoreEntity", (), {}
    )
    sys.modules["homeassistant.helpers.aiohttp_client"].async_get_clientsession = lambda hass: None
    sys.modules["homeassistant.helpers.update_coordinator"].DataUpdateCoordinator = object
    sys.modules["homeassistant.helpers.update_coordinator"].UpdateFailed = Exception

    # aiohttp mock
    if "aiohttp" not in sys.modules:
        sys.modules["aiohttp"] = types.ModuleType("aiohttp")
        sys.modules["aiohttp"].ClientTimeout = lambda **kw: None

    # const.py direkt laden und als guntamagic.const registrieren
    const_path = os.path.join(INTEGRATION_DIR, "const.py")
    const_spec = importlib.util.spec_from_file_location("guntamagic.const", const_path)
    const_mod = importlib.util.module_from_spec(const_spec)
    const_spec.loader.exec_module(const_mod)
    sys.modules["guntamagic.const"] = const_mod

    # guntamagic.sensor: nur load_mapping wird benötigt
    sensor_stub = types.ModuleType("guntamagic.sensor")
    def load_mapping(path):
        import json
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    sensor_stub.load_mapping = load_mapping
    sensor_stub.GuntamagicDataUpdateCoordinator = object
    sys.modules["guntamagic.sensor"] = sensor_stub

    # Leeres guntamagic-Package-Stub (verhindert __init__.py-Ausführung)
    if "guntamagic" not in sys.modules:
        sys.modules["guntamagic"] = types.ModuleType("guntamagic")

    # modbus.py und control.py direkt laden (von select.py importiert)
    for sub in ("modbus", "control"):
        sub_path = os.path.join(INTEGRATION_DIR, f"{sub}.py")
        sub_spec = importlib.util.spec_from_file_location(f"guntamagic.{sub}", sub_path)
        sub_mod = importlib.util.module_from_spec(sub_spec)
        sys.modules[f"guntamagic.{sub}"] = sub_mod
        sub_spec.loader.exec_module(sub_mod)

    # select.py direkt laden
    select_path = os.path.join(INTEGRATION_DIR, "select.py")
    spec = importlib.util.spec_from_file_location("guntamagic.select", select_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["guntamagic.select"] = mod
    spec.loader.exec_module(mod)
    return mod


_SELECT = None


def _get_select():
    global _SELECT
    if _SELECT is None:
        _SELECT = _load_select_module()
    return _SELECT


class TestSelectConstants:
    """Prüft die Konstanten und Hilfsfunktionen des Select-Moduls."""

    def test_program_options_values(self):
        """Reglerprogramm-Werte lt. Dokumentation."""
        sel = _get_select()
        assert sel.PROGRAM_OPTIONS["off"]       == 0
        assert sel.PROGRAM_OPTIONS["normal"]    == 1
        assert sel.PROGRAM_OPTIONS["hot_water"] == 2
        assert sel.PROGRAM_OPTIONS["heating"]   == 3
        assert sel.PROGRAM_OPTIONS["setback"]   == 4
        assert sel.PROGRAM_OPTION_MANUAL["manual"] == 8

    def test_hc_program_options_values(self):
        """Heizkreisprogramm-Werte lt. Dokumentation."""
        sel = _get_select()
        assert sel.HC_PROGRAM_OPTIONS["off"]     == 0
        assert sel.HC_PROGRAM_OPTIONS["normal"]  == 1
        assert sel.HC_PROGRAM_OPTIONS["heating"] == 2
        assert sel.HC_PROGRAM_OPTIONS["setback"] == 3

    def test_hc_syn_format(self):
        """Heizkreis-Synonyme müssen das Format HK{n}01 haben."""
        sel = _get_select()
        for i in range(9):
            assert sel._HC_KEY_TO_SYN[f"program_hc{i}"] == f"HK{i}01"

    @pytest.mark.parametrize("api_val,expected", [
        ("AUS",         "off"),
        ("aus",         "off"),
        ("NORMAL",      "normal"),
        ("NRML",        "normal"),
        ("NORM",        "normal"),
        ("WARMWASSER",  "hot_water"),
        ("WW",          "hot_water"),
        ("WARM",        "hot_water"),
        ("HEIZEN",      "heating"),
        ("HEIZ",        "heating"),
        ("ABSENKEN",    "setback"),
        ("ABSE",        "setback"),
        ("HANDBETRIEB", "manual"),
        ("HAND",        "manual"),
        (None,          None),
        ("",            None),
        ("UNBEKANNT",   None),
    ])
    def test_api_value_to_option(self, api_val, expected):
        """_api_value_to_option muss API-Strings korrekt mappen."""
        sel = _get_select()
        assert sel._api_value_to_option(api_val) == expected

    def test_find_register_id(self):
        """_find_register_id findet den Register-Schlüssel anhand des name_key."""
        sel = _get_select()
        mapping = {
            "69": {"name_key": "program"},
            "70": {"name_key": "program_hc0"},
        }
        assert sel._find_register_id(mapping, "program")     == "69"
        assert sel._find_register_id(mapping, "program_hc0") == "70"
        assert sel._find_register_id(mapping, "missing")     is None


class TestSelectMappingIntegration:
    """Prüft ob Select-Entitäten für die richtigen Kesseltypen erzeugt würden."""

    def _get_name_keys(self, mapping_file: str) -> set[str]:
        path = os.path.join(INTEGRATION_DIR, mapping_file)
        mapping = load_json(path)
        return {v.get("name_key") for v in mapping.values()}

    @pytest.mark.parametrize("mapping_file", [
        "modbus_mapping_biostar.json",
        "modbus_mapping_powerchip.json",
    ])
    def test_program_select_exists(self, mapping_file):
        """Biostar und Powerchip haben 'program' → Reglerprogramm-Select."""
        assert "program" in self._get_name_keys(mapping_file), (
            f"{mapping_file} sollte 'program' enthalten"
        )

    @pytest.mark.parametrize("mapping_file", [
        "modbus_mapping_biostar.json",
        "modbus_mapping_powerchip.json",
    ])
    def test_handbetrieb_allowed(self, mapping_file):
        """Biostar und Powerchip unterstützen HANDBETRIEB."""
        sel = _get_select()
        assert mapping_file in sel.MAPPINGS_WITH_HANDBETRIEB

    @pytest.mark.parametrize("mapping_file", [
        "modbus_mapping_bmk.json",
        "modbus_mapping_bmk_hybrid.json",
        "modbus_mapping_bmk_vario.json",
    ])
    def test_handbetrieb_not_allowed(self, mapping_file):
        """BMK-Varianten unterstützen KEIN HANDBETRIEB."""
        sel = _get_select()
        assert mapping_file not in sel.MAPPINGS_WITH_HANDBETRIEB

    @pytest.mark.parametrize("mapping_file,expected_hc_count", [
        ("modbus_mapping_biostar.json",   9),  # program_hc0..8
        ("modbus_mapping_powerchip.json", 9),  # program_hc0..8
    ])
    def test_hc_program_selects_count(self, mapping_file, expected_hc_count):
        """Anzahl der Heizkreis-Selects stimmt mit dem Mapping überein."""
        name_keys = self._get_name_keys(mapping_file)
        hc_keys = [k for k in name_keys if k and k.startswith("program_hc")]
        assert len(hc_keys) == expected_hc_count, (
            f"{mapping_file}: erwartet {expected_hc_count} HK-Selects, "
            f"gefunden {len(hc_keys)}: {hc_keys}"
        )


class TestSelectTranslations:
    """Prüft die Übersetzungen der Select-Entitäten."""

    REQUIRED_PROGRAM_STATES = {"off", "normal", "hot_water", "heating", "setback", "manual"}
    REQUIRED_HC_STATES = {"off", "normal", "heating", "setback"}

    @pytest.mark.parametrize("lang_file", LANGUAGE_FILES)
    def test_select_section_exists(self, lang_file):
        """Jede Sprachdatei muss einen entity.select-Abschnitt haben."""
        path = os.path.join(TRANSLATIONS_DIR, lang_file)
        data = load_json(path)
        assert "select" in data.get("entity", {}), (
            f"Fehlender 'entity.select'-Abschnitt in {lang_file}"
        )

    @pytest.mark.parametrize("lang_file", LANGUAGE_FILES)
    def test_program_select_translation(self, lang_file):
        """program_select muss Name und alle States übersetzen."""
        path = os.path.join(TRANSLATIONS_DIR, lang_file)
        data = load_json(path)
        select = data["entity"]["select"]
        assert "program_select" in select, (
            f"'program_select' fehlt in {lang_file}"
        )
        entry = select["program_select"]
        assert entry.get("name", "").strip(), f"Leerer Name in {lang_file} program_select"
        states = set(entry.get("state", {}).keys())
        assert self.REQUIRED_PROGRAM_STATES == states, (
            f"{lang_file} program_select: erwartet {self.REQUIRED_PROGRAM_STATES}, "
            f"gefunden {states}"
        )

    @pytest.mark.parametrize("lang_file", LANGUAGE_FILES)
    def test_program_hc_select_translation(self, lang_file):
        """program_hc_select muss Name und alle States übersetzen."""
        path = os.path.join(TRANSLATIONS_DIR, lang_file)
        data = load_json(path)
        select = data["entity"]["select"]
        assert "program_hc_select" in select, (
            f"'program_hc_select' fehlt in {lang_file}"
        )
        entry = select["program_hc_select"]
        assert entry.get("name", "").strip(), (
            f"Leerer Name in {lang_file} program_hc_select"
        )
        states = set(entry.get("state", {}).keys())
        assert self.REQUIRED_HC_STATES == states, (
            f"{lang_file} program_hc_select: erwartet {self.REQUIRED_HC_STATES}, "
            f"gefunden {states}"
        )

    @pytest.mark.parametrize("lang_file", LANGUAGE_FILES)
    def test_select_state_values_not_empty(self, lang_file):
        """Kein State-Label darf leer sein."""
        path = os.path.join(TRANSLATIONS_DIR, lang_file)
        data = load_json(path)
        selects = data.get("entity", {}).get("select", {})
        for sel_key, sel_val in selects.items():
            for state_key, label in sel_val.get("state", {}).items():
                assert label.strip(), (
                    f"{lang_file}: leeres Label für {sel_key}.state.{state_key}"
                )

class TestHeatingCircuitSelectState:
    """HK-Programm darf nicht vom Betriebszustand überschrieben werden."""

    def _make(self, read_back, raw):
        sel = _get_select()
        coordinator = types.SimpleNamespace(data={"72": raw}, last_update_success=True)
        return sel.GuntamagicProgramSelect(
            coordinator=coordinator,
            entry=types.SimpleNamespace(data={}),
            entity_name="Test",
            translation_key="program_hc_select",
            display_name="Programm HK 2",
            options=dict(sel.HC_PROGRAM_OPTIONS),
            syn="HK201",
            register_id="72",
            read_back=read_back,
        )

    @pytest.mark.parametrize("raw", ["HEIZEN", "BOILER", "ABTAUEN", "NACHLAUF", "AUS"])
    def test_hc_select_keeps_selected_option(self, raw):
        ent = self._make(read_back=False, raw=raw)
        ent._selected_option = "normal"
        assert ent.current_option == "normal"
        assert ent.extra_state_attributes == {"device_value": raw}

    def test_hc_select_without_selection_is_unknown(self):
        ent = self._make(read_back=False, raw="HEIZEN")
        assert ent.current_option is None

    def test_program_select_reads_device(self):
        ent = self._make(read_back=True, raw="NORMAL")
        assert ent.current_option == "normal"


# ---------------------------------------------------------------------------
# Modbus/TCP: Einstellungen lesen und schreiben (gegen einen Test-Server)
# ---------------------------------------------------------------------------

import asyncio
import struct

TEST_KEY = "2221C5AE387A344F963EFA533881ACCE63AA"


class _FakeGuntamatic:
    """Minimaler Modbus/TCP-Server mit dem Verhalten der Steuerung."""

    def __init__(self, registers, require_key=TEST_KEY):
        self.registers = dict(registers)
        self.require_key = require_key
        self.writes = []

    async def handle(self, reader, writer):
        logged_in = False
        try:
            while True:
                header = await reader.readexactly(7)
                tid, _proto, length, unit = struct.unpack(">HHHB", header)
                pdu = await reader.readexactly(length - 1)
                fc = pdu[0]
                if fc == 16:
                    addr, count, nbytes = struct.unpack(">HHB", pdu[1:6])
                    data = pdu[6:6 + nbytes]
                    logged_in = (
                        addr == 0x0100
                        and data.rstrip(b"\x00").decode() == self.require_key
                        and data.endswith(b"\x00\x00")
                    )
                    resp = struct.pack(">BHH", 16, addr, count)
                elif not logged_in:
                    resp = bytes([fc | 0x80, 2])
                elif fc == 3:
                    addr, count = struct.unpack(">HH", pdu[1:5])
                    regs = [self.registers.get(addr + i) for i in range(count)]
                    if any(r is None for r in regs):
                        resp = bytes([0x83, 2])
                    else:
                        resp = bytes([3, count * 2]) + struct.pack(f">{count}H", *regs)
                elif fc == 6:
                    addr, value = struct.unpack(">HH", pdu[1:5])
                    if addr not in self.registers:
                        resp = bytes([0x86, 2])
                    else:
                        self.registers[addr] = value
                        self.writes.append((addr, value))
                        resp = pdu[:5]
                else:
                    resp = bytes([fc | 0x80, 1])
                writer.write(struct.pack(">HHHB", tid, 0, len(resp) + 1, unit) + resp)
                await writer.drain()
        except asyncio.IncompleteReadError:
            pass
        finally:
            writer.close()


def _device_registers():
    regs = {0x0200: 1, 0x0201: 0, 0x0202: 0}
    regs.update({0x0210 + i: 1 for i in range(9)})
    regs.update({0x0230 + i: 0 for i in range(3)})
    regs.update({0x0240 + i: 0 for i in range(3)})
    return regs


async def _with_server(fake, func):
    server = await asyncio.start_server(fake.handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        return await func(port)
    finally:
        server.close()
        await server.wait_closed()


def _modbus():
    _get_select()
    return sys.modules["guntamagic.modbus"]


class TestModbusClient:

    def test_key_payload_is_terminated(self):
        payload = _modbus().build_key_payload(TEST_KEY)
        assert payload == TEST_KEY.encode() + b"\x00\x00"
        assert len(_modbus().build_key_payload("ABC")) % 2 == 0

    def test_read_settings(self):
        m = _modbus()
        fake = _FakeGuntamatic(_device_registers())
        fake.registers[0x0212] = 3

        async def run(port):
            return await m.GuntamaticModbusClient("127.0.0.1", TEST_KEY, port).read_settings()

        data = asyncio.run(_with_server(fake, run))
        assert data == {
            "program": 1,
            "boiler_release": 0,
            "hc_program": [1, 1, 3, 1, 1, 1, 1, 1, 1],
            "dhw_reload": [0, 0, 0],
            "add_dhw_reload": [0, 0, 0],
        }

    def test_missing_optional_registers_become_none(self):
        m = _modbus()
        regs = {0x0200: 1}
        fake = _FakeGuntamatic(regs)

        async def run(port):
            return await m.GuntamaticModbusClient("127.0.0.1", TEST_KEY, port).read_settings()

        data = asyncio.run(_with_server(fake, run))
        assert data["program"] == 1
        assert data["boiler_release"] is None
        assert data["hc_program"] is None

    def test_wrong_key_raises(self):
        m = _modbus()
        fake = _FakeGuntamatic(_device_registers())

        async def run(port):
            return await m.GuntamaticModbusClient("127.0.0.1", "FALSCH", port).read_settings()

        with pytest.raises(m.GuntamaticModbusError):
            asyncio.run(_with_server(fake, run))

    def test_write_register(self):
        m = _modbus()
        fake = _FakeGuntamatic(_device_registers())

        async def run(port):
            await m.GuntamaticModbusClient("127.0.0.1", TEST_KEY, port).write_register(0x0202, 2)

        asyncio.run(_with_server(fake, run))
        assert fake.writes == [(0x0202, 2)]

    def test_connection_refused_raises(self):
        m = _modbus()

        async def run():
            # Port 1 ist auf localhost nicht offen
            await m.GuntamaticModbusClient("127.0.0.1", TEST_KEY, 1).read_settings()

        with pytest.raises(m.GuntamaticModbusError):
            asyncio.run(run())


class _FakeSettings:
    """Einstellungs-Koordinator mit festen Werten."""

    def __init__(self, data, ok=True):
        self.data = data
        self.last_update_success = ok

    def value(self, field, index=None):
        return _modbus().GuntamagicSettingsCoordinator.value(self, field, index)


class TestSelectWithModbus:

    def _hc(self, raw, settings):
        sel = _get_select()
        coordinator = types.SimpleNamespace(data={"72": raw}, last_update_success=True)
        return sel.GuntamagicProgramSelect(
            coordinator=coordinator,
            entry=types.SimpleNamespace(data={}),
            entity_name="Test",
            translation_key="program_hc_select",
            display_name="Programm HK 2",
            options=dict(sel.HC_PROGRAM_OPTIONS),
            syn="HK201",
            register_id="72",
            read_back=False,
            settings=settings,
            settings_field="hc_program",
            settings_index=2,
            modbus_register=0x0212,
        )

    @pytest.mark.parametrize("value,expected", [(0, "off"), (1, "normal"), (2, "heating"), (3, "setback")])
    def test_hc_reads_configured_program(self, value, expected):
        hc = [1] * 9
        hc[2] = value
        ent = self._hc("BOILER", _FakeSettings({"hc_program": hc}))
        assert ent.current_option == expected
        assert ent.assumed_state is False

    def test_hc_falls_back_when_modbus_fails(self):
        ent = self._hc("HEIZEN", _FakeSettings(None, ok=False))
        ent._selected_option = "setback"
        assert ent.current_option == "setback"
        assert ent.assumed_state is True

    def test_program_prefers_modbus_over_web_value(self):
        sel = _get_select()
        coordinator = types.SimpleNamespace(data={"69": "Normal"}, last_update_success=True)
        ent = sel.GuntamagicProgramSelect(
            coordinator=coordinator,
            entry=types.SimpleNamespace(data={}),
            entity_name="Test",
            translation_key="program_select",
            display_name=None,
            options=dict(sel.PROGRAM_OPTIONS),
            syn="PR001",
            register_id="69",
            read_back=True,
            settings=_FakeSettings({"program": 4}),
            settings_field="program",
            modbus_register=0x0200,
        )
        assert ent.current_option == "setback"

    @pytest.mark.parametrize("value,expected", [(0, "auto"), (1, "off"), (2, "continuous")])
    def test_boiler_release(self, value, expected):
        sel = _get_select()
        ent = sel.GuntamagicBoilerReleaseSelect(
            coordinator=types.SimpleNamespace(data={}, last_update_success=True),
            entry=types.SimpleNamespace(data={}),
            entity_name="Test",
            settings=_FakeSettings({"boiler_release": value}),
        )
        assert ent.current_option == expected
        assert ent.available is True

    def test_boiler_release_unavailable_without_modbus(self):
        sel = _get_select()
        ent = sel.GuntamagicBoilerReleaseSelect(
            coordinator=types.SimpleNamespace(data={}, last_update_success=True),
            entry=types.SimpleNamespace(data={}),
            entity_name="Test",
            settings=_FakeSettings(None, ok=False),
        )
        assert ent.available is False

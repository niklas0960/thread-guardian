"""Coordinator for Thread Monitor."""

from __future__ import annotations
import asyncio
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import (
    area_registry as ar, device_registry as dr,
    entity_registry as er, floor_registry as fr,
)
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_AUTO_HEAL, CONF_BATTERY_THRESHOLD, CONF_COOLDOWN, CONF_NOTIFY_SERVICE,
    CONF_OFFLINE_WAIT, CONF_OTBR_ENABLED, CONF_OTBR_SLUG, CONF_OTBR_WAIT,
    CONF_STAGE2_WAIT, CONF_ZOMBIE_HOURS, DEFAULT_AUTO_HEAL,
    DEFAULT_BATTERY_THRESHOLD, DEFAULT_COOLDOWN, DEFAULT_NOTIFY_SERVICE,
    DEFAULT_OFFLINE_WAIT, DEFAULT_OTBR_ENABLED, DEFAULT_OTBR_SLUG,
    DEFAULT_OTBR_WAIT, DEFAULT_STAGE2_WAIT, DEFAULT_ZOMBIE_HOURS,
    DOMAIN, STORAGE_KEY, STORAGE_VERSION,
)

_LOGGER = logging.getLogger(__name__)
MONITORED_DOMAINS = ("climate", "binary_sensor", "sensor")
OPENING_CLASSES = ("door", "window", "opening", "garage_door")


def _short_name(name: str) -> str:
    return (
        name.replace(" radiator thermostat", " Heizung")
        .replace(" door/window sensor", " Tür/Fenster")
        .replace(" door sensor", " Tür")
        .replace(" window sensor", " Fenster")
        .replace(" air quality monitor", " Luft")
    )


def _floor_sort_key(floor_obj: fr.FloorEntry | None, floor_name: str) -> tuple[int, str]:
    if floor_obj is not None and floor_obj.level is not None:
        return (floor_obj.level, floor_name)
    low = floor_name.lower()
    if "erdgeschoss" in low or low.startswith(("0", "eg")):
        return (0, floor_name)
    if "1." in low or "1 " in low:
        return (1, floor_name)
    if "2." in low or "2 " in low:
        return (2, floor_name)
    if floor_name == "Ohne Etage":
        return (99, floor_name)
    return (50, floor_name)


class ThreadGuardianCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Manage Matter/Thread telemetry and automatic self-healing."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=timedelta(seconds=60))
        self.entry = entry
        self._store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._healing_count: int = 0
        self._last_healing: datetime | None = None
        self._status_text: str = "Alles stabil"
        self._offline_since: datetime | None = None
        self._heal_task: asyncio.Task | None = None

    def _opt(self, key: str, default: Any) -> Any:
        return self.entry.options.get(key, self.entry.data.get(key, default))

    async def async_load_storage(self) -> None:
        stored = await self._store.async_load()
        if isinstance(stored, dict):
            self._healing_count = int(stored.get("healing_count", 0))
            last_iso = stored.get("last_healing")
            if last_iso:
                self._last_healing = dt_util.parse_datetime(last_iso)
            self._status_text = str(stored.get("status_text", "Alles stabil"))

    async def _async_save_storage(self) -> None:
        await self._store.async_save({
            "healing_count": self._healing_count,
            "last_healing": self._last_healing.isoformat() if self._last_healing else None,
            "status_text": self._status_text,
        })

    def async_shutdown(self) -> None:
        if self._heal_task and not self._heal_task.done():
            self._heal_task.cancel()

    def _collect_telemetry(self) -> dict[str, Any]:
        matter_entry_ids = {e.entry_id for e in self.hass.config_entries.async_entries("matter")}
        ent_reg = er.async_get(self.hass)
        dev_reg = dr.async_get(self.hass)
        area_reg = ar.async_get(self.hass)
        floor_reg = fr.async_get(self.hass)

        by_device: dict[str, list[er.RegistryEntry]] = {}
        for entity in ent_reg.entities.values():
            if entity.config_entry_id in matter_entry_ids and entity.disabled_by is None and entity.device_id:
                by_device.setdefault(entity.device_id, []).append(entity)

        now_utc = dt_util.utcnow()
        zombie_limit = now_utc - timedelta(hours=int(self._opt(CONF_ZOMBIE_HOURS, DEFAULT_ZOMBIE_HOURS)))
        bat_threshold = int(self._opt(CONF_BATTERY_THRESHOLD, DEFAULT_BATTERY_THRESHOLD))

        total_devices = online_devices = ghost_entities = 0
        offline_devices, frozen_sensors, low_batteries, matter_climates = [], [], [], []
        battery_rows: list[tuple[str, str]] = []
        tree: dict[tuple[int, str], dict[str, list[tuple[str, str, str]]]] = {}

        for dev_id, entities in by_device.items():
            total_devices += 1
            device = dev_reg.async_get(dev_id)
            raw_name = (device.name_by_user or device.name) if device else dev_id
            dev_name = _short_name(raw_name)

            area = area_reg.async_get_area(device.area_id) if (device and device.area_id) else None
            area_name = area.name if area else "Ohne Raum"
            floor = floor_reg.async_get_floor(area.floor_id) if (area and area.floor_id) else None
            floor_name = floor.name if floor else "Ohne Etage"
            floor_key = _floor_sort_key(floor, floor_name)

            live = dead = 0
            bat_pct: int | None = None
            bat_volt: float | None = None
            info_parts: list[str] = []

            for ent in entities:
                if ent.domain not in MONITORED_DOMAINS:
                    continue
                st = self.hass.states.get(ent.entity_id)
                if st is None:
                    continue
                val = st.state
                if val in ("unavailable", "unknown", "none"):
                    dead += 1
                    continue

                live += 1
                dc = st.attributes.get("device_class")
                if ent.domain == "climate":
                    matter_climates.append(ent.entity_id)
                    target = st.attributes.get("temperature")
                    info_parts.append(f"🌡️ {target}°C" if target is not None else val)
                elif ent.domain == "binary_sensor":
                    if dc in OPENING_CLASSES:
                        info_parts.append("🚪 Offen" if val == "on" else "🔒 Zu")
                elif dc == "temperature":
                    info_parts.append(f"{round(float(val), 1)} °C")
                elif dc == "humidity":
                    info_parts.append(f"{round(float(val))} % rF")
                elif dc == "carbon_dioxide":
                    info_parts.append(f"💨 {round(float(val))} ppm")
                elif dc == "pm25":
                    info_parts.append(f"🌫️ {round(float(val))} µg")
                elif dc == "battery":
                    try:
                        bat_pct = round(float(val))
                    except ValueError:
                        pass
                elif dc == "voltage":
                    try:
                        bat_volt = round(float(val), 2)
                    except ValueError:
                        pass

                if dc in ("temperature", "humidity") and st.last_updated < zombie_limit:
                    if dev_name not in frozen_sensors:
                        frozen_sensors.append(dev_name)

            if live > 0:
                online_devices += 1
                ghost_entities += dead
                icon = "🟢"
            else:
                offline_devices.append(dev_name)
                icon = "🔴"

            if bat_pct is not None:
                if bat_pct < bat_threshold:
                    low_batteries.append(f"{dev_name} ({bat_pct}%)")
                b_icon = "🔴" if bat_pct < bat_threshold else ("🟡" if bat_pct < 40 else "🟢")
                v_txt = f"{bat_volt} V" if bat_volt is not None else "–"
                battery_rows.append((area_name, f"| {b_icon} {dev_name} | {area_name} | {bat_pct} % | {v_txt} |"))

            if bat_pct is not None:
                info_parts.append(f"🔋 {bat_pct}%")
            unique_info = list(dict.fromkeys(info_parts))
            vals = " · ".join(unique_info) if unique_info else "Verbunden"
            tree.setdefault(floor_key, {}).setdefault(area_name, []).append((dev_name, icon, vals))

        health_pct = round((online_devices / total_devices) * 100) if total_devices > 0 else 100

        bat_table = "| Gerät | Raum | Akku | Volt |\n| :--- | :--- | :---: | :---: |\n"
        if battery_rows:
            bat_table += "\n".join(row for _, row in sorted(battery_rows, key=lambda x: (x[0], x[1])))
        else:
            bat_table = "Keine Batteriedaten vorhanden."

        floor_blocks: list[str] = []
        for f_key in sorted(tree.keys()):
            _, f_name = f_key
            floor_blocks.append(f"### 🏢 {f_name}")
            floor_blocks.append("| Raum | Gerät | Live-Werte |")
            floor_blocks.append("| :--- | :--- | :--- |")
            for a_name in sorted(tree[f_key].keys()):
                for d_name, icon, vals in sorted(tree[f_key][a_name]):
                    floor_blocks.append(f"| {a_name} | {icon} {d_name} | {vals} |")
            floor_blocks.append("")

        return {
            "health_pct": health_pct,
            "devices_total": total_devices,
            "devices_online": online_devices,
            "offline_devices": sorted(offline_devices),
            "ghost_entities": ghost_entities,
            "frozen_sensors": sorted(frozen_sensors),
            "low_batteries": sorted(low_batteries),
            "battery_report": bat_table,
            "floor_summary": "\n".join(floor_blocks) if floor_blocks else "Keine Geräte gefunden.",
            "matter_climates": matter_climates,
            "status_text": self._status_text,
            "healing_count": self._healing_count,
            "last_healing": self._last_healing,
        }

    async def async_disable_ghosts(self) -> int:
        """Disable duplicate unavailable twin entities without deleting anything."""
        matter_entry_ids = {e.entry_id for e in self.hass.config_entries.async_entries("matter")}
        ent_reg = er.async_get(self.hass)
        by_device: dict[str, list[er.RegistryEntry]] = {}

        for entity in ent_reg.entities.values():
            if entity.config_entry_id in matter_entry_ids and entity.disabled_by is None and entity.device_id:
                by_device.setdefault(entity.device_id, []).append(entity)

        disabled_count = 0
        for entities in by_device.values():
            groups: dict[tuple[str, str], list[tuple[er.RegistryEntry, bool]]] = {}
            for ent in entities:
                st = self.hass.states.get(ent.entity_id)
                is_live = st is not None and st.state not in ("unavailable", "unknown", "none")
                key = (ent.domain, str(ent.original_name or ent.translation_key or ent.original_device_class or ent.entity_id))
                groups.setdefault(key, []).append((ent, is_live))

            for items in groups.values():
                if any(live for _, live in items) and any(not live for _, live in items):
                    for ent, live in items:
                        if not live:
                            ent_reg.async_update_entity(ent.entity_id, disabled_by=er.RegistryEntryDisabler.USER)
                            disabled_count += 1

        if disabled_count > 0:
            await self._set_status(f"{disabled_count} Geister-Duplikate sauber ausgeblendet")
        else:
            self.async_set_updated_data(self._collect_telemetry())
        return disabled_count

    async def _async_update_data(self) -> dict[str, Any]:
        data = self._collect_telemetry()
        now_utc = dt_util.utcnow()
        healing_active = self._heal_task is not None and not self._heal_task.done()

        if data["offline_devices"]:
            if self._offline_since is None:
                self._offline_since = now_utc
            if not healing_active and bool(self._opt(CONF_AUTO_HEAL, DEFAULT_AUTO_HEAL)):
                wait_td = timedelta(minutes=int(self._opt(CONF_OFFLINE_WAIT, DEFAULT_OFFLINE_WAIT)))
                cooldown_td = timedelta(minutes=int(self._opt(CONF_COOLDOWN, DEFAULT_COOLDOWN)))
                cooldown_ok = self._last_healing is None or (now_utc - self._last_healing) >= cooldown_td
                if (now_utc - self._offline_since) >= wait_td and cooldown_ok:
                    self._heal_task = self.hass.async_create_task(self._async_heal_sequence())
        else:
            self._offline_since = None
            if not healing_active and self._status_text.startswith(("Stufe", "Warnung")):
                self._status_text = "Alles stabil"
                data["status_text"] = self._status_text
                await self._async_save_storage()
        return data

    def async_trigger_manual_heal(self) -> None:
        if self._heal_task is None or self._heal_task.done():
            self._heal_task = self.hass.async_create_task(self._async_heal_sequence(manual=True))

    async def _set_status(self, text: str) -> None:
        self._status_text = text
        await self._async_save_storage()
        self.async_set_updated_data(self._collect_telemetry())

    async def _wait_until_healthy(self, minutes: int) -> bool:
        for _ in range(max(1, minutes * 2)):
            await asyncio.sleep(30)
            data = self._collect_telemetry()
            self.async_set_updated_data(data)
            if not data["offline_devices"]:
                return True
        return False

    async def _async_heal_sequence(self, manual: bool = False) -> None:
        try:
            self._healing_count += 1
            self._last_healing = dt_util.utcnow()
            data = self._collect_telemetry()
            off_txt = ", ".join(data["offline_devices"]) if data["offline_devices"] else "Manueller Check"
            await self._set_status(f"Stufe 1: Matter-Reload läuft ({off_txt})")

            for entry in self.hass.config_entries.async_entries("matter"):
                await self.hass.config_entries.async_reload(entry.entry_id)

            stage2_wait = 3 if manual else int(self._opt(CONF_STAGE2_WAIT, DEFAULT_STAGE2_WAIT))
            if await self._wait_until_healthy(stage2_wait):
                await self._set_status("Gesund (geheilt via Stufe 1: Matter-Reload)")
                return

            if bool(self._opt(CONF_OTBR_ENABLED, DEFAULT_OTBR_ENABLED)):
                otbr_slug = str(self._opt(CONF_OTBR_SLUG, DEFAULT_OTBR_SLUG)).strip()
                if self.hass.services.has_service("hassio", "addon_restart") and otbr_slug:
                    await self._set_status(f"Stufe 2: Starte Add-on '{otbr_slug}' neu...")
                    try:
                        await self.hass.services.async_call("hassio", "addon_restart", {"addon": otbr_slug}, blocking=True)
                    except Exception as err:  # noqa: BLE001
                        await self._set_status(f"Fehler beim OTBR-Neustart: {err}")
                        return

                    if await self._wait_until_healthy(int(self._opt(CONF_OTBR_WAIT, DEFAULT_OTBR_WAIT))):
                        climates = self._collect_telemetry()["matter_climates"]
                        if climates:
                            await self.hass.services.async_call("homeassistant", "update_entity", {"entity_id": climates}, blocking=False)
                        await self._set_status("Gesund (geheilt via Stufe 2: OTBR-Neustart)")
                        return

            still_off = self._collect_telemetry()["offline_devices"]
            if still_off:
                await self._set_status(f"Warnung: Weiterhin offline ({', '.join(still_off)})")
                notify_svc = str(self._opt(CONF_NOTIFY_SERVICE, DEFAULT_NOTIFY_SERVICE)).strip()
                if notify_svc:
                    svc = notify_svc.removeprefix("notify.")
                    if self.hass.services.has_service("notify", svc):
                        await self.hass.services.async_call(
                            "notify", svc,
                            {"title": "Thread Monitor", "message": f"Weiterhin offline: {', '.join(still_off)}"},
                            blocking=False,
                        )
            else:
                await self._set_status("Alles stabil")
        except asyncio.CancelledError:
            raise
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception("Fehler bei Selbstheilung: %s", err)
            await self._set_status(f"Fehler: {err}")

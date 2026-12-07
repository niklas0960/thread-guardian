"""Sensor platform for Thread Monitor."""

from __future__ import annotations
from typing import Any
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ThreadGuardianCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: ThreadGuardianCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        ThreadHealthSensor(coordinator, entry),
        ThreadStatusSensor(coordinator, entry),
        ThreadHealingCountSensor(coordinator, entry),
        ThreadGhostCountSensor(coordinator, entry),
        ThreadLowBatterySensor(coordinator, entry),
        ThreadLastHealingSensor(coordinator, entry),
    ])


class BaseThreadSensor(CoordinatorEntity[ThreadGuardianCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: ThreadGuardianCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Thread Monitor",
            manufacturer="Custom",
            model="Matter & Thread Wächter",
        )


class ThreadHealthSensor(BaseThreadSensor):
    _attr_name = "Netz-Gesundheit"
    _attr_icon = "mdi:access-point-network"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: ThreadGuardianCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_health"

    @property
    def native_value(self) -> int:
        return int(self.coordinator.data.get("health_pct", 100))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        d = self.coordinator.data
        return {
            "geraete_gesamt": d.get("devices_total", 0),
            "geraete_online": d.get("devices_online", 0),
            "offline_geraete": d.get("offline_devices", []),
            "eingefrorene_sensoren": d.get("frozen_sensors", []),
            "schwache_batterien": d.get("low_batteries", []),
            "geister_duplikate": d.get("ghost_entities", 0),
            "batterie_bericht": d.get("battery_report", ""),
            "etagen_uebersicht": d.get("floor_summary", ""),
        }


class ThreadStatusSensor(BaseThreadSensor):
    _attr_name = "Status"
    _attr_icon = "mdi:text-box-check"

    def __init__(self, coordinator: ThreadGuardianCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_status"

    @property
    def native_value(self) -> str:
        return str(self.coordinator.data.get("status_text", "Alles stabil"))


class ThreadHealingCountSensor(BaseThreadSensor):
    _attr_name = "Auto-Heilungen"
    _attr_icon = "mdi:auto-fix"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, coordinator: ThreadGuardianCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_healings"

    @property
    def native_value(self) -> int:
        return int(self.coordinator.data.get("healing_count", 0))


class ThreadGhostCountSensor(BaseThreadSensor):
    _attr_name = "Geister-Duplikate"
    _attr_icon = "mdi:ghost-off"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: ThreadGuardianCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_ghosts"

    @property
    def native_value(self) -> int:
        return int(self.coordinator.data.get("ghost_entities", 0))


class ThreadLowBatterySensor(BaseThreadSensor):
    _attr_name = "Schwache Batterien"
    _attr_icon = "mdi:battery-alert"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: ThreadGuardianCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_low_battery"

    @property
    def native_value(self) -> int:
        return len(self.coordinator.data.get("low_batteries", []))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"geraete": self.coordinator.data.get("low_batteries", [])}


class ThreadLastHealingSensor(BaseThreadSensor):
    _attr_name = "Letzte Heilung"
    _attr_icon = "mdi:history"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: ThreadGuardianCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_last_healing"

    @property
    def native_value(self):
        return self.coordinator.data.get("last_healing")

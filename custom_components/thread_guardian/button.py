"""Button platform for Thread Monitor."""

from __future__ import annotations
from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ThreadGuardianCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: ThreadGuardianCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        ThreadHealButton(coordinator, entry),
        ThreadDisableGhostsButton(coordinator, entry),
    ])


class BaseThreadButton(CoordinatorEntity[ThreadGuardianCoordinator], ButtonEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: ThreadGuardianCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Thread Monitor",
            manufacturer="Custom",
            model="Matter & Thread Wächter",
        )


class ThreadHealButton(BaseThreadButton):
    _attr_name = "Heilung starten"
    _attr_icon = "mdi:restart"

    def __init__(self, coordinator: ThreadGuardianCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_heal_button"

    async def async_press(self) -> None:
        self.coordinator.async_trigger_manual_heal()


class ThreadDisableGhostsButton(BaseThreadButton):
    _attr_name = "Geister ausblenden"
    _attr_icon = "mdi:ghost-off"

    def __init__(self, coordinator: ThreadGuardianCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_disable_ghosts_button"

    async def async_press(self) -> None:
        await self.coordinator.async_disable_ghosts()

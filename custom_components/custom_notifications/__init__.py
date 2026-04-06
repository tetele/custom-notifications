"""
Custom notification groups and logic with Home Assistant.

For more details about this integration, please refer to
https://github.com/tetele/custom-notifications
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.const import Platform
from homeassistant.loader import async_get_loaded_integration

from .data import CustomNotifierData

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .data import CustomNotificationsConfigEntry

PLATFORMS: list[Platform] = [
    Platform.NOTIFY,
]


# https://developers.home-assistant.io/docs/config_entries_index/#setting-up-an-entry
async def async_setup_entry(
    hass: HomeAssistant,
    entry: CustomNotificationsConfigEntry,
) -> bool:
    """Set up this integration using UI."""
    entry.runtime_data = CustomNotifierData(
        integration=async_get_loaded_integration(hass, entry.domain),
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    return True


async def async_unload_entry(
    hass: HomeAssistant,
    entry: CustomNotificationsConfigEntry,
) -> bool:
    """Handle removal of an entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_reload_entry(
    hass: HomeAssistant,
    entry: CustomNotificationsConfigEntry,
) -> None:
    """Reload config entry."""
    await hass.config_entries.async_reload(entry.entry_id)

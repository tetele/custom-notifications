"""Notify platform for custom_notifications."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from homeassistant.components.notify import (
    NotifyEntity,
    NotifyEntityDescription,
    NotifyEntityFeature,
)
from homeassistant.components.notify.const import (
    ATTR_MESSAGE,
    ATTR_TITLE,
    SERVICE_SEND_MESSAGE,
)
from homeassistant.components.notify.const import DOMAIN as NOTIFY_DOMAIN
from homeassistant.const import ATTR_ENTITY_ID, CONF_NAME
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import condition as condition_helper
from homeassistant.helpers import entity_registry as er
from pydantic import NatsDsn

from .const import CONF_CONDITION, CONF_NOTIFIER, LOGGER

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .data import CustomNotificationsConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CustomNotificationsConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the notify platform."""
    registry = er.async_get(hass)
    children = []
    entity_description: NotifyEntityDescription = NotifyEntityDescription(
        key="cusom_notifications", name=entry.options[CONF_NAME]
    )

    for se in entry.subentries.values():
        child = ChildNotifier(
            hass=hass,
            name=se.data[CONF_NAME],
            condition_config=se.data[CONF_CONDITION],
            notifier_entity_id=er.async_validate_entity_id(
                registry, se.data[CONF_NOTIFIER]
            ),
        )
        children.append(child)
    async_add_entities(
        [
            CustomNotifier(
                hass=hass,
                unique_id=entry.entry_id,
                name=entry.options[CONF_NAME],
                entity_description=entity_description,
                children=children,
            )
        ]
    )


class ChildNotifier:
    """A representation of a condition and a child notifier object."""

    def __init__(
        self,
        hass: HomeAssistant,
        name: str,
        condition_config: list[dict[str, Any]],
        notifier_entity_id: str,
    ) -> None:
        """Create a new child notifier."""
        self.hass = hass
        self.name = name
        self.condition_config = condition_config
        self.condition = None
        self.notifier_id = notifier_entity_id

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        """Conditionally send a message."""
        if self.condition is None:
            try:
                if_action = await condition_helper.async_conditions_from_config(
                    self.hass, self.condition_config, LOGGER, self.name
                )
            except HomeAssistantError as ex:
                LOGGER.warning(
                    "Child notifier %s: Invalid condition: %s", self.name, ex
                )

            self.condition = if_action  # type: ignore[assignment]
            self.condition.config = self.condition_config

        if self.condition is not None and not self.condition({}):
            LOGGER.debug(
                "Skipping child notifier %s because condition does not evaluate to True",
                self.name,
            )
            return

        if er.async_get(self.hass).async_is_registered(self.notifier_id) is None:
            LOGGER.warning(
                "Child notifier %s references unavailable notifier %s",
                self.name,
                self.notifier_id,
            )
            return

        kwargs: dict[str, Any] = {ATTR_MESSAGE: message, ATTR_TITLE: title}
        tasks: list[asyncio.Task[Any]] = []

        tasks.append(
            asyncio.create_task(
                self.hass.services.async_call(
                    NOTIFY_DOMAIN,
                    SERVICE_SEND_MESSAGE,
                    kwargs,
                    target={ATTR_ENTITY_ID: [self.notifier_id]},
                    blocking=True,
                )
            )
        )

        if tasks:
            await asyncio.wait(tasks)


class CustomNotifier(NotifyEntity):
    """custom_notifications notify entity class."""

    def __init__(
        self,
        hass: HomeAssistant,
        unique_id: str,
        name: str,
        entity_description: NotifyEntityDescription,
        children: list[ChildNotifier],
    ) -> None:
        """Initialize the binary_sensor class."""
        self.hass = hass
        self._attr_unique_id = unique_id
        self._attr_name = name
        self.entity_description = entity_description
        self.children = children
        self.supported_features = NotifyEntityFeature.TITLE

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        """Send a message."""
        # Run through all children
        # If a condition evaluates true, proxy the notification to the child entity
        for child in self.children:
            await child.async_send_message(message, title)

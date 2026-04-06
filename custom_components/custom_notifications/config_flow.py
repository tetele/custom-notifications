"""Adds config flow for Custom notifications."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components.notify.const import DOMAIN as NOTIFY_DOMAIN
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.schema_config_entry_flow import (
    SchemaCommonFlowHandler,
    SchemaConfigFlowHandler,
    SchemaFlowError,
    SchemaFlowFormStep,
    SchemaFlowMenuStep,
)
from homeassistant.loader import async_get_loaded_integration

from .const import (
    CONF_CHILDREN,
    CONF_CONDITION,
    CONF_NOTIFIER,
    DEFAULT_NAME,
    DOMAIN,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

USER = "user"
CHILD_SELECTOR = "child_selector"
CHILD = "child"

CHILD_NOTIFIER_SCHEMA = vol.Schema(
    {
        vol.Required(
            CONF_CONDITION,
        ): selector.ConditionSelector(),
        vol.Required(
            CONF_NOTIFIER,
        ): selector.EntitySelector(
            selector.EntityFilterSelectorConfig(domain=NOTIFY_DOMAIN)
        ),
        vol.Required(CONF_NAME): selector.TextSelector(),
    }
)


OPTIONS_SCHEMA = vol.Schema({})

CONFIG_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_NAME, default=DEFAULT_NAME): selector.TextSelector(),
    }
).extend(OPTIONS_SCHEMA.schema)


async def _get_child_menu_options(handler: SchemaCommonFlowHandler) -> list[str]:
    """Return the menu options for the observation selector."""
    options = [CHILD]
    if handler.options.get(CONF_CHILDREN):
        options.append("done")
    return options


async def _get_description_placeholders(
    handler: SchemaCommonFlowHandler,
) -> dict[str, str]:
    integration = async_get_loaded_integration(handler.parent_handler.hass, DOMAIN)
    assert integration.documentation is not None, (  # noqa: S101
        "Integration documentation URL is not set in manifest.json"
    )
    default = {"documentation_url": integration.documentation}

    # Current step is None when were are about to start the first step
    if handler.parent_handler.cur_step is None:
        return default
    return default | {
        "parent_notifier_name": handler.options[CONF_NAME],
    }


async def _validate_subentry_from_config_entry(
    handler: SchemaCommonFlowHandler, user_input: dict[str, Any]
) -> dict[str, Any]:
    # Standard behavior is to merge the result with the options.
    # In this case, we want to add a subentry so we update the options directly.
    children: list[dict[str, Any]] = handler.options.setdefault(CONF_CHILDREN, [])

    children.append(user_input)
    return {}


CONFIG_FLOW: dict[str, SchemaFlowMenuStep | SchemaFlowFormStep] = {
    str(USER): SchemaFlowFormStep(
        CONFIG_SCHEMA,
        next_step=str(CHILD_SELECTOR),
        description_placeholders=_get_description_placeholders,
    ),
    str(CHILD_SELECTOR): SchemaFlowMenuStep(
        _get_child_menu_options,
    ),
    str(CHILD): SchemaFlowFormStep(
        CHILD_NOTIFIER_SCHEMA,
        next_step=str(CHILD_SELECTOR),
        validate_user_input=_validate_subentry_from_config_entry,
        # Prevent the name of the bayesian sensor from being used as the suggested
        # name of the observations
        suggested_values=None,
        description_placeholders=_get_description_placeholders,
    ),
    "done": SchemaFlowFormStep(),
}


class CustomNotifierFlowHandler(SchemaConfigFlowHandler, domain=DOMAIN):
    """Config flow for Custom notifier."""

    VERSION = 1

    config_flow = CONFIG_FLOW

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls,
        config_entry: config_entries.ConfigEntry,  # noqa: ARG003
    ) -> dict[str, type[config_entries.ConfigSubentryFlow]]:
        """Return subentries supported by this integration."""
        return {"child": CustomNotifierChildFlowHandler}

    def async_config_entry_title(self, options: Mapping[str, str]) -> str:
        """Return config entry title."""
        name: str = options[CONF_NAME]
        return name

    @callback
    def async_create_entry(
        self,
        data: Mapping[str, Any],
        **kwargs: Any,
    ) -> config_entries.ConfigFlowResult:
        """Finish config flow and create a config entry."""
        data = dict(data)
        children = data.pop(CONF_CHILDREN)
        subentries: list[config_entries.ConfigSubentryData] = [
            config_entries.ConfigSubentryData(
                data=child,
                title=child[CONF_NAME],
                subentry_type=CHILD,
                unique_id=None,
            )
            for child in children
        ]

        self.async_config_flow_finished(data)
        return super().async_create_entry(data=data, subentries=subentries, **kwargs)


class CustomNotifierChildFlowHandler(config_entries.ConfigSubentryFlow):
    """Handle subentry flow for adding and modifying a downstream notify entity."""

    async def step_child_common(
        self,
        user_input: dict[str, Any] | None,
        reconfiguring: bool = False,  # noqa: FBT001, FBT002
    ) -> config_entries.SubentryFlowResult:
        """Use common logic within the named steps."""
        errors: dict[str, str] = {}

        other_subentries = [
            dict(se.data) for se in self._get_entry().subentries.values()
        ]

        # If we are reconfiguring a subentry we don't want to compare with self
        if reconfiguring:
            sub_entry = self._get_reconfigure_subentry()
            if other_subentries is not None:
                other_subentries.remove(dict(sub_entry.data))

        if user_input is not None:
            try:
                if reconfiguring:
                    return self.async_update_and_abort(
                        self._get_entry(),
                        sub_entry,
                        title=user_input.get(CONF_NAME, sub_entry.data[CONF_NAME]),
                        data_updates=user_input,
                    )
                return self.async_create_entry(
                    title=user_input.get(CONF_NAME),
                    data=user_input,
                )
            except SchemaFlowError as err:
                errors["base"] = str(err)

        return self.async_show_form(
            step_id="reconfigure" if reconfiguring else "user",
            data_schema=self.add_suggested_values_to_schema(
                data_schema=CHILD_NOTIFIER_SCHEMA,
                suggested_values=dict(sub_entry.data) if reconfiguring else None,
            ),
            errors=errors,
            description_placeholders={
                "parent_notifier_name": self._get_entry().title,
            }
            | {
                "child_notifier_name": sub_entry.data[CONF_NAME],
            }
            if reconfiguring
            else {},
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.SubentryFlowResult:
        """User flow to add a new child notifier."""
        return await self.step_child_common(user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.SubentryFlowResult:
        """
        Enable the reconfigure button for child notifiers.

        Function name must be async_step_reconfigure to be recognised by hass.
        """
        return await self.step_child_common(
            user_input=user_input,
            reconfiguring=True,
        )

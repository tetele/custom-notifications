"""Constants for integration_blueprint."""

from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

DOMAIN = "custom_notifications"

CONF_CHILDREN = "children"
CONF_CONDITION = "condition"
CONF_NOTIFIER = "notifier"
DEFAULT_NAME = "Custom notifier"

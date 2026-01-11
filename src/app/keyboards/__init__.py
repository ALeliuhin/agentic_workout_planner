"""
Keyboard builders for the Telegram bot.

This module provides keyboard builders for various use cases:
- Location selection for workout planning
- Confirmation dialogs for adding new locations/equipment
- CRUD operation confirmations
"""

from .builders import (
    create_location_selection_keyboard,
    create_confirmation_keyboard,
    create_location_equipment_confirmation_keyboard,
    create_cancel_keyboard,
    # Callback prefixes for parsing in handlers
    CALLBACK_PREFIX_LOCATION_SELECT,
    CALLBACK_PREFIX_CONFIRM_ADD_LOCATION,
    CALLBACK_PREFIX_CONFIRM_ADD_EQUIPMENT,
    CALLBACK_PREFIX_CONFIRM_ADD_LOCATION_EQUIPMENT,
    CALLBACK_PREFIX_CONFIRM_YES,
    CALLBACK_PREFIX_CONFIRM_NO,
    CALLBACK_PREFIX_CANCEL,
)

__all__ = [
    "create_location_selection_keyboard",
    "create_confirmation_keyboard",
    "create_location_equipment_confirmation_keyboard",
    "create_cancel_keyboard",
    "CALLBACK_PREFIX_LOCATION_SELECT",
    "CALLBACK_PREFIX_CONFIRM_ADD_LOCATION",
    "CALLBACK_PREFIX_CONFIRM_ADD_EQUIPMENT",
    "CALLBACK_PREFIX_CONFIRM_ADD_LOCATION_EQUIPMENT",
    "CALLBACK_PREFIX_CONFIRM_YES",
    "CALLBACK_PREFIX_CONFIRM_NO",
    "CALLBACK_PREFIX_CANCEL",
]

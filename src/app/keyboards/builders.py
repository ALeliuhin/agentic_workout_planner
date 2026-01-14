"""
Keyboard builders for creating inline keyboards for the Telegram bot.

This module contains functions to create various inline keyboards used
throughout the bot for user interactions.
"""

from typing import List, Optional
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.engine.result import Row


# Callback data prefixes for different keyboard types
CALLBACK_PREFIX_LOCATION_SELECT = "loc_select:"
CALLBACK_PREFIX_LOCATION_DISAMBIGUATE = "loc_disambig:"
CALLBACK_PREFIX_CONFIRM_ADD_LOCATION = "confirm_add_loc:"
CALLBACK_PREFIX_CONFIRM_ADD_EQUIPMENT = "confirm_add_eq:"
CALLBACK_PREFIX_CONFIRM_ADD_LOCATION_EQUIPMENT = "confirm_add_loc_eq:"
CALLBACK_PREFIX_CONFIRM_YES = "confirm_yes:"
CALLBACK_PREFIX_CONFIRM_NO = "confirm_no:"
CALLBACK_PREFIX_CANCEL = "cancel:"


def create_location_selection_keyboard(
    locations: List[Row],
    callback_prefix: str = CALLBACK_PREFIX_LOCATION_SELECT,
    include_cancel: bool = True,
) -> InlineKeyboardMarkup:
    """
    Create an inline keyboard for selecting a location from a list of user locations.
    
    Args:
        locations: List of location rows from the database (each should have 'id', 'name', and optionally 'type')
        callback_prefix: Prefix for callback data (default: "loc_select:")
        include_cancel: Whether to include a cancel button (default: True)
    
    Returns:
        InlineKeyboardMarkup with location buttons
    
    Example:
        locations = [
            Row(id=1, name="Home Gym", type="gym", user_id=123),
            Row(id=2, name="Park", type="street", user_id=123)
        ]
        keyboard = create_location_selection_keyboard(locations)
    """
    builder = InlineKeyboardBuilder()
    
    # Add a button for each location
    for location in locations:
        location_id = location.id
        location_name = location.name
        location_type = getattr(location, "type", None)
        
        # Create button text: "Name (Type)" if type exists, otherwise just "Name"
        if location_type:
            button_text = f"{location_name} ({location_type})"
        else:
            button_text = location_name
        
        # Callback data format: "loc_select:{location_id}"
        callback_data = f"{callback_prefix}{location_id}"
        builder.button(text=button_text, callback_data=callback_data)
    
    # Adjust button layout: 1 button per row for better readability
    builder.adjust(1)
    
    # Add "Generate without location" button
    builder.button(text="⚡ Generate without location", callback_data=f"{CALLBACK_PREFIX_LOCATION_SELECT}none")
    builder.adjust(1)
    
    # Add cancel button if requested
    if include_cancel:
        builder.button(text="❌ Cancel", callback_data=f"{CALLBACK_PREFIX_CANCEL}location_selection")
        builder.adjust(1)
    
    return builder.as_markup()


def create_confirmation_keyboard(
    action_type: str,
    action_id: Optional[str] = None,
    yes_text: str = "✅ Yes",
    no_text: str = "❌ No",
) -> InlineKeyboardMarkup:
    """
    Create a simple Yes/No confirmation keyboard.
    
    Args:
        action_type: Type of action being confirmed (e.g., "add_location", "delete_equipment")
        action_id: Optional identifier for the specific action (e.g., location ID, equipment ID)
        yes_text: Text for the Yes button (default: "✅ Yes")
        no_text: Text for the No button (default: "❌ No")
    
    Returns:
        InlineKeyboardMarkup with Yes/No buttons
    
    Example:
        # Generic confirmation
        keyboard = create_confirmation_keyboard("add_location")
        
        # Confirmation with specific ID
        keyboard = create_confirmation_keyboard("delete_equipment", action_id="123")
    """
    builder = InlineKeyboardBuilder()
    
    # Build callback data
    if action_id:
        yes_callback = f"{CALLBACK_PREFIX_CONFIRM_YES}{action_type}:{action_id}"
        no_callback = f"{CALLBACK_PREFIX_CONFIRM_NO}{action_type}:{action_id}"
    else:
        yes_callback = f"{CALLBACK_PREFIX_CONFIRM_YES}{action_type}"
        no_callback = f"{CALLBACK_PREFIX_CONFIRM_NO}{action_type}"
    
    builder.button(text=yes_text, callback_data=yes_callback)
    builder.button(text=no_text, callback_data=no_callback)
    
    # Two buttons side by side
    builder.adjust(2)
    
    return builder.as_markup()


def create_location_equipment_confirmation_keyboard(
    location_name: str,
    location_type: Optional[str] = None,
    equipment_list: Optional[List[dict]] = None,
    action_id: Optional[str] = None,
) -> InlineKeyboardMarkup:
    """
    Create a confirmation keyboard for adding a new location with equipment.
    
    This keyboard is used when the user mentions a new location or equipment
    in their workout request, and the system asks if they want to save it.
    
    Args:
        location_name: Name of the location to be added
        location_type: Optional type of the location (e.g., "gym", "street")
        equipment_list: Optional list of equipment dictionaries with keys:
                       - type: equipment type (e.g., "pull-up bar")
                       - weight: optional weight value
                       - max_weight: optional max weight value
        action_id: Optional identifier for tracking this specific action
    
    Returns:
        InlineKeyboardMarkup with Yes/No buttons
    
    Example:
        keyboard = create_location_equipment_confirmation_keyboard(
            location_name="Home Gym",
            location_type="gym",
            equipment_list=[
                {"type": "dumbbells", "weight": 10.0},
                {"type": "pull-up bar", "max_weight": 150.0}
            ]
        )
    """
    builder = InlineKeyboardBuilder()
    
    # Build action identifier
    action_identifier = location_name
    if location_type:
        action_identifier = f"{location_name}:{location_type}"
    if equipment_list:
        eq_types = ",".join([eq.get("type", "") for eq in equipment_list])
        action_identifier = f"{action_identifier}:{eq_types}"
    if action_id:
        action_identifier = f"{action_id}:{action_identifier}"
    
    # Use the combined confirmation prefix for location+equipment
    yes_callback = f"{CALLBACK_PREFIX_CONFIRM_ADD_LOCATION_EQUIPMENT}{action_identifier}"
    no_callback = f"{CALLBACK_PREFIX_CONFIRM_NO}add_location_equipment:{action_identifier}"
    
    builder.button(text="✅ Yes, add to my locations", callback_data=yes_callback)
    builder.button(text="❌ No, just generate workout", callback_data=no_callback)
    
    # Two buttons side by side
    builder.adjust(2)
    
    return builder.as_markup()


def create_cancel_keyboard(
    cancel_text: str = "❌ Cancel",
    callback_data: Optional[str] = None,
) -> InlineKeyboardMarkup:
    """
    Create a simple cancel button keyboard.
    
    Args:
        cancel_text: Text for the cancel button (default: "❌ Cancel")
        callback_data: Optional custom callback data (default: "cancel:")
    
    Returns:
        InlineKeyboardMarkup with a single cancel button
    """
    builder = InlineKeyboardBuilder()
    
    if callback_data is None:
        callback_data = CALLBACK_PREFIX_CANCEL
    
    builder.button(text=cancel_text, callback_data=callback_data)
    builder.adjust(1)
    
    return builder.as_markup()


def create_location_disambiguation_keyboard(
    locations: List[dict],
    equipment_list: Optional[List[dict]] = None,
    original_user_input: Optional[str] = None,
    callback_prefix: str = CALLBACK_PREFIX_LOCATION_DISAMBIGUATE,
) -> InlineKeyboardMarkup:
    """
    Create an inline keyboard for disambiguating location names when adding equipment.
    
    Args:
        locations: List of location dictionaries with 'id', 'name', and optionally 'type'
        equipment_list: Optional list of equipment to add (stored in callback for reconstruction)
        original_user_input: Optional original user input (stored in callback for reconstruction)
        callback_prefix: Prefix for callback data (default: "loc_disambig:")
    
    Returns:
        InlineKeyboardMarkup with location buttons
    
    Example:
        locations = [
            {"id": 1, "name": "street workout spot near university", "type": "street"},
            {"id": 2, "name": "street spot near university", "type": "street"}
        ]
        keyboard = create_location_disambiguation_keyboard(locations, equipment_list=[...])
    """
    import json
    import base64
    
    builder = InlineKeyboardBuilder()
    
    # Encode equipment list and original input in callback data if provided
    extra_data = ""
    if equipment_list or original_user_input:
        data_dict = {}
        if equipment_list:
            data_dict["equipment"] = equipment_list
        if original_user_input:
            data_dict["original_input"] = original_user_input
        # Encode as base64 to avoid callback data length issues
        data_str = json.dumps(data_dict)
        data_b64 = base64.b64encode(data_str.encode()).decode()
        extra_data = f":{data_b64}"
    
    # Add a button for each location
    for location in locations:
        location_id = location["id"]
        location_name = location["name"]
        location_type = location.get("type")
        
        # Create button text: "Name (Type)" if type exists, otherwise just "Name"
        if location_type:
            button_text = f"{location_name} ({location_type})"
        else:
            button_text = location_name
        
        # Callback data format: "loc_disambig:{location_id}:{base64_encoded_data}"
        callback_data = f"{callback_prefix}{location_id}{extra_data}"
        builder.button(text=button_text, callback_data=callback_data)
    
    # Adjust button layout: 1 button per row for better readability
    builder.adjust(1)
    
    return builder.as_markup()

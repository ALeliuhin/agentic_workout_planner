import logging
from typing import Optional

from aiogram import Bot, Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.markdown import hbold

from src.core import settings
from src.utils import process_audio_message, send_long_message
from src.llm.agent import WorkoutBotAgent
from src.db.connect import get_engine
from src.app.keyboards.builders import (
    create_location_selection_keyboard,
    create_location_equipment_confirmation_keyboard,
    create_confirmation_keyboard,
    create_location_disambiguation_keyboard,
    CALLBACK_PREFIX_LOCATION_SELECT,
    CALLBACK_PREFIX_LOCATION_DISAMBIGUATE,
    CALLBACK_PREFIX_CONFIRM_ADD_LOCATION_EQUIPMENT,
    CALLBACK_PREFIX_CONFIRM_YES,
    CALLBACK_PREFIX_CONFIRM_NO,
    CALLBACK_PREFIX_CANCEL,
)
from src.db.repositories.location_repository import LocationRepository
from src.db.repositories.equipment_repository import EquipmentRepository
from src.db.repositories.user_repository import UserRepository


router = Router()

# Initialize database engine and agent (will be set on startup)
_engine = None
_agent: Optional[WorkoutBotAgent] = None


def get_agent() -> WorkoutBotAgent:
    """Get or create the agent instance."""
    global _agent, _engine
    if _agent is None:
        try:
            if _engine is None:
                _engine = get_engine()
            _agent = WorkoutBotAgent(_engine)
        except Exception as e:
            logging.exception("Error initializing agent")
            raise
    return _agent


@router.startup()
async def on_router_startup():
    """Initialize database engine and create tables on router startup."""
    global _engine
    if _engine is None:
        _engine = get_engine()
        # Create all tables if they don't exist
        from src.db.models import metadata
        metadata.create_all(_engine)
        logging.info("Database engine initialized and tables created")


@router.message(CommandStart())
async def command_start_handler(message: Message) -> None:
    """
    This handler receives messages with `/start` command
    """
    welcome_text = (
        f"Hello, {hbold(message.from_user.full_name)}!\n\n"
        "I'm your workout assistant bot.\n"
        "Type /help to see what I can do."
    )
    await message.answer(welcome_text)


@router.message(Command("help"))
async def command_help_handler(message: Message) -> None:
    """
    Show available commands and bot capabilities.
    """
    help_text = (
        "<b>What I can do:</b>\n"
        "• Generate personalized workout plans based on your locations and equipment.\n"
        "• Store and manage your locations (e.g. home gym, park, wrestling gym).\n"
        "• Store and manage your equipment at each location.\n"
        "• Update your fitness data (height and weight).\n"
        "• Show your saved locations, equipment and data.\n\n"
        "<b>Examples:</b>\n"
        "• \"Generate a full body workout for my home gym\"\n"
        "• \"Add a location called Home Gym\"\n"
        "• \"Add deadlift bar and squat rack to Home Gym\"\n"
        "• \"Set my height to 180 cm and weight to 80 kg\"\n"
        "• \"Show my locations\" or \"Show equipment at Home Gym\"\n\n"
        "You can send text or voice messages. Just describe what you want in natural language."
    )
    await message.answer(help_text)


@router.message(F.voice)
async def audio_message_handler(message: Message) -> None:
    """Handle voice messages by transcribing and processing with the agent."""
    status_message = await message.answer("🎤 Processing your audio...")

    try:
        audio_file_id = message.voice.file_id
        user_id = message.from_user.id
        
        # Process audio: download, convert, transcribe, and cleanup files automatically
        transcribed_text = await process_audio_message(message.bot, audio_file_id, user_id)
        
        if not transcribed_text or not transcribed_text.strip():
            await status_message.edit_text("I couldn't understand your audio message. Please try again or send a text message.")
            return
        
        # Process with agent
        agent = get_agent()
        result = await agent.process(user_id, transcribed_text)
        
        # Delete status message and send response
        await status_message.delete()
        
        # Build keyboard if needed
        keyboard = _build_keyboard_from_result(result) if result.get("requires_keyboard") else None
        
        # Send response with proper splitting
        await send_long_message(
            message.bot,
            message.chat.id,
            result["response_text"],
            keyboard=keyboard
        )

    except Exception as e:
        await status_message.edit_text("❌ An error occurred while processing your audio message.")
        logging.exception("Error processing audio message")


@router.message()
async def text_request_handler(message: Message) -> None:
    """
    Handle text messages by processing with the agent.
    """
    # Skip if message doesn't have text
    if not message.text:
        await message.answer("Please send me a text message or use voice messages.")
        return
    
    try:
        user_input = message.text
        user_id = message.from_user.id
        
        # Show typing indicator
        await message.bot.send_chat_action(message.chat.id, action="typing")
        
        # Process with agent
        agent = get_agent()
        result = await agent.process(user_id, user_input)
        
        # Ensure we have a response
        if not result or not result.get("response_text"):
            result = {"response_text": "I'm sorry, I couldn't generate a response. Please try again.", "requires_keyboard": False}
        
        # Build keyboard if needed
        keyboard = _build_keyboard_from_result(result) if result.get("requires_keyboard") else None
        
        # Send response with proper splitting
        await send_long_message(
            message.bot,
            message.chat.id,
            result["response_text"],
            keyboard=keyboard
        )
        
    except Exception as e:
        logging.exception("Error processing text message")
        try:
            await message.answer(f"❌ An error occurred: {str(e)[:100]}")
        except:
            await message.answer("❌ An error occurred while processing your request. Please try again.")


@router.callback_query(F.data.startswith(CALLBACK_PREFIX_LOCATION_SELECT))
async def handle_location_selection(callback: CallbackQuery) -> None:
    """Handle location selection from keyboard."""
    try:
        # Extract location ID from callback data (can be int or "none")
        callback_data = callback.data.split(":")[1]
        user_id = callback.from_user.id
        
        # Handle "none" case (generate without location)
        if callback_data == "none":
            agent = get_agent()
            user_input = "Generate workout plan"
            result = await agent.process(user_id, user_input, selected_location_id="none")
            
            await callback.message.delete()
            
            keyboard = None
            if result.get("requires_keyboard"):
                keyboard = _build_keyboard_from_result(result)
                if keyboard and not keyboard.inline_keyboard:
                    keyboard = None
            
            await send_long_message(
                callback.bot,
                callback.message.chat.id,
                result["response_text"],
                keyboard=keyboard
            )
            await callback.answer()
            return
        
        # Handle numeric location ID
        try:
            location_id = int(callback_data)
        except ValueError:
            await callback.answer("Invalid location selection.", show_alert=True)
            return
        
        # Get agent and process with selected location
        agent = get_agent()
        
        # Get location name for context
        global _engine
        if _engine is None:
            _engine = get_engine()
        location_repo = LocationRepository(_engine)
        location = location_repo.get_by_id(location_id)
        
        if not location:
            await callback.answer("Location not found.", show_alert=True)
            return
        
        # Process workout request with selected location ID
        user_input = f"Generate workout plan"
        result = await agent.process(user_id, user_input, selected_location_id=location_id)
        
        await callback.message.delete()
        
        keyboard = None
        if result.get("requires_keyboard"):
            keyboard = _build_keyboard_from_result(result)
            # Don't send empty keyboards
            if keyboard and not keyboard.inline_keyboard:
                keyboard = None
        
        await send_long_message(
            callback.bot,
            callback.message.chat.id,
            result["response_text"],
            keyboard=keyboard
        )
        
        await callback.answer()
        
    except Exception as e:
        await callback.answer("Error processing location selection.", show_alert=True)
        logging.exception("Error handling location selection")


@router.callback_query(F.data.startswith(CALLBACK_PREFIX_CONFIRM_ADD_LOCATION_EQUIPMENT))
async def handle_location_equipment_confirmation(callback: CallbackQuery) -> None:
    """Handle confirmation for adding new location with equipment."""
    try:
        user_id = callback.from_user.id
        action_data = callback.data.split(":", 1)[1] if ":" in callback.data else ""
        
        # Parse action data (format: location_name:location_type:equipment_types)
        parts = action_data.split(":")
        if len(parts) < 1:
            await callback.answer("Invalid confirmation data.", show_alert=True)
            return
        
        location_name = parts[0]
        location_type = parts[1] if len(parts) > 1 else None
        equipment_types = parts[2].split(",") if len(parts) > 2 and parts[2] else []
        
        # Process the confirmation
        agent = get_agent()
        global _engine
        if _engine is None:
            _engine = get_engine()
        user_repo = UserRepository(_engine)
        location_repo = LocationRepository(_engine)
        equipment_repo = EquipmentRepository(_engine)
        
        user = user_repo.get_by_tg_id(user_id)
        if not user:
            await callback.answer("User not found.", show_alert=True)
            return
        
        # Add location
        location = location_repo.create(user.id, location_name, location_type)
        
        # Add equipment if any
        for eq_type in equipment_types:
            if eq_type:
                equipment_repo.create(user.id, location.id, eq_type, None, None)
        
        await callback.message.delete()
        
        # Generate workout with new location
        user_input = f"Generate workout for {location_name}"
        result = await agent.process(user_id, user_input)
        
        keyboard = None
        if result.get("requires_keyboard"):
            keyboard = _build_keyboard_from_result(result)
            # Don't send empty keyboards
            if keyboard and not keyboard.inline_keyboard:
                keyboard = None
        
        await send_long_message(
            callback.bot,
            callback.message.chat.id,
            f"✅ Location and equipment added!\n\n{result['response_text']}",
            keyboard=keyboard
        )
        
        await callback.answer("Location added successfully!")
        
    except Exception as e:
        await callback.answer("Error adding location.", show_alert=True)
        logging.exception("Error handling location equipment confirmation")


@router.callback_query(F.data.startswith(CALLBACK_PREFIX_CONFIRM_NO))
async def handle_confirmation_no(callback: CallbackQuery) -> None:
    """Handle 'No' confirmation - just generate workout without adding to DB."""
    try:
        user_id = callback.from_user.id
        
        # Get the original message to extract context
        # For now, just acknowledge and ask for workout details
        await callback.message.delete()
        
        await send_long_message(
            callback.bot,
            callback.message.chat.id,
            "No problem! Please provide more details about the workout you'd like to generate."
        )
        
        await callback.answer()
        
    except Exception as e:
        await callback.answer("Error processing request.", show_alert=True)
        logging.exception("Error handling confirmation no")


@router.callback_query(F.data.startswith(CALLBACK_PREFIX_LOCATION_DISAMBIGUATE))
async def handle_location_disambiguation(callback: CallbackQuery) -> None:
    """Handle location disambiguation when adding equipment."""
    try:
        import json
        import base64
        
        # Extract location ID and optional encoded data from callback
        parts = callback.data.split(":")
        location_id_str = parts[1]
        user_id = callback.from_user.id
        
        try:
            location_id = int(location_id_str)
        except ValueError:
            await callback.answer("Invalid location selection.", show_alert=True)
            return
        
        # Get location name
        global _engine
        if _engine is None:
            _engine = get_engine()
        location_repo = LocationRepository(_engine)
        location = location_repo.get_by_id(location_id)
        
        if not location:
            await callback.answer("Location not found.", show_alert=True)
            return
        
        # Extract equipment list and original input from callback data if present
        equipment_list = None
        original_user_input = None
        if len(parts) > 2:
            try:
                data_b64 = parts[2]
                data_str = base64.b64decode(data_b64.encode()).decode()
                data_dict = json.loads(data_str)
                equipment_list = data_dict.get("equipment")
                original_user_input = data_dict.get("original_input")
            except Exception:
                pass
        
        # Edit message to show processing
        await callback.message.edit_text("Processing...")
        
        # Get agent
        agent = get_agent()
        
        # Reconstruct user input
        if original_user_input and equipment_list:
            # Replace the ambiguous location name with the selected one
            user_input = original_user_input
            # Try to replace the location name in the original input
            # This is a simple approach - might need refinement
            for eq in equipment_list:
                eq_type = eq.get("type", "")
                if eq_type and eq_type in user_input.lower():
                    # Equipment is in the input, good
                    pass
        else:
            # Fallback: construct from equipment list if available
            if equipment_list:
                eq_types = [eq.get("type", "") for eq in equipment_list if eq.get("type")]
                equipment_str = " and ".join(eq_types)
                user_input = f"add {equipment_str} to {location.name}"
            else:
                user_input = f"add equipment to {location.name}"
        
        # Process with selected location and equipment
        pending_equipment = None
        if equipment_list:
            pending_equipment = {
                "location_name": location.name,
                "equipment_list": equipment_list,
                "original_user_input": original_user_input or user_input
            }
        
        result = await agent.process(user_id, user_input, selected_location_id=location_id, 
                                    pending_equipment=pending_equipment)
        
        # Edit the message with the result
        keyboard = None
        if result.get("requires_keyboard"):
            keyboard = _build_keyboard_from_result(result)
            if keyboard and not keyboard.inline_keyboard:
                keyboard = None
        
        await callback.message.edit_text(result["response_text"], reply_markup=keyboard)
        await callback.answer()
        
    except Exception as e:
        await callback.answer("Error processing location selection.", show_alert=True)
        logging.exception("Error handling location disambiguation")


@router.callback_query(F.data.startswith(CALLBACK_PREFIX_CANCEL))
async def handle_cancel(callback: CallbackQuery) -> None:
    """Handle cancel button."""
    try:
        await callback.message.delete()
        await callback.answer("Cancelled.")
    except Exception as e:
        logging.exception("Error handling cancel")
        await callback.answer()


def _build_keyboard_from_result(result: dict):
    """Build keyboard from agent result - only for location selection or confirmation."""
    if not result.get("requires_keyboard") or not result.get("keyboard_type"):
        return None
    
    keyboard_type = result.get("keyboard_type")
    keyboard_data = result.get("keyboard_data", {})
    
    if keyboard_type == "location_selection":
        locations = keyboard_data.get("locations", [])
        if not locations:
            return None
        from types import SimpleNamespace
        location_rows = [
            SimpleNamespace(id=loc["id"], name=loc["name"], type=loc.get("type"))
            for loc in locations
        ]
        return create_location_selection_keyboard(location_rows)
    
    elif keyboard_type == "location_disambiguation":
        locations = keyboard_data.get("locations", [])
        if not locations:
            return None
        equipment_list = keyboard_data.get("equipment_list")
        original_user_input = keyboard_data.get("original_user_input")
        return create_location_disambiguation_keyboard(
            locations, 
            equipment_list=equipment_list,
            original_user_input=original_user_input
        )
    
    elif keyboard_type == "location_equipment_confirmation":
        return create_location_equipment_confirmation_keyboard(
            location_name=keyboard_data.get("location_name"),
            location_type=keyboard_data.get("location_type"),
            equipment_list=keyboard_data.get("equipment", [])
        )
    
    return None

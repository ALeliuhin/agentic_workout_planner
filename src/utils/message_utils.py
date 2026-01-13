"""
Utility functions for handling Telegram message limits and splitting.
"""

from typing import List, Tuple
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

# Telegram message limits
MAX_MESSAGE_LENGTH = 4096
MAX_BUTTONS_PER_MESSAGE = 100  # Telegram's practical limit for inline keyboards


def split_message(text: str, max_length: int = MAX_MESSAGE_LENGTH) -> List[str]:
    """
    Split a long message into multiple messages that fit within Telegram's limit.
    
    Args:
        text: The text to split
        max_length: Maximum length per message (default: 4096)
    
    Returns:
        List of message strings, each within the limit
    """
    if len(text) <= max_length:
        return [text]
    
    messages = []
    current_message = ""
    
    # Split by newlines first to preserve paragraph structure
    paragraphs = text.split('\n')
    
    for paragraph in paragraphs:
        # If a single paragraph is too long, split it by sentences
        if len(paragraph) > max_length:
            # First, add current message if it exists
            if current_message:
                messages.append(current_message.strip())
                current_message = ""
            
            # Split the long paragraph by sentences
            sentences = paragraph.split('. ')
            for i, sentence in enumerate(sentences):
                # Add period back except for last sentence if it's not the last in paragraph
                if i < len(sentences) - 1:
                    sentence += '. '
                elif paragraph.endswith('.'):
                    sentence += '.'
                
                if len(current_message) + len(sentence) + 1 <= max_length:
                    current_message += sentence + " "
                else:
                    if current_message:
                        messages.append(current_message.strip())
                    current_message = sentence + " "
        else:
            # Check if adding this paragraph would exceed limit
            if len(current_message) + len(paragraph) + 1 <= max_length:
                current_message += paragraph + "\n"
            else:
                if current_message:
                    messages.append(current_message.strip())
                current_message = paragraph + "\n"
    
    # Add remaining message
    if current_message:
        messages.append(current_message.strip())
    
    return messages if messages else [text[:max_length]]


def split_keyboard(
    keyboard: InlineKeyboardMarkup,
    max_buttons: int = MAX_BUTTONS_PER_MESSAGE
) -> List[InlineKeyboardMarkup]:
    """
    Split a keyboard with too many buttons into multiple keyboards.
    
    Args:
        keyboard: The keyboard to split
        max_buttons: Maximum buttons per keyboard (default: 100)
    
    Returns:
        List of keyboards, each with at most max_buttons
    """
    if not keyboard.inline_keyboard:
        return [keyboard]
    
    # Flatten all buttons
    all_buttons: List[InlineKeyboardButton] = []
    for row in keyboard.inline_keyboard:
        all_buttons.extend(row)
    
    if len(all_buttons) <= max_buttons:
        return [keyboard]
    
    # Split buttons into chunks
    keyboards = []
    for i in range(0, len(all_buttons), max_buttons):
        chunk = all_buttons[i:i + max_buttons]
        builder = InlineKeyboardBuilder()
        
        # Add buttons one per row for better readability
        for button in chunk:
            builder.button(
                text=button.text,
                callback_data=button.callback_data,
                url=button.url
            )
            builder.adjust(1)
        
        keyboards.append(builder.as_markup())
    
    return keyboards


async def send_long_message(
    bot,
    chat_id: int,
    text: str,
    keyboard: InlineKeyboardMarkup = None,
    **kwargs
) -> List:
    """
    Send a message that may exceed Telegram's limits by splitting it into multiple messages.
    
    Args:
        bot: The Telegram bot instance
        chat_id: Chat ID to send message to
        text: Message text (will be split if too long)
        keyboard: Optional inline keyboard (will be split if too many buttons)
        **kwargs: Additional arguments to pass to bot.send_message
    
    Returns:
        List of sent message objects
    """
    sent_messages = []
    
    # Split text if needed
    text_parts = split_message(text)
    
    # Split keyboard if needed
    keyboards = [keyboard] if keyboard else [None]
    if keyboard:
        keyboards = split_keyboard(keyboard)
    
    # Determine how to distribute keyboards across messages
    # If we have multiple text parts and multiple keyboards, attach keyboards to last messages
    keyboard_index = 0
    
    for i, text_part in enumerate(text_parts):
        # Attach keyboard to the last text part, or distribute if we have multiple keyboards
        current_keyboard = None
        if keyboards:
            if len(text_parts) == 1:
                # Single message, use first keyboard
                current_keyboard = keyboards[0] if keyboard_index < len(keyboards) else None
            elif i == len(text_parts) - 1:
                # Last message, attach remaining keyboards
                if keyboard_index < len(keyboards):
                    current_keyboard = keyboards[keyboard_index]
                    keyboard_index += 1
        
        message_kwargs = {**kwargs}
        if current_keyboard:
            message_kwargs['reply_markup'] = current_keyboard
        
        message = await bot.send_message(
            chat_id=chat_id,
            text=text_part,
            **message_kwargs
        )
        sent_messages.append(message)
    
    # If we have more keyboards than text parts, send them as separate messages
    while keyboard_index < len(keyboards):
        # Only send if keyboard has buttons
        if keyboards[keyboard_index] and keyboards[keyboard_index].inline_keyboard:
            message = await bot.send_message(
                chat_id=chat_id,
                text="Please select an option:",
                reply_markup=keyboards[keyboard_index],
                **kwargs
            )
            sent_messages.append(message)
        keyboard_index += 1
    
    return sent_messages

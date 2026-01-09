import logging

from aiogram import Bot, Router, F
from aiogram.filters import CommandStart
from aiogram.types import Message
from aiogram.utils.markdown import hbold

from src.core import settings
from src.utils import process_audio_message
from src.agents.prompt_agent import generate_simple_response


WEBHOOK_PATH = settings.WEBHOOK_PATH
WEBHOOK_SECRET = settings.WEBHOOK_SECRET
BASE_WEBHOOK_URL = settings.BASE_WEBHOOK_URL


router = Router()


@router.message(CommandStart())
async def command_start_handler(message: Message) -> None:
    """
    This handler receives messages with `/start` command
    """
    await message.answer(f"Hello, {hbold(message.from_user.full_name)}!")


@router.message(F.voice)
async def audio_message_handler(message: Message) -> None:
    status_message = await message.answer("Processing your audio...")

    try:
        audio_file_id = message.voice.file_id
        user_id = message.from_user.id
        
        # Process audio: download, convert, transcribe, and cleanup files automatically
        transcribed_text = await process_audio_message(message.bot, audio_file_id, user_id)
        
        # Generate and send response (files are already deleted at this point)
        response_audio = await generate_simple_response(transcribed_text)
        await status_message.edit_text(response_audio)

    except Exception as e:
        await message.answer("Error occurred when transcribing audio.")
        logging.exception("Error processing audio message")
    

@router.message()
async def text_request_handler(message: Message) -> None:
    """
    By default, message handler will handle all message types (like text, photo, sticker etc.)
    """
    try:
        user_input = message.text 
        # Send an llm response
        response_text = await generate_simple_response(user_input)
        await message.answer(user_input)
    except TypeError:
        await message.answer("Nice try!")


async def on_startup(bot: Bot) -> None:
    """
    If you have a self-signed SSL certificate, then you will need to send a public
    certificate to Telegram
    """
    await bot.set_webhook(f"{BASE_WEBHOOK_URL}{WEBHOOK_PATH}", secret_token=WEBHOOK_SECRET)
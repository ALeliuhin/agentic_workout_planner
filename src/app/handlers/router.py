from aiogram import Bot, Router, F
from aiogram.filters import CommandStart
from aiogram.types import Message
from aiogram.utils.markdown import hbold

from src.core import settings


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
    """
    This handler is called when receiving an audio message.
    """
    await message.reply("Received your audio message!")


@router.message()
async def text_request_handler(message: Message) -> None:
    """
    By default, message handler will handle all message types (like text, photo, sticker etc.)
    """
    try:
        user_input = message.text 
        # Send an llm response
        # response = await generate_simple_response(user_input)
        await message.answer(user_input)
    except TypeError:
        await message.answer("Nice try!")


async def on_startup(bot: Bot) -> None:
    """
    If you have a self-signed SSL certificate, then you will need to send a public
    certificate to Telegram
    """
    await bot.set_webhook(f"{BASE_WEBHOOK_URL}{WEBHOOK_PATH}", secret_token=WEBHOOK_SECRET)
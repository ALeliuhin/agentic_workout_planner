import logging
import sys
from os import getenv
from dotenv import load_dotenv
from pathlib import Path

from aiohttp import web

from aiogram import Bot, Dispatcher, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.types import Message, user
from aiogram.utils.markdown import hbold
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application

from src.core import settings
from src.test import generate_simple_response

# Note: The original code was taken from the official aiogram website
# https://docs.aiogram.dev/


# Import settings from src.core.config and assign the required variables
TG_BOT_TOKEN = settings.TG_BOT_TOKEN

WEB_SERVER_HOST = settings.WEB_SERVER_HOST
WEB_SERVER_PORT = settings.WEB_SERVER_PORT

WEBHOOK_PATH = settings.WEBHOOK_PATH
WEBHOOK_SECRET = settings.WEBHOOK_SECRET
BASE_WEBHOOK_URL = settings.BASE_WEBHOOK_URL


# All handlers should be attached to the Router (or Dispatcher)
router = Router()


@router.message(CommandStart())
async def command_start_handler(message: Message) -> None:
    """
    This handler receives messages with `/start` command
    """
    await message.answer(f"Hello, {hbold(message.from_user.full_name)}!")


@router.message()
async def llm_request_handler(message: Message) -> None:
    """
    By default, message handler will handle all message types (like text, photo, sticker etc.)
    """
    try:
        user_input = message.text 
        # Send an llm response
        response = await generate_simple_response(user_input)
        await message.answer(response)
    except TypeError:
        await message.answer("Nice try!")

async def on_startup(bot: Bot) -> None:
    """
    If you have a self-signed SSL certificate, then you will need to send a public
    certificate to Telegram
    """
    await bot.set_webhook(f"{BASE_WEBHOOK_URL}{WEBHOOK_PATH}", secret_token=WEBHOOK_SECRET)


def main() -> None:
    # Dispatcher is a root router
    dp = Dispatcher()
    # ... and all other routers should be attached to Dispatcher
    dp.include_router(router)

    # Register startup hook to initialize webhook
    dp.startup.register(on_startup)

    # Initialize Bot instance with default bot properties which will be passed to all API calls
    bot = Bot(token=TG_BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))

    # Create aiohttp.web.Application instance
    app = web.Application()

    # Create an instance of request handler,
    # aiogram has few implementations for different cases of usage
    # In this example we use SimpleRequestHandler which is designed to handle simple cases
    webhook_requests_handler = SimpleRequestHandler(
        dispatcher=dp,
        bot=bot,
        secret_token=WEBHOOK_SECRET,
    )
    # Register webhook handler on application
    webhook_requests_handler.register(app, path=WEBHOOK_PATH)

    # Mount dispatcher startup and shutdown hooks to aiohttp application
    setup_application(app, dp, bot=bot)

    # And finally start webserver
    web.run_app(app, host=WEB_SERVER_HOST, port=int(WEB_SERVER_PORT))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)
    main()
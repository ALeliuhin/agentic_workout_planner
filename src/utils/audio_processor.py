import os
import ffmpeg

from aiogram import Bot
from faster_whisper import WhisperModel

# Fast model for interpreting voice messages as text
model = WhisperModel("tiny", device="cpu", compute_type="int8")

async def download_file_from_telegram(bot: Bot, file_id: str) -> str:

    ogg_path = "files/input.ogg"

    os.makedirs("files", exist_ok=True)

    # Download Telegram file
    file = await bot.get_file(file_id)
    await bot.download_file(file.file_path, ogg_path)

    return ogg_path


def convert_ogg_to_wav(ogg_path: str, wav_path: str = "files/input.wav") -> str:
    """
    Converts an OGG audio file to a WAV file with 1 audio channel (mono) and 48kHz sample rate (Telegram's default).
    """
    try:
        (
            ffmpeg
            .input(ogg_path)
            .output(wav_path, ac=1, ar=48000)
            .overwrite_output()
            .run(quiet=True)
        )
    
        return wav_path
    except Exception as e:
        raise RuntimeError(f"Failed to convert '{ogg_path}' to WAV: {e}")


def convert_audio_to_text(audio_file_path: str) -> str:
    """
    Converts user's audio message to text
    """
    segments, info = model.transcribe(audio_file_path, beam_size=5)
    text = " ".join([segment.text for segment in segments])
    return text.strip()


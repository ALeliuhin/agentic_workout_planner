import os
import logging
import ffmpeg
from datetime import datetime

from aiogram import Bot
from faster_whisper import WhisperModel

# Fast model for interpreting voice messages as text
model = WhisperModel("tiny", device="cpu", compute_type="int8")

async def download_file_from_telegram(bot: Bot, file_id: str, user_id: int) -> str:
    """
    Downloads a file from Telegram and saves it with a name based on user_id and timestamp.
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    ogg_path = f"files/{user_id}_{timestamp}.ogg"

    os.makedirs("files", exist_ok=True)

    # Download Telegram file
    file = await bot.get_file(file_id)
    await bot.download_file(file.file_path, ogg_path)

    return ogg_path


def convert_ogg_to_wav(ogg_path: str, wav_path: str = None) -> str:
    """
    Converts an OGG audio file to a WAV file with 1 audio channel (mono) and 48kHz sample rate (Telegram's default).
    If wav_path is not provided, it will be generated from ogg_path by replacing the extension.
    """
    if wav_path is None:
        # Generate wav_path from ogg_path by replacing extension
        wav_path = ogg_path.rsplit('.', 1)[0] + '.wav'
    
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


def cleanup_audio_files(ogg_path: str, wav_path: str) -> None:
    """
    Deletes audio files (OGG and WAV) if they exist.
    Logs warnings if deletion fails but doesn't raise exceptions.
    """
    if ogg_path and os.path.exists(ogg_path):
        try:
            os.remove(ogg_path)
        except Exception as e:
            logging.warning(f"Failed to delete OGG file {ogg_path}: {e}")
    
    if wav_path and os.path.exists(wav_path):
        try:
            os.remove(wav_path)
        except Exception as e:
            logging.warning(f"Failed to delete WAV file {wav_path}: {e}")


async def process_audio_message(bot: Bot, file_id: str, user_id: int) -> str:
    """
    Complete audio processing pipeline: downloads, converts, transcribes, and cleans up files.
    Returns the transcribed text. Files are automatically deleted after transcription.
    """
    ogg_path = None
    wav_path = None
    
    try:
        # Download and convert
        ogg_path = await download_file_from_telegram(bot, file_id, user_id)
        wav_path = convert_ogg_to_wav(ogg_path=ogg_path)
        
        # Transcribe
        transcribed_text = convert_audio_to_text(wav_path)
        
        # Clean up files immediately after transcription (before generating response)
        cleanup_audio_files(ogg_path, wav_path)
        
        return transcribed_text
    except Exception as e:
        # Ensure cleanup happens even if transcription fails
        cleanup_audio_files(ogg_path, wav_path)
        raise


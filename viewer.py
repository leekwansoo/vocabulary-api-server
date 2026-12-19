"""
viewer.py

Display vocabulary words with audio playback.

Usage examples:
  # Standalone mode
  python viewer.py

  # Import and use in other scripts
  from viewer import view_trigger_standalone
  view_trigger_standalone()
"""
import asyncio
import base64
import ctypes
import random
import re
import sys
import time
import uuid
import webbrowser
import tempfile
from datetime import datetime
from pathlib import Path

from utils.json_manager import load_vocabulary_from_file
from utils.json2html import render_vocabulary_html
from utils.app_paths import data_root

# Get the env variables for SMTP server configuration

def get_today_iso_date():
    # Use local date for comparison (strip time)
    return datetime.now().date().isoformat()


def build_html_from_vocabulary(words):
    # Build plain text and simple HTML
    lines = []
    html_lines = ["<html><body>", "<h2>Today's Mailed Words</h2>", "<ul>"]

    for w in words:
        print("Processing word for email content:", w)
        word = w.get('word', '')
        meaning = w.get('meaning', '')
        phrase = w.get('phrase', '')
        media = w.get('media', '')
        
        
        lines.append(f"- {word} | {meaning} | {phrase} | {media}")
        html_lines.append(f"<li><strong>{word}</strong> &mdash; {meaning}<br/><em>{phrase}</em><br/><em>{media}</em></li>")

    html_lines.append("</ul>")
    html_lines.append("</body></html>")

    plain = "\n".join(lines)
    html = "\n".join(html_lines)
    return plain, html


def select_viewer_words(number_of_words=3):
    vocabulary_file = data_root(Path(__file__).resolve().parent) / "level1.json"
    words = load_vocabulary_from_file(str(vocabulary_file))
    return random.sample(words, min(number_of_words, len(words)))


def _play_windows_audio(audio_file):
    winmm = ctypes.windll.winmm
    send = winmm.mciSendStringW
    send.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
    send.restype = ctypes.c_uint
    get_error = winmm.mciGetErrorStringW
    get_error.argtypes = [ctypes.c_uint, ctypes.c_wchar_p, ctypes.c_uint]
    get_error.restype = ctypes.c_bool
    alias = f"vocabulary_{uuid.uuid4().hex}"

    def command(value):
        error = send(value, None, 0, None)
        if error:
            message = ctypes.create_unicode_buffer(256)
            if not get_error(error, message, len(message)):
                message.value = f"Windows audio error {error}"
            raise RuntimeError(f"Automatic audio playback failed: {message.value}")

    command(f'open "{audio_file}" type mpegvideo alias {alias}')
    try:
        command(f"play {alias} wait")
    finally:
        command(f"close {alias}")


def _show_words(selected_words, hold_time):
    if not selected_words:
        print("No words selected.")
        return []

    temp_dir = Path(tempfile.mkdtemp(prefix="vocab_viewer_"))
    word_dir = data_root(Path(__file__).resolve().parent) / "word"
    word_dir.mkdir(parents=True, exist_ok=True)
    html_files = []
    audio_files = []
    native_playback = sys.platform == "win32"
    for index, word in enumerate(selected_words, start=1):
        html_content, audio_data = render_vocabulary_html(word)
        html_file = temp_dir / f"word_{index}.html"
        html_file.write_text(html_content, encoding="utf-8")
        html_files.append(str(html_file))

        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', word.get("word", "")).strip(". ")
        (word_dir / f"{name or f'word_{index}'}.html").write_text(html_content, encoding="utf-8")
        if native_playback:
            if not audio_data or not audio_data.startswith("data:audio/mpeg;base64,"):
                raise RuntimeError(f"Could not generate automatic audio for {word.get('word', '')}.")
            audio_file = temp_dir / f"word_{index}.mp3"
            audio_file.write_bytes(base64.b64decode(audio_data.partition(",")[2], validate=True))
            audio_files.append(audio_file)

    for index, html_file in enumerate(html_files):
        page_url = Path(html_file).as_uri() + ("#native-playback" if native_playback else "")
        if not webbrowser.open(page_url):
            raise RuntimeError(f"Could not open vocabulary page: {html_file}")
        started = time.monotonic()
        if native_playback:
            _play_windows_audio(audio_files[index])
        if index < len(html_files) - 1:
            remaining = hold_time - (time.monotonic() - started)
            if remaining > 0:
                time.sleep(remaining)
    return html_files


def view_trigger_standalone(number_of_words=3, hold_time=10):
    """Open random level 1 words in a browser, with a pause between words."""
    return _show_words(select_viewer_words(number_of_words), hold_time)


async def view_trigger(words=None, to_addr=None):
    """Display selected words without blocking the caller's event loop."""
    selected_words = words if words is not None else select_viewer_words()
    if not selected_words:
        return {"status": "no_selected_words", "selected_words": []}
    await asyncio.to_thread(_show_words, selected_words, 10)
    return {"status": "viewed", "selected_words": selected_words}


if __name__ == "__main__":
    view_trigger_standalone()
    
import asyncio, requests, base64, binascii, json
import ipaddress, logging, os, random, tempfile
from contextlib import closing
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Literal
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse, JSONResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn

from media_function import initialize_media_directory, initialize_audio_directory
from utils.app_paths import data_root
from utils.word_functions import (
    add_word_to_json,
    update_word_in_json,
    load_word_pools, 
    create_audio_file, 
    cleanup_audio_file,
    DEFAULT_CATEGORIES,
    DEFAULT_VOCABULARY_FILE,
    LEVEL_DESCRIPTIONS,
    SPEED_OPTIONS,
    SPEED_LABELS
)

from utils.json_manager import (
    delete_word_from_json,
    load_vocabulary_with_expressions,
    # load_vocabulary_from_file,
    load_learned_words,
    save_word_pools_to_file,
    save_learned_words_to_file,
    save_to_learned,
    save_to_mailed,
    save_mailed_words_to_file,
    load_mailed_words,
    load_mailed_words,
    delete_word_from_file,
    update_word_audio,
)

from utils.photo_phrase import generate_photo_phrase

# Initialize directories
initialize_media_directory()
initialize_audio_directory()
RESOURCE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = data_root(RESOURCE_ROOT)
viewer_lock = Lock()
vocabulary_lock = Lock()
logger = logging.getLogger(__name__)

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

templates = Jinja2Templates(directory=RESOURCE_ROOT / "templates")
app.mount("/media", StaticFiles(directory=PROJECT_ROOT / "media"), name="media")
app.mount("/audio", StaticFiles(directory=PROJECT_ROOT / "audio"), name="audio")

@app.get("/")
async def root(request: Request):
    return templates.TemplateResponse(request=request, name="index.html")

@app.get("/add_word")
async def add_word_page(request: Request):
    return templates.TemplateResponse(request=request, name="add_word.html")

class MediaUpload(BaseModel):
    name: str
    content: str

class WordSubmission(BaseModel):
    word: str
    meaning: str
    expressions: list[str] = []
    phrase: str = ""
    media: str = ""
    category: Literal["general", "science", "business", "literature", "travel", "history", "geography", "health"] = "general"
    difficulty: Literal[1, 2, 3] = 1
    original_level: Literal[1, 2, 3] | None = None
    upload: MediaUpload | None = None

@app.post("/add_word")
def add_word(submission: WordSubmission):
    with vocabulary_lock:
        return save_word(submission)


def save_word(submission: WordSubmission):
    level = submission.original_level or submission.difficulty
    path = PROJECT_ROOT / f"level{level}.json"
    with path.open(encoding="utf-8") as file:
        data = json.load(file)

    entry = {
        "word": submission.word,
        "meaning": submission.meaning,
        "expressions": [expression.strip() for expression in submission.expressions if expression.strip()],
        "phrase": submission.phrase,
        "media": submission.media,
    }

    if submission.original_level is not None:
        found = False
        for entries in data.values():
            if isinstance(entries, list):
                for index, existing in enumerate(entries):
                    if existing.get("word", "").lower() == submission.word.lower():
                        entries[index] = entry
                        found = True
                        break
            if found:
                break
        if not found:
            raise HTTPException(status_code=404, detail="Word not found in the original level.")
    else:
        data.setdefault(submission.category, []).append(entry)

    if submission.upload is not None:
        name = submission.upload.name
        if (not name or name in (".", "..") or "/" in name or "\\" in name
                or ":" in name or Path(name).suffix.lower() not in (".mp4", ".jpg", ".wav")):
            raise HTTPException(status_code=400, detail="Invalid media filename or file type.")
        try:
            content = base64.b64decode(submission.upload.content, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(status_code=400, detail="Invalid media file data.")
        (PROJECT_ROOT / "media" / name).write_bytes(content)

    with path.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
    return {"message": f"Word '{submission.word}' {'updated' if submission.original_level else 'added'} successfully."}


@app.get("/health")
async def health_check():
    return {"status": "ok"}

@app.get("/get_all_words/{level}")
async def get_all_words(level: Literal["1", "2", "3", "learned", "mailed"]):
    if level == "learned":
        words = load_learned_words(str(PROJECT_ROOT / "learned.json"))
    elif level == "mailed":
        words = load_mailed_words(str(PROJECT_ROOT / "mailed.json"))
    else:
        words = load_vocabulary_with_expressions(level)
    print(f"Loaded {len(words)} words for level {level}")
    return {"words": words}


def local_mailer_only(request: Request):
    try:
        local_client = request.client is not None and ipaddress.ip_address(request.client.host).is_loopback
    except ValueError:
        local_client = False
    host = request.url.hostname
    if not local_client or host not in ("localhost", "127.0.0.1", "::1"):
        raise HTTPException(status_code=403, detail="The mailer is available only on this computer.")
    origin = request.headers.get("origin")
    if origin:
        try:
            parsed = urlsplit(origin)
        except ValueError:
            raise HTTPException(status_code=403, detail="Invalid request origin.")
        if (parsed.scheme, parsed.netloc) != (request.url.scheme, request.url.netloc):
            raise HTTPException(status_code=403, detail="Cross-origin mailer requests are not allowed.")


def local_viewer_only(request: Request):
    local_mailer_only(request)
    if request.headers.get("sec-fetch-site", "none") not in ("none", "same-origin"):
        raise HTTPException(status_code=403, detail="Cross-origin viewer requests are not allowed.")


class VocabularyImport(BaseModel):
    level: Literal[1, 2, 3]
    content: str


def validate_vocabulary(data):
    if not isinstance(data, dict):
        raise ValueError("Vocabulary must be an object of category arrays.")
    for category, entries in data.items():
        if not isinstance(category, str) or not category.strip() or not isinstance(entries, list):
            raise ValueError("Each category must have a name and contain an array of words.")
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("word"), str) or not entry["word"].strip():
                raise ValueError("Each entry must contain a non-empty word.")
            for field in ("meaning", "phrase", "media", "video", "audio"):
                if field in entry and not isinstance(entry[field], str):
                    raise ValueError(f"Entry field '{field}' must be text.")
            if "expressions" in entry and (
                not isinstance(entry["expressions"], list)
                or not all(isinstance(expression, str) for expression in entry["expressions"])
            ):
                raise ValueError("Entry field 'expressions' must be an array of text.")


@app.post("/api/import-vocabulary", dependencies=[Depends(local_viewer_only)])
def import_vocabulary(submission: VocabularyImport):
    try:
        incoming = json.loads(submission.content)
        validate_vocabulary(incoming)
    except (json.JSONDecodeError, ValueError) as error:
        raise HTTPException(status_code=400, detail=f"Invalid vocabulary JSON: {error}") from error

    path = PROJECT_ROOT / f"level{submission.level}.json"
    with vocabulary_lock:
        try:
            with path.open(encoding="utf-8") as file:
                existing = json.load(file)
        except FileNotFoundError:
            existing = {}
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            logger.exception("Could not read existing vocabulary file %s", path)
            raise HTTPException(status_code=500, detail="The existing level file is invalid; import was not saved.") from error

        try:
            validate_vocabulary(existing)
        except ValueError as error:
            logger.exception("Invalid existing vocabulary file %s", path)
            raise HTTPException(status_code=500, detail="The existing level file is invalid; import was not saved.") from error

        added = skipped = 0
        for category, entries in incoming.items():
            destination = existing.setdefault(category, [])
            words = {entry["word"].strip().casefold() for entry in destination}
            for entry in entries:
                key = entry["word"].strip().casefold()
                if key in words:
                    skipped += 1
                else:
                    destination.append(entry)
                    words.add(key)
                    added += 1

        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
                temporary_path = Path(file.name)
                json.dump(existing, file, ensure_ascii=False, indent=2)
            os.replace(temporary_path, path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
    return {"added": added, "skipped": skipped, "level": submission.level}

class PhraseRequest(BaseModel):
    word: str
    meaning: str = ""
    media: str = ""
    upload: MediaUpload | None = None


@app.post("/api/generate-phrase", dependencies=[Depends(local_viewer_only)])
def generate_phrase(submission: PhraseRequest):
    if not submission.word.strip():
        raise HTTPException(status_code=400, detail="Enter a photo title before generating a phrase.")

    image_name = submission.upload.name if submission.upload else submission.media
    if Path(image_name).suffix.lower() not in (".jpg", ".jpeg", ".png"):
        raise HTTPException(status_code=400, detail="Upload or select a JPG or PNG photo.")

    if submission.upload:
        try:
            image = base64.b64decode(submission.upload.content, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(status_code=400, detail="Invalid photo data.")
    else:
        root = PROJECT_ROOT.resolve()
        path = (root / submission.media).resolve()
        if not path.is_relative_to(root):
            raise HTTPException(status_code=400, detail="The photo must be inside the project directory.")
        try:
            image = path.read_bytes()
        except OSError as error:
            raise HTTPException(status_code=400, detail=f"Could not read the photo: {error}")

    if not image:
        raise HTTPException(status_code=400, detail="The photo is empty.")
    try:
        return {"phrase": generate_photo_phrase(submission.word, submission.meaning, image)}
    except (requests.RequestException, ValueError) as error:
        raise HTTPException(status_code=502, detail=f"Could not generate a phrase: {error}")

@app.get("/trigger", dependencies=[Depends(local_viewer_only)])
def trigger_page(request: Request):
    return templates.TemplateResponse(request=request, name="trigger.html", headers={
        "Content-Security-Policy": "frame-ancestors 'none'",
        "X-Frame-Options": "DENY",
    })


@app.post("/api/viewer/trigger", dependencies=[Depends(local_viewer_only)])
def trigger_viewer():
    from viewer import view_trigger

    if not viewer_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="The vocabulary viewer is already running.")
    try:
        return asyncio.run(view_trigger())
    except (OSError, RuntimeError) as error:
        logger.exception("Vocabulary viewer failed")
        raise HTTPException(status_code=500, detail="The vocabulary viewer failed. Check the server logs.") from error
    finally:
        viewer_lock.release()

def subscriber_store():
    from database import subscriber_db
    return subscriber_db

@app.get("/mail_handler", dependencies=[Depends(local_mailer_only)])
def mail_handler_page(request: Request):
    return templates.TemplateResponse(request=request, name="mail_handler.html", headers={
        "Content-Security-Policy": "frame-ancestors 'none'",
        "X-Frame-Options": "DENY",
    })

@app.get("/subscriber_handler", dependencies=[Depends(local_mailer_only)])
def subscriber_handler_page(request: Request):
    return templates.TemplateResponse(request=request, name="subscriber_handler.html", headers={
        "Content-Security-Policy": "frame-ancestors 'none'",
        "X-Frame-Options": "DENY",
    })

class SubscriberInput(BaseModel):
    email: str
    name: str
    level: Literal[1, 2, 3]
    media: str = ""

@app.get("/api/mailer/subscribers", dependencies=[Depends(local_mailer_only)])
def get_mailer_subscribers():
    return {"subscribers": subscriber_store().list_subscribers()}


@app.post("/api/mailer/subscribers", dependencies=[Depends(local_mailer_only)])
def add_mailer_subscriber(subscriber: SubscriberInput):
    if not subscriber.email.strip() or not subscriber.name.strip():
        raise HTTPException(status_code=400, detail="Name and email are required.")
    subscriber_store().add_subscriber(
        datetime.now().isoformat(), subscriber.email.strip(), subscriber.name.strip(),
        subscriber.level, subscriber.media.strip(),
    )
    return {"message": "Subscriber added."}

@app.put("/api/mailer/subscribers/{subscriber_id}", dependencies=[Depends(local_mailer_only)])
def update_mailer_subscriber(subscriber_id: int, subscriber: SubscriberInput):
    if not subscriber.email.strip() or not subscriber.name.strip():
        raise HTTPException(status_code=400, detail="Name and email are required.")
    with closing(subscriber_store().db_conn()) as conn, conn:
        cursor = conn.execute(
            "UPDATE subscribers SET email = ?, name = ?, level = ?, media = ? WHERE id = ?",
            (subscriber.email.strip(), subscriber.name.strip(), subscriber.level, subscriber.media.strip(), subscriber_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Subscriber not found.")
    return {"message": "Subscriber updated."}

@app.delete("/api/mailer/subscribers/{subscriber_id}", dependencies=[Depends(local_mailer_only)])
def delete_mailer_subscriber(subscriber_id: int):
    with closing(subscriber_store().db_conn()) as conn, conn:
        cursor = conn.execute("DELETE FROM subscribers WHERE id = ?", (subscriber_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Subscriber not found.")
    return {"message": "Subscriber deleted."}

def read_mailed_entries():
    path = PROJECT_ROOT / "mailed.json"
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as file:
        entries = json.load(file)
    if not isinstance(entries, list):
        raise HTTPException(status_code=500, detail="Mailed words file has an invalid format.")
    return entries

@app.get("/api/mailer/words/{level}", dependencies=[Depends(local_mailer_only)])
def get_mailer_words(level: Literal["1", "2", "3", "mailed"]):
    words = read_mailed_entries() if level == "mailed" else load_vocabulary_with_expressions(level)
    return {"words": words, "mailed": [entry["word"] for entry in read_mailed_entries()]}

class MailWordSelection(BaseModel):
    level: Literal["1", "2", "3"]
    word: str

class MailedWordEdit(BaseModel):
    meaning: str
    phrase: str = ""
    media: str = ""
    expressions: list[str] = []

@app.put("/api/mailer/words/mailed/{word}", dependencies=[Depends(local_mailer_only)])
def edit_mailed_word(word: str, edit: MailedWordEdit):
    entries = read_mailed_entries()
    entry = next((item for item in entries if item["word"].casefold() == word.casefold()), None)
    if entry is None:
        raise HTTPException(status_code=404, detail="Word not found.")
    entry.update(edit.model_dump())
    save_mailed_words_to_file(entries, str(PROJECT_ROOT / "mailed.json"))
    return {"message": "Word updated."}

@app.post("/api/mailer/words", dependencies=[Depends(local_mailer_only)])
def select_mail_word(selection: MailWordSelection):
    entries = read_mailed_entries()
    if any(entry["word"].casefold() == selection.word.casefold() for entry in entries):
        raise HTTPException(status_code=409, detail="Word is already in the mailed list.")
    word = next((entry for entry in load_vocabulary_with_expressions(selection.level)
                 if entry["word"].casefold() == selection.word.casefold()), None)
    if word is None:
        raise HTTPException(status_code=404, detail="Word not found.")
    entries.append({**word, "mailed_date": datetime.now().isoformat()})
    save_mailed_words_to_file(entries, str(PROJECT_ROOT / "mailed.json"))
    return {"message": "Word copied to mailed words."}

@app.post("/api/mailer/words/mailed/{word}/move-back", dependencies=[Depends(local_mailer_only)])
def move_mailed_word_back(word: str):
    entries = read_mailed_entries()
    entry = next((item for item in entries if item["word"].casefold() == word.casefold()), None)
    if entry is None:
        raise HTTPException(status_code=404, detail="Word not found.")
    with (PROJECT_ROOT / DEFAULT_VOCABULARY_FILE).open("a", encoding="utf-8") as file:
        file.write(f"{entry['word']} | {entry.get('meaning', '')} | {entry.get('phrase', '')} | {entry.get('category', 'General')}\n")
    remaining = [item for item in entries if item["word"].casefold() != word.casefold()]
    save_mailed_words_to_file(remaining, str(PROJECT_ROOT / "mailed.json"))
    return {"message": "Word moved back to the main vocabulary file."}

@app.delete("/api/mailer/words/{level}/{word}", dependencies=[Depends(local_mailer_only)])
def delete_mail_word(level: Literal["1", "2", "3", "mailed"], word: str):
    if level == "mailed":
        entries = read_mailed_entries()
        remaining = [entry for entry in entries if entry["word"].casefold() != word.casefold()]
        if len(remaining) == len(entries):
            raise HTTPException(status_code=404, detail="Word not found.")
        save_mailed_words_to_file(remaining, str(PROJECT_ROOT / "mailed.json"))
    else:
        with vocabulary_lock:
            if not delete_word_from_json(word, str(PROJECT_ROOT / f"level{level}.json")):
                raise HTTPException(status_code=404, detail="Word not found or could not be deleted.")
    return {"message": "Word removed."}

@app.get("/api/mailer/preview", dependencies=[Depends(local_mailer_only)])
def preview_mailer_words():
    words = load_vocabulary_with_expressions("1")
    return {"words": random.sample(words, min(3, len(words)))}

@app.post("/api/mailer/send", dependencies=[Depends(local_mailer_only)])
async def send_mailer_words():
    from utils.mail_handler import mail_trigger

    read_mailed_entries()
    recipients = list(dict.fromkeys(sub.email for sub in subscriber_store().list_subscribers() if sub.email))
    result = await mail_trigger(to_addr=recipients, mailed_file=str(PROJECT_ROOT / "mailed.json"))
    if not result:
        raise HTTPException(status_code=502, detail="Mail could not be sent or marked as sent; check the server logs before retrying.")
    if result.get("status") == "failed_to_send_email":
        raise HTTPException(status_code=502, detail="Mail could not be sent; check the server logs.")
    return result

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)

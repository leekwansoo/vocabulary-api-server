import os
import shutil
import tempfile
from pathlib import Path


DATA_DIR_ENV = "_VOCABULARY_ONEFILE_DATA_DIR"
SEED_FILES = (
    "level1.json", "level2.json", "level3.json", "learned.json",
    "mailed.json", "vocabulary.txt", "subscribers.db",
)
SEED_DIRECTORIES = ("media", "audio")


def data_root(default: Path) -> Path:
    directory = os.environ.get(DATA_DIR_ENV)
    return Path(directory) if directory else default


def _copy_if_missing(source: Path, destination: Path) -> None:
    if destination.exists():
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=".vocabulary-seed-", dir=destination.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as target, source.open("rb") as original:
            shutil.copyfileobj(original, target)
        try:
            os.link(temporary, destination)
        except FileExistsError:
            pass
    finally:
        temporary.unlink()


def seed_data(resource_root: Path, destination_root: Path) -> None:
    destination_root.mkdir(parents=True, exist_ok=True)
    for name in SEED_FILES:
        _copy_if_missing(resource_root / name, destination_root / name)
    for name in SEED_DIRECTORIES:
        source_dir = resource_root / name
        (destination_root / name).mkdir(parents=True, exist_ok=True)
        for source in source_dir.rglob("*"):
            if source.is_file():
                _copy_if_missing(source, destination_root / name / source.relative_to(source_dir))

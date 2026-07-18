"""Общие вспомогательные функции для конвертера."""
import os
import re
import json
import zipfile
import hashlib
from typing import Optional

VALID_BEDROCK_VERSION = "1.21.0"
KNOWN_BEDROCK_VERSIONS = [
    "1.20.0", "1.20.1", "1.21.0", "1.21.1", "1.21.2", "1.21.3", "1.21.4",
]


def sanitize_name(name: str) -> str:
    """Приводит имя к безопасному идентификатору для Bedrock (snake_case)."""
    if not name:
        return "unknown"
    name = name.strip().lower()
    name = os.path.basename(name)
    name = re.sub(r"\.(png|json|ogg|lang|class|jar)$", "", name)
    name = re.sub(r"[^a-z0-9]+", "_", name)
    name = name.strip("_")
    return name or "unknown"


def namespace_from_name(mod_name: str) -> str:
    """Создаёт уникальное пространство имён (namespace) из названия мода."""
    base = sanitize_name(mod_name)
    return base[:32] if base else "converted_mod"


def read_zip_text(zf: zipfile.ZipFile, path: str) -> Optional[str]:
    """Читает текстовый файл из zip-архива, None если нет/бинарный."""
    try:
        data = zf.read(path)
        return data.decode("utf-8", errors="replace")
    except (KeyError, OSError):
        return None


def find_first(zf: zipfile.ZipFile, *names: str) -> Optional[str]:
    """Ищет первый из перечисленных файлов в архиве и возвращает его путь."""
    for n in names:
        if n in zf.namelist():
            return n
    lower = [n.lower() for n in names]
    for entry in zf.namelist():
        low = entry.lower()
        for n in lower:
            if low.endswith(n) or n in low:
                return entry
    return None


def safe_mkdir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def write_json(path: str, data: dict, indent: int = 2) -> None:
    safe_mkdir(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=indent, ensure_ascii=False)
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n")


def file_hash(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()[:12]


def human_size(num: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if abs(num) < 1024.0:
            return f"{num:.1f}{unit}"
        num /= 1024.0
    return f"{num:.1f}TB"


def list_jar_files(folder: str) -> list:
    """Возвращает список .jar файлов в папке (без рекурсии)."""
    if not os.path.isdir(folder):
        return []
    return sorted(
        os.path.join(folder, f)
        for f in os.listdir(folder)
        if f.lower().endswith(".jar") and os.path.isfile(os.path.join(folder, f))
    )

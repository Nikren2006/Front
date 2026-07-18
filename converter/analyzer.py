"""Анализ Java .jar архивов (Forge/Fabric) и извлечение метаданных/ресурсов."""
import os
import re
import json
import zipfile
from typing import Optional

import converter.utils as u


class ModAnalysis:
    """Результат анализа одного Java-мода."""

    def __init__(self, jar_path: str):
        self.jar_path = jar_path
        self.file_name = os.path.basename(jar_path)
        self.name = u.sanitize_name(self.file_name)
        self.display_name = self.name
        self.version = "1.0.0"
        self.description = ""
        self.authors = []
        self.loader = "unknown"  # forge / fabric / unknown
        self.blocks = []          # имена блоков
        self.items = []           # имена предметов
        self.recipes = []         # сырые рецепты (dict)
        self.textures = {}        # имя -> (path_in_jar, bytes)
        self.models = []          # пути моделей
        self.sounds = []          # пути звуков
        self.lang = {}            # locale -> {key: value}
        self.classes = []         # имена классов (для отчёта о логике)
        self.warnings = []

    def summary(self) -> str:
        return (
            f"{self.display_name} [{self.loader}] v{self.version}\n"
            f"  блоков: {len(self.blocks)}  предметов: {len(self.items)}  "
            f"рецептов: {len(self.recipes)}  текстур: {len(self.textures)}\n"
            f"  классов (логика): {len(self.classes)}"
        )


def _parse_fabric_mod_json(zf: zipfile.ZipFile, a: ModAnalysis):
    p = u.find_first(zf, "fabric.mod.json")
    if not p:
        return False
    txt = u.read_zip_text(zf, p)
    if not txt:
        return False
    try:
        data = json.loads(txt)
    except json.JSONDecodeError:
        a.warnings.append("fabric.mod.json повреждён")
        return False
    a.loader = "fabric"
    a.name = u.sanitize_name(data.get("id", a.name))
    a.display_name = data.get("name", a.display_name)
    a.version = str(data.get("version", a.version))
    a.description = data.get("description", a.description)
    md = data.get("metadata", {})
    if isinstance(md, dict):
        a.authors = md.get("authors", []) or []
    return True


def _parse_forge_mcmod_info(zf: zipfile.ZipFile, a: ModAnalysis):
    p = u.find_first(zf, "mcmod.info")
    if not p:
        return False
    txt = u.read_zip_text(zf, p)
    if not txt:
        return False
    try:
        data = json.loads(txt)
        if isinstance(data, list):
            data = data[0] if data else {}
        elif isinstance(data, dict) and "modList" in data:
            data = data["modList"][0] if data["modList"] else {}
    except json.JSONDecodeError:
        a.warnings.append("mcmod.info повреждён")
        return False
    a.loader = "forge"
    a.name = u.sanitize_name(data.get("modid", a.name))
    a.display_name = data.get("name", a.display_name)
    a.version = str(data.get("version", a.version))
    a.description = data.get("description", a.description)
    a.authors = data.get("authorList", []) or []
    return True


def _parse_forge_mods_toml(zf: zipfile.ZipFile, a: ModAnalysis):
    p = u.find_first(zf, "META-INF/mods.toml")
    if not p:
        return False
    txt = u.read_zip_text(zf, p)
    if not txt:
        return False
    a.loader = "forge"
    # простой парсинг ключ=значение для секции mods
    modid = re.search(r"modId\s*=\s*[\"']([^\"']+)[\"']", txt)
    name = re.search(r"displayName\s*=\s*[\"']([^\"']+)[\"']", txt)
    ver = re.search(r"version\s*=\s*[\"']([^\"']+)[\"']", txt)
    desc = re.search(r"description\s*=\s*[\"']([^\"']+)[\"']", txt)
    if modid:
        a.name = u.sanitize_name(modid.group(1))
    if name:
        a.display_name = name.group(1)
    if ver:
        a.version = ver.group(1)
    if desc:
        a.description = desc.group(1)
    return True


def _guess_blocks_items_from_classes(a: ModAnalysis, names: list):
    """Эвристика: имена классов часто содержат сущности мода."""
    for n in names:
        low = n.lower()
        if low.endswith(".class") and "$" not in n:
            base = os.path.basename(n)[:-6]
            if re.search(r"block", low) or re.search(r"tile", low):
                a.blocks.append(u.sanitize_name(base))
            elif re.search(r"item", low):
                a.items.append(u.sanitize_name(base))


def _extract_resources(zf: zipfile.ZipFile, a: ModAnalysis):
    names = zf.namelist()
    for entry in names:
        low = entry.lower()
        # текстуры
        if low.endswith(".png"):
            # путь вида assets/<mod>/textures/...
            parts = entry.split("/")
            label = u.sanitize_name(parts[-1])
            try:
                a.textures[label] = (entry, zf.read(entry))
            except Exception:
                pass
        elif low.endswith(".ogg"):
            a.sounds.append(entry)
        elif low.endswith(".json"):
            # рецепты (forge/fabric): data/<mod>/recipes/... или assets/.../models
            if re.search(r"(^|/)recipes/", entry) or "/recipe/" in entry:
                try:
                    txt = u.read_zip_text(zf, entry)
                    if txt:
                        a.recipes.append(json.loads(txt))
                except Exception:
                    pass
            elif re.search(r"(^|/)models/(block|item)/", entry):
                a.models.append(entry)
        elif low.endswith(".lang"):
            locale = "en_US"
            m = re.search(r"(?:lang/)([a-z_]+)\.lang", entry)
            if m:
                locale = m.group(1)
            txt = u.read_zip_text(zf, entry) or ""
            for line in txt.splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                a.lang.setdefault(locale, {})[k.strip()] = v.strip()


def analyze_jar(jar_path: str) -> ModAnalysis:
    """Полный анализ .jar файла."""
    a = ModAnalysis(jar_path)
    if not os.path.isfile(jar_path):
        a.warnings.append("файл не найден")
        return a
    try:
        with zipfile.ZipFile(jar_path) as zf:
            names = zf.namelist()
            a.classes = [n for n in names if n.endswith(".class")]
            # метаданные (порядок: fabric -> forge mcmod -> mods.toml)
            if not _parse_fabric_mod_json(zf, a):
                if not _parse_forge_mcmod_info(zf, a):
                    _parse_forge_mods_toml(zf, a)
            if a.loader == "unknown":
                # пытаемся угадать по наличию forge/fabric классов
                joined = " ".join(names).lower()
                if "net/minecraftforge" in joined or "mcmod.info" in joined:
                    a.loader = "forge"
                elif "net/fabricmc" in joined or "fabricmc" in joined:
                    a.loader = "fabric"
            _guess_blocks_items_from_classes(a, names)
            _extract_resources(zf, a)
            # имя по умолчанию из пути если не распознано
            if a.name == "unknown":
                a.name = u.sanitize_name(a.file_name)
    except zipfile.BadZipFile:
        a.warnings.append("не является корректным .jar (zip) архивом")
    except Exception as e:  # noqa
        a.warnings.append(f"ошибка чтения: {e}")
    return a

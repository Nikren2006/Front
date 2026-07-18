"""Генерация структуры Bedrock-аддона из результата анализа Java-мода."""
import os
import json
import uuid
from typing import Optional

import converter.utils as u
from converter.analyzer import ModAnalysis


def _uuid5(namespace: str, name: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"bedrockconv:{namespace}:{name}"))


def generate_addon(a: ModAnalysis, output_root: str, bedrock_version: str) -> str:
    """Создаёт папку аддона и возвращает путь к ней."""
    ns = u.namespace_from_name(a.name)
    addon_dir = os.path.join(output_root, f"{ns}_bedrock_addon")
    u.safe_mkdir(addon_dir)

    bp = os.path.join(addon_dir, "behavior_pack")
    rp = os.path.join(addon_dir, "resource_pack")
    u.safe_mkdir(bp)
    u.safe_mkdir(rp)

    _write_manifests(a, bp, rp, ns, bedrock_version)
    _write_blocks(a, bp, ns)
    _write_items(a, bp, ns)
    _write_recipes(a, bp, ns)
    _write_textures(a, rp, ns)
    _write_texts(a, rp, ns)
    _write_scripts(a, bp, ns)
    _write_report(a, addon_dir)

    return addon_dir


def _write_manifests(a: ModAnalysis, bp: str, rp: str, ns: str, version: str):
    ver_tuple = _parse_version(version)
    bp_uuid = _uuid5(ns, "behavior")
    rp_uuid = _uuid5(ns, "resource")

    bp_manifest = {
        "format_version": 2,
        "header": {
            "name": f"{a.display_name} (Bedrock Behavior)",
            "description": a.description or f"Converted from Java mod {a.name}",
            "uuid": bp_uuid,
            "version": ver_tuple,
            "min_engine_version": ver_tuple,
        },
        "modules": [
            {
                "type": "data",
                "uuid": _uuid5(ns, "behavior-module"),
                "version": ver_tuple,
            },
            {
                "type": "script",
                "uuid": _uuid5(ns, "script-module"),
                "version": ver_tuple,
                "language": "javascript",
                "entry": "scripts/main.js",
            },
        ],
        "dependencies": [{"uuid": rp_uuid, "version": ver_tuple}],
    }
    rp_manifest = {
        "format_version": 2,
        "header": {
            "name": f"{a.display_name} (Bedrock Resources)",
            "description": a.description or f"Converted resources from {a.name}",
            "uuid": rp_uuid,
            "version": ver_tuple,
            "min_engine_version": ver_tuple,
        },
        "modules": [
            {
                "type": "resources",
                "uuid": _uuid5(ns, "resource-module"),
                "version": ver_tuple,
            }
        ],
        "dependencies": [{"uuid": bp_uuid, "version": ver_tuple}],
    }
    u.write_json(os.path.join(bp, "manifest.json"), bp_manifest)
    u.write_json(os.path.join(rp, "manifest.json"), rp_manifest)


def _parse_version(version: str):
    parts = [int(x) for x in version.split(".") if x.isdigit()]
    while len(parts) < 3:
        parts.append(0)
    return parts[:3]


def _write_blocks(a: ModAnalysis, bp: str, ns: str):
    if not a.blocks:
        return
    u.safe_mkdir(os.path.join(bp, "blocks"))
    for b in a.blocks:
        block_id = f"{ns}:{b}"
        definition = {
            "format_version": "1.21.0",
            "minecraft:block": {
                "description": {
                    "identifier": block_id,
                    "menu_category": {"category": "construction"},
                },
                "components": {
                    "minecraft:destroy_time": 1.0,
                    "minecraft:explosion_resistance": 1.0,
                    "minecraft:light_emission": 0,
                    "minecraft:creative_category": {
                        "category": "construction",
                        "group": "itemGroup.name.converted",
                    },
                },
            },
        }
        u.write_json(os.path.join(bp, "blocks", f"{b}.json"), definition)


def _write_items(a: ModAnalysis, bp: str, ns: str):
    u.safe_mkdir(os.path.join(bp, "items"))
    items = a.items or []
    if not items and not a.blocks:
        return
    for it in items:
        item_id = f"{ns}:{it}"
        definition = {
            "format_version": "1.21.0",
            "minecraft:item": {
                "description": {
                    "identifier": item_id,
                    "menu_category": {"category": "items"},
                },
                "components": {
                    "minecraft:max_stack_size": 64,
                    "minecraft:icon": {"texture": it},
                },
            },
        }
        u.write_json(os.path.join(bp, "items", f"{it}.json"), definition)
    # блоки также получают "предмет-блок" в ресурс-паке (через текстуру)


def _write_recipes(a: ModAnalysis, bp: str, ns: str):
    if not a.recipes:
        return
    u.safe_mkdir(os.path.join(bp, "recipes"))
    count = 0
    for raw in a.recipes:
        rid = f"{ns}_recipe_{count}"
        converted = _convert_recipe(raw, ns)
        if converted:
            u.write_json(os.path.join(bp, "recipes", f"{rid}.json"), converted)
            count += 1


def _convert_recipe(raw: dict, ns: str) -> Optional[dict]:
    """Пытается превратить Java-рецепт в Bedrock-shaped/shapeless."""
    try:
        rtype = raw.get("type", "")
        out_raw = raw.get("result", {})
        if isinstance(out_raw, str):
            out = {"item": out_raw, "count": 1}
        else:
            out = out_raw or {}
        result_item = _map_item(out.get("item", ""), ns)
        count = int(out.get("count", 1))

        if "shaped" in rtype:
            pattern = raw.get("pattern", [])
            key = raw.get("key", {})
            ingredients = []
            for row in pattern:
                for ch in row:
                    ing = key.get(ch, {})
                    item = _ingr_item(ing, ns)
                    ingredients.append(item)
            return {
                "format_version": "1.21.0",
                "minecraft:recipe_shaped": {
                    "description": {"identifier": f"{ns}:auto_{u.sanitize_name(result_item)}"},
                    "tags": ["crafting_table"],
                    "pattern": pattern,
                    "key": _build_key(key, ns),
                    "result": {"item": result_item, "count": count},
                },
            }
        elif "shapeless" in rtype:
            ings = raw.get("ingredients", [])
            return {
                "format_version": "1.21.0",
                "minecraft:recipe_shapeless": {
                    "description": {"identifier": f"{ns}:auto_{u.sanitize_name(result_item)}"},
                    "tags": ["crafting_table"],
                    "ingredients": [_ingr_item(i, ns) for i in ings],
                    "result": {"item": result_item, "count": count},
                },
            }
        elif "smelting" in rtype or "cooking" in rtype or "blasting" in rtype or "smoking" in rtype:
            ing = _ingr_item(raw.get("ingredient", {}), ns)
            return {
                "format_version": "1.21.0",
                "minecraft:recipe_furnace": {
                    "description": {"identifier": f"{ns}:auto_{u.sanitize_name(result_item)}"},
                    "tags": ["furnace", "smoker", "campfire", "soul_campfire"],
                    "input": ing,
                    "output": result_item,
                },
            }
    except Exception:
        return None
    return None


def _ingr_item(ing: dict, ns: str) -> dict:
    if isinstance(ing, str):
        return {"item": _map_item(ing, ns)}
    if isinstance(ing, list):
        if ing:
            return _ingr_item(ing[0], ns)
        return {"item": "minecraft:air"}
    item = ing.get("item") or ing.get("tag") or ""
    if ing.get("tag"):
        return {"tag": ing["tag"]}
    return {"item": _map_item(item, ns)}


def _build_key(key: dict, ns: str) -> dict:
    out = {}
    for k, v in key.items():
        out[k] = _ingr_item(v, ns)
    return out


def _map_item(item: str, ns: str) -> str:
    """Преобразует Java-id предмета в Bedrock-id (лучшее приближение)."""
    if not item:
        return "minecraft:air"
    if ":" in item:
        domain, name = item.split(":", 1)
        if domain == "minecraft":
            return f"minecraft:{name}"
        return f"{ns}:{u.sanitize_name(name)}"
    return f"minecraft:{item}"


def _write_textures(a: ModAnalysis, rp: str, ns: str):
    if not a.textures:
        return
    tex_dir = os.path.join(rp, "textures", "items")
    u.safe_mkdir(tex_dir)
    item_tex_dir = os.path.join(rp, "textures", "items")
    block_tex_dir = os.path.join(rp, "textures", "blocks")
    u.safe_mkdir(item_tex_dir)
    u.safe_mkdir(block_tex_dir)

    terrain = {}
    for label, (jar_path, data) in a.textures.items():
        # определяем, блок это или предмет по пути
        is_block = "/block" in jar_path.lower() or "/blocks" in jar_path.lower()
        target = block_tex_dir if is_block else item_tex_dir
        out_path = os.path.join(target, f"{label}.png")
        with open(out_path, "wb") as f:
            f.write(data)
        short = f"{ns}:{label}"
        terrain[short] = f"textures/{'blocks' if is_block else 'items'}/{label}"

    # texture_list / terrain_texture
    u.safe_mkdir(os.path.join(rp, "textures"))
    terrain_data = {
        "resource_pack_name": f"{ns}_rp",
        "texture_name": "atlas.terrain",
        "padding": 8,
        "num_mip_levels": 4,
        "texture_data": {
            label: {
                "textures": f"textures/{'blocks' if '/block' in jar_path.lower() else 'items'}/{label}"
            }
            for label, (jar_path, _) in a.textures.items()
        },
    }
    u.write_json(os.path.join(rp, "textures", "terrain_texture.json"), terrain_data)


def _write_texts(a: ModAnalysis, rp: str, ns: str):
    texts_dir = os.path.join(rp, "texts")
    u.safe_mkdir(texts_dir)
    locales = a.lang.keys() or ["en_US"]
    for locale in locales:
        pairs = a.lang.get(locale, {})
        content = {"pack.name": f"{a.display_name} (Bedrock)", "pack.description": a.description}
        for k, v in pairs.items():
            content[k] = v
        # добавляем имена блоков/предметов если нет перевода
        for b in a.blocks:
            key = f"block.{ns}.{b}"
            if key not in content:
                content[key] = b.replace("_", " ").title()
        for it in a.items:
            key = f"item.{ns}.{it}"
            if key not in content:
                content[key] = it.replace("_", " ").title()
        u.write_json(os.path.join(texts_dir, f"{locale}.json"), content)
    # languages list
    with open(os.path.join(texts_dir, "languages.json"), "w", encoding="utf-8") as f:
        json.dump(sorted(locales), f, indent=2)
        f.write("\n")


def _write_scripts(a: ModAnalysis, bp: str, ns: str):
    scr = os.path.join(bp, "scripts")
    u.safe_mkdir(scr)
    classes_sample = "\n".join(f"//   - {c}" for c in a.classes[:50])
    js = (
        "// Auto-generated Script API stub by Java->Bedrock converter.\n"
        "// ВНИМАНИЕ: логика Java-мода не может быть автоматически переведена.\n"
        "// Ниже список классов исходного мода для ручной реализации на Script API.\n"
        f"// Мод: {a.display_name} ({a.loader}) v{a.version}\n"
        "//\n"
        "// Обнаруженные Java-классы (требуют ручной портирования):\n"
        f"{classes_sample}\n"
        "//\n"
        "import { world, system } from '@minecraft/server';\n\n"
        "system.beforeEvents.startup.subscribe(() => {\n"
        "  // TODO: реализовать логику мода через Script API\n"
        "  console.log('[converter] addon loaded: " + ns + "');\n"
        "});\n"
    )
    with open(os.path.join(scr, "main.js"), "w", encoding="utf-8") as f:
        f.write(js)
    # опциональный клиентский скрипт
    client = (
        "import { system } from '@minecraft/server';\n"
        "system.beforeEvents.startup.subscribe(() => {\n"
        "  console.log('[converter] client script loaded: " + ns + "');\n"
        "});\n"
    )
    with open(os.path.join(scr, "client.js"), "w", encoding="utf-8") as f:
        f.write(client)


def _write_report(a: ModAnalysis, addon_dir: str):
    report = {
        "source_jar": a.file_name,
        "converted_name": a.name,
        "display_name": a.display_name,
        "loader": a.loader,
        "version": a.version,
        "description": a.description,
        "authors": a.authors,
        "stats": {
            "blocks": len(a.blocks),
            "items": len(a.items),
            "recipes": len(a.recipes),
            "textures": len(a.textures),
            "sounds": len(a.sounds),
            "models": len(a.models),
            "classes": len(a.classes),
        },
        "warnings": a.warnings,
        "note": (
            "Логика Java-мода не конвертируется автоматически. "
            "См. behavior_pack/scripts/main.js для списка классов."
        ),
    }
    u.write_json(os.path.join(addon_dir, "conversion_report.json"), report)

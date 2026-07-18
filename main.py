#!/usr/bin/env python3
"""Java -> Bedrock Mod Converter.

Интерактивное CLI-меню (совместимо с Termux) + неинтерактивный режим.
"""
import os
import sys
import argparse

import converter.utils as u
from converter.analyzer import analyze_jar
from converter.bedrock_gen import generate_addon

DEFAULT_INPUT = "./java_mods"
DEFAULT_OUTPUT = "./bedrock_addons"


def print_banner():
    print("=" * 56)
    print("  Java -> Bedrock Mod Converter")
    print("  (автоконвертация Java .jar в Bedrock-аддоны)")
    print("=" * 56)


def show_state(input_folder, output_folder, version):
    print("\n--- Текущие настройки ---")
    print(f"  Папка с Java-модами : {input_folder or '(не выбрана)'}")
    print(f"  Папка результата     : {output_folder or '(не выбрана)'}")
    print(f"  Версия Bedrock       : {version}")
    jars = u.list_jar_files(input_folder) if input_folder else []
    print(f"  Найдено .jar         : {len(jars)}")
    print("-------------------------")


def choose_input():
    cur = DEFAULT_INPUT
    while True:
        p = input(f"Введите путь к папке с Java-модами [{cur}]: ").strip()
        if not p:
            p = cur
        if os.path.isdir(p):
            return os.path.abspath(p)
        print(f"  [!] Папка не существует: {p}")
        mk = input("  Создать её? (y/N): ").strip().lower()
        if mk in ("y", "yes", "д", "да"):
            os.makedirs(p, exist_ok=True)
            return os.path.abspath(p)


def choose_output():
    cur = DEFAULT_OUTPUT
    while True:
        p = input(f"Введите папку для результатов [{cur}]: ").strip()
        if not p:
            p = cur
        try:
            os.makedirs(p, exist_ok=True)
            return os.path.abspath(p)
        except Exception as e:  # noqa
            print(f"  [!] Нельзя создать папку: {e}")


def choose_version(current):
    print("Доступные версии:", ", ".join(u.KNOWN_BEDROCK_VERSIONS))
    v = input(f"Введите версию Bedrock [{current}]: ").strip()
    if not v:
        return current
    return v


def do_convert(input_folder, output_folder, version):
    if not input_folder or not output_folder:
        print("[!] Сначала выберите папки (пункты 1 и 2).")
        return
    jars = u.list_jar_files(input_folder)
    if not jars:
        print(f"[!] В папке {input_folder} нет .jar файлов.")
        return
    print(f"\nНачинаю конвертацию {len(jars)} мода(ов) -> {output_folder}\n")
    for jar in jars:
        print(f"-> {os.path.basename(jar)}")
        a = analyze_jar(jar)
        if a.warnings and "не является корректным" in " ".join(a.warnings):
            print(f"   [!] пропущен: {a.warnings}")
            continue
        addon = generate_addon(a, output_folder, version)
        s = a.summary().replace("\n", "\n   ")
        print(f"   [ok] {s}")
        print(f"   -> {addon}")
    print("\nГотово! Результаты в:", output_folder)
    print("Каждый аддон содержит behavior_pack/ и resource_pack/.")


def show_report(input_folder):
    if not input_folder:
        print("[!] Сначала выберите папку с модами.")
        return
    jars = u.list_jar_files(input_folder)
    if not jars:
        print("[!] .jar файлы не найдены.")
        return
    print("\n=== Отчёт по модам ===")
    for jar in jars:
        a = analyze_jar(jar)
        print("\n" + a.summary())
        if a.description:
            print(f"   описание: {a.description[:80]}")
        if a.authors:
            print(f"   авторы: {', '.join(map(str, a.authors))}")
        if a.warnings:
            print(f"   предупреждения: {a.warnings}")
    print("\n=== конец отчёта ===")


def open_output(output_folder):
    if not output_folder or not os.path.isdir(output_folder):
        print("[!] Папка результата не выбрана/не существует.")
        return
    print("Содержимое папки результатов:")
    for name in sorted(os.listdir(output_folder)):
        full = os.path.join(output_folder, name)
        if os.path.isdir(full):
            print(f"  [папка] {name}")
        else:
            print(f"  [файл]  {name} ({u.human_size(os.path.getsize(full))})")
    # попытка открыть в файловом менеджере (опционально)
    opener = None
    if sys.platform.startswith("linux"):
        opener = "xdg-open"
    elif sys.platform == "darwin":
        opener = "open"
    elif sys.platform.startswith("win"):
        opener = "explorer"
    if opener:
        try:
            os.system(f'{opener} "{output_folder}"')
            print(f"(попытка открыть через {opener})")
        except Exception:  # noqa
            pass


def interactive():
    input_folder = None
    output_folder = None
    version = u.VALID_BEDROCK_VERSION

    while True:
        print_banner()
        show_state(input_folder, output_folder, version)
        print("\n[Меню] выберите действие (введите номер):")
        print("  1) Указать папку с Java-модами")
        print("  2) Указать папку результата")
        print("  3) Выбрать версию Bedrock")
        print("  4) Конвертировать все моды")
        print("  5) Показать отчёт")
        print("  6) Открыть папку результата")
        print("  0) Выход")
        choice = input("> ").strip()
        if choice == "1":
            input_folder = choose_input()
        elif choice == "2":
            output_folder = choose_output()
        elif choice == "3":
            version = choose_version(version)
        elif choice == "4":
            do_convert(input_folder, output_folder, version)
            input("Нажмите Enter...")
        elif choice == "5":
            show_report(input_folder)
            input("Нажмите Enter...")
        elif choice == "6":
            open_output(output_folder)
            input("Нажмите Enter...")
        elif choice in ("0", "q", "quit", "exit"):
            print("До свидания!")
            break
        else:
            print("[!] Неверный пункт.")


def main():
    parser = argparse.ArgumentParser(
        description="Конвертер Java-модов в Bedrock-аддоны"
    )
    parser.add_argument("--input", "-i", default=None, help="Папка с .jar модами")
    parser.add_argument("--output", "-o", default=None, help="Папка результата")
    parser.add_argument("--version", "-v", default=u.VALID_BEDROCK_VERSION,
                        help="Целевая версия Bedrock (напр. 1.21.0)")
    parser.add_argument("--report", action="store_true",
                        help="Только показать отчёт и выйти")
    args = parser.parse_args()

    if args.input or args.output or args.report:
        input_folder = os.path.abspath(args.input) if args.input else None
        output_folder = os.path.abspath(args.output) if args.output else None
        if args.report:
            show_report(input_folder)
            return
        if not input_folder or not output_folder:
            print("[!] Для конвертации нужны --input и --output.")
            sys.exit(1)
        do_convert(input_folder, output_folder, args.version)
        return

    try:
        interactive()
    except (EOFError, KeyboardInterrupt):
        print("\nПрерывание. Выход.")
        sys.exit(0)


if __name__ == "__main__":
    main()

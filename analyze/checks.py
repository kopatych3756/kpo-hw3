import ast
import zlib
from io import BytesIO
from pathlib import PurePosixPath
from zipfile import BadZipFile, ZipFile


def check(name: str, passed: bool, message: str):
    return {"name": name, "passed": passed, "message": message}

def check_syntax(filename: str, content: bytes):
    try:
        ast.parse(content, filename=filename)
    except SyntaxError as error:
        return check("syntax", False, f"{filename}, строка {error.lineno}: {error.msg}")
    return check("syntax", True, f"{filename}: синтаксис Python корректен.")

def check_zip(content: bytes):
    try:
        with ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            total_size = sum(entry.file_size for entry in entries)
            if len(entries) > 200 or total_size > 8 * 1024 * 1024:
                return [check("archive", False, "ZIP превышает лимит в 200 записей или 8 МиБ.")]
            checks = [check("archive", True, f"ZIP открыт. Записей: {len(entries)}.")]
            sources = [entry for entry in entries if not entry.is_dir() and entry.filename.endswith(".py")]
            if not any(PurePosixPath(entry.filename).name in {"main.py", "__main__.py"} for entry in sources):
                checks.append(check("entry_point", False, "В ZIP нужен main.py или __main__.py."))
                return checks
            checks.append(check("entry_point", True, "Точка входа найдена."))
            for entry in sources:
                syntax = check_syntax(entry.filename, archive.read(entry))
                if not syntax["passed"]:
                    checks.append(syntax)
                    return checks
            checks.append(check("syntax", True, f"Проверено Python-файлов: {len(sources)}."))
            return checks
    except (BadZipFile, OSError, RuntimeError, NotImplementedError, EOFError, zlib.error):
        return [check("archive", False, "Не удалось прочитать ZIP.")]

def run_checks(filename: str, content: bytes):
    if not content:
        return [check("size", False, "Файл пустой.")]
    checks = [check("size", True, f"Размер файла: {len(content)} байт.")]
    if filename.lower().endswith(".zip"):
        return checks + check_zip(content)
    return checks + [check_syntax(filename, content)]
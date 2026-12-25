import json
import hashlib
import os
import re
import tempfile
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import win32com.shell.shell as shell
from win32com.shell import shellcon


VERSION = "1.0.0"
REPOSITORY = "Sasha2000-beep/Jarvis_CJ"
SETTINGS = Path(os.environ["LOCALAPPDATA"]) / "Jarvis_CJ" / "settings.json"


def _read_settings():
    try:
        settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
        return settings if isinstance(settings, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_setting(key, value):
    settings = _read_settings()
    settings[key] = value
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=SETTINGS.parent, delete=False) as file:
        json.dump(settings, file)
    os.replace(file.name, SETTINGS)


def load_auto_update():
    return _read_settings().get("auto_update") is True


def save_auto_update(enabled):
    _save_setting("auto_update", enabled)


def load_bar_position():
    position = _read_settings().get("bar_position")
    if isinstance(position, list) and len(position) == 2 and all(type(n) is int for n in position):
        return tuple(position)
    return None


def save_bar_position(position):
    _save_setting("bar_position", position)


def download_update(cancel):
    if not REPOSITORY:
        return "Источник обновлений пока не подключён."
    request = Request(f"https://api.github.com/repos/{REPOSITORY}/releases/latest",
                      headers={"User-Agent": f"Jarvis_CJ/{VERSION}"})
    try:
        with urlopen(request, timeout=15) as response:
            release = json.load(response)
    except HTTPError as error:
        if error.code == 404:
            return "Репозиторий или опубликованный релиз пока недоступен."
        raise

    version = release["tag_name"].removeprefix("v")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        return "Не удалось определить версию релиза."
    if tuple(map(int, version.split("."))) <= tuple(map(int, VERSION.split("."))):
        return "Установлена актуальная версия."

    name = f"Jarvis_CJ-{version}.zip"
    asset = next((item for item in release["assets"] if item["name"] == name), None)
    if not asset:
        return f"В релизе отсутствует архив {name}."
    destination = Path(shell.SHGetKnownFolderPath(shellcon.FOLDERID_Downloads)) / name
    if destination.is_file():
        digest = hashlib.sha256(destination.read_bytes()).hexdigest()
        if destination.stat().st_size == asset["size"] and digest == asset["digest"].removeprefix("sha256:"):
            return f"Обновление уже в «Загрузках» — {name}"
        return f"Архив {name} в «Загрузках» не совпадает с релизом. Удали его вручную и скачай снова."
    if destination.exists():
        return f"В «Загрузках» уже есть другой файл {name}. Перемести его и повтори."

    url = f"https://github.com/{REPOSITORY}/releases/download/{release['tag_name']}/{name}"
    temporary = None
    try:
        with urlopen(url, timeout=30) as response, tempfile.NamedTemporaryFile(
            dir=destination.parent, suffix=".part", delete=False
        ) as output:
            temporary = Path(output.name)
            while chunk := response.read(128 * 1024):
                if cancel.is_set():
                    return "Загрузка отменена."
                output.write(chunk)
            if output.tell() != asset["size"]:
                raise OSError("Архив скачан не полностью.")
        if cancel.is_set():
            return "Загрузка отменена."
        if hashlib.sha256(temporary.read_bytes()).hexdigest() != asset["digest"].removeprefix("sha256:"):
            raise OSError("Контрольная сумма архива не совпадает с GitHub.")
        temporary.rename(destination)
        return f"Обновление скачано в «Загрузки» — {name}"
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)

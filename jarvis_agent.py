import os
import json
import time
import ctypes
import difflib
import re
import queue
import subprocess
import threading
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk
import pyautogui
import pyperclip
import pygetwindow as gw
import win32api
import win32con
import win32gui
from PIL import Image, ImageDraw
import speech_recognition as sr
import pyttsx3
from google import genai
from google.genai import types
import jarvis_updates as updates

def gemini_client():
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    key_file = os.path.join(os.path.dirname(__file__), "jarvis.dpapi")
    if not key and key_file.is_file():
        import win32crypt
        try:
            key = win32crypt.CryptUnprotectData(key_file.read_bytes(), None, None, None, 1)[1].decode()
        except Exception:
            key = None
    if not key and os.path.isfile(updates.SETTINGS.with_name("gemini.dpapi")):
        import win32crypt
        try:
            encrypted_key = updates.SETTINGS.with_name("gemini.dpapi").read_bytes()
            key = win32crypt.CryptUnprotectData(encrypted_key, None, None, None, 1)[1].decode()
            os.makedirs(os.path.dirname(key_file), exist_ok=True)
            with open(key_file, "xb") as key_file_stream:
                key_file_stream.write(win32crypt.CryptProtectData(key.encode(), "Jarvis_CJ", None, None, None, 1))
        except Exception:
            pass
    if not key:
        raise RuntimeError("Для чата задай GEMINI_API_KEY в переменных среды Windows и перезапусти Jarvis_CJ.")
    return genai.Client(api_key=key)


pyautogui.FAILSAFE = True

APP_ALIASES = {
    "чат гпт": "ChatGPT", "чатгпт": "ChatGPT", "chatgpt": "ChatGPT",
    "клод": "Claude", "клауд": "Claude", "claude": "Claude",
    "гемини": "Gemini", "джемини": "Gemini", "gemini": "Gemini",
    "люксифай": "Luxify Assistant", "luxify": "Luxify Assistant",
    "хром": "Google Chrome", "гугл хром": "Google Chrome", "chrome": "Google Chrome",
    "фоксиум": "Foxium", "фоксум": "Foxium", "foxium": "Foxium",
    "тор": "Tor Browser", "tor": "Tor Browser",
    "hab": "Happ", "хаб": "Happ", "хэп": "Happ", "happ": "Happ",
    "экзит лаг": "ExitLag", "exitlag": "ExitLag",
    "юбуст": "uboost", "uboost": "uboost",
    "телеграм": "Telegram", "телега": "Telegram", "тг": "Telegram", "telegram": "Telegram",
    "дискорд": "Discord", "дс": "Discord", "discord": "Discord",
    "спотифай": "Spotify", "спотик": "Spotify", "spotify": "Spotify",
    "капкат": "CapCut", "capcut": "CapCut",
    "саундпад": "Soundpad", "soundpad": "Soundpad",
    "анимекс": "animix desktop", "аним икс": "animix desktop", "animex": "animix desktop",
    "анимикс": "animix desktop", "онимет": "animix desktop", "анимэкс": "animix desktop", "animix": "animix desktop",
    "пульт": "Пульт", "блокнот": "Блокнот",
    "стим": "Steam", "steam": "Steam",
    "эпик": "Epic Games Launcher", "epic games": "Epic Games Launcher",
    "призм": "Prism Launcher", "майнкрафт": "Prism Launcher",
    "роблокс": "Roblox Player", "roblox": "Roblox Player",
    "обои": "Wallpaper Engine", "wallpaper engine": "Wallpaper Engine",
}

CUSTOM_PATHS = {}
CONTAINER_APPS = ["google chrome", "telegram", "ayugram", "discord", "microsoft edge", "firefox", "foxium"]
APP_INDEX = []
DESKTOP_APP_NAMES = []

CURSOR_STATE = {"x": 500, "y": 500, "visible": False, "clicking": False}

# --- ИНДЕКСАЦИЯ ПРИЛОЖЕНИЙ ---

def build_app_index():
    APP_INDEX.clear()
    DESKTOP_APP_NAMES.clear()
    try:
        ps_cmd = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True, text=True, encoding="utf-8", timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        if res.stdout.strip():
            data = json.loads(res.stdout)
            if isinstance(data, dict):
                data = [data]
            for item in data:
                if item.get("Name") and item.get("AppID"):
                    APP_INDEX.append({"name": item["Name"], "type": "store", "target": item["AppID"]})
    except Exception:
        pass

    user_profile = os.environ.get("USERPROFILE", "")
    desktop_dirs = [
        os.path.join(user_profile, "Desktop"),
        os.path.join(user_profile, "OneDrive", "Desktop"),
    ]
    search_dirs = desktop_dirs + [
        os.path.join(user_profile, "Downloads"),
        os.path.join(user_profile, "Documents"),
        os.path.join(user_profile, "AppData", "Roaming", "Microsoft", "Windows", "Start Menu", "Programs"),
        r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs",
    ]
    skip_dirs = {"venv", ".venv", "node_modules", ".git", "__pycache__", "site-packages"}

    for base_dir in search_dirs:
        if not os.path.exists(base_dir):
            continue
        is_desktop = base_dir in desktop_dirs
        base_depth = base_dir.rstrip(os.sep).count(os.sep)
        for root_dir, dirs, files in os.walk(base_dir):
            dirs[:] = [d for d in dirs if d.lower() not in skip_dirs]
            if root_dir.count(os.sep) - base_depth >= 3:
                dirs[:] = []
            for file in files:
                if file.lower().endswith((".lnk", ".exe")):
                    name = os.path.splitext(file)[0]
                    APP_INDEX.append({
                        "name": name,
                        "type": "file",
                        "target": os.path.join(root_dir, file)
                    })
                    if is_desktop and name not in DESKTOP_APP_NAMES:
                        DESKTOP_APP_NAMES.append(name)

OPEN_COMMAND = re.compile(
    r"^(?:(?:эй|привет|джарвис|джервис|jarvis|пожалуйста|можешь|будь добр|а теперь|теперь)\s+)*"
    r"(?:открой|откроешь|открыть|открывай|запусти|запустить|запускай|включи|включить|зайди в|переключись на)"
    r"\s+(?:(?:мне|пожалуйста|приложение|программу)\s+)*(.+?)(?:\s+пожалуйста)?$"
)


def normalize(text):
    return " ".join(re.findall(r"[a-zа-я0-9]+", text.lower().replace("ё", "е")))


def sound_key(name):
    name = normalize(name).replace(" ", "")
    for letters, sound in (("ch", "ч"), ("sh", "ш"), ("ph", "ф"), ("ck", "к"), ("oo", "у")):
        name = name.replace(letters, sound)
    transliteration = {
        "a": "а", "b": "б", "c": "к", "d": "д", "e": "е", "f": "ф",
        "g": "г", "h": "х", "i": "и", "j": "дж", "k": "к", "l": "л",
        "m": "м", "n": "н", "o": "о", "p": "п", "q": "к", "r": "р",
        "s": "с", "t": "т", "u": "у", "v": "в", "w": "в", "x": "кс",
        "y": "и", "z": "з",
    }
    return "".join(transliteration.get(letter, letter) for letter in name)


def resolve_app(names):
    apps = {normalize(item["name"]): item["name"] for item in APP_INDEX}
    apps.update({normalize(name): name for name in CUSTOM_PATHS})
    for alias, target in APP_ALIASES.items():
        apps[normalize(alias)] = apps.get(normalize(target), target)

    for name in names:
        if name in apps:
            return apps[name], []

    scores = {}
    for name in names:
        key = sound_key(name)
        if len(key) < 4:
            continue
        for label, target in apps.items():
            candidate = sound_key(label)
            if abs(len(candidate) - len(key)) > 2:
                continue
            score = difflib.SequenceMatcher(None, key, candidate).ratio()
            if score >= 0.76:
                scores[target] = max(score, scores.get(target, 0))
    ranked = sorted(scores, key=scores.get, reverse=True)
    if ranked and scores[ranked[0]] >= 0.82:
        if len(ranked) == 1 or scores[ranked[0]] - scores[ranked[1]] >= 0.08:
            return ranked[0], []
    return None, ranked[:3]


# --- ОСНОВНОЕ ПРИЛОЖЕНИЕ (GUI) ---

TRAY_CLASS = "Jarvis_CJ.TrayWindow"
TRAY_EVENT = win32con.WM_APP + 1
SHOW_CHAT = win32con.WM_APP + 2


def microphone_icon(active):
    # Draw at 4x so the edges stay smooth on high-DPI displays.
    image = Image.new("RGBA", (96, 96))
    draw = ImageDraw.Draw(image)
    ink = "#ffffff" if active else "#e1e8f0"
    draw.rounded_rectangle((34, 6, 62, 56), radius=14, fill=ink)
    draw.arc((22, 18, 74, 70), start=0, end=180, fill=ink, width=8)
    draw.rectangle((44, 67, 51, 84), fill=ink)
    draw.rounded_rectangle((30, 82, 66, 89), radius=4, fill=ink)
    if not active:
        draw.line((11, 12, 85, 86), fill=(0, 0, 0, 0), width=18)
        draw.line((11, 12, 85, 86), fill=ink, width=8)
    return ctk.CTkImage(light_image=image, size=(24, 24))


class JarvisApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("Jarvis_CJ")
        icon_path = os.path.join(os.path.dirname(__file__), "Jarvis_CJ.ico")
        self.iconbitmap(default=icon_path)
        self.iconbitmap(icon_path)
        with Image.open(icon_path) as icon:
            self.logo = ctk.CTkImage(light_image=icon.convert("RGBA"), size=(24, 24))
        self.geometry("620x720")
        self.minsize(480, 520)

        self.mic_active = False
        self.tts_enabled = False
        self.engine = pyttsx3.init()
        self.engine.setProperty("rate", 190)

        self.chat_session = None
        self.settings_window = None
        self.auto_update = tk.BooleanVar(self, value=updates.load_auto_update())
        self.update_status = tk.StringVar(self, value=(
            "Нажми «Скачать обновление», чтобы проверить GitHub."
            if updates.REPOSITORY else "Источник обновлений пока не подключён к GitHub."
        ))
        self.update_cancel = None
        self.automatic_download = False
        self.update_timer = None
        self.index_ready = threading.Event()
        self.speaking = threading.Event()
        self.mic_stop = threading.Event()
        self.commands = queue.Queue()
        threading.Thread(target=self._process_commands, daemon=True).start()

        self._build_ui()
        self._build_quick_bar()
        self._init_jarvis_cursor()
        self._init_tray(icon_path)
        self.bind("<Unmap>", self._on_window_unmap, add="+")
        self.bind("<Map>", self._on_window_map, add="+")
        if self.auto_update.get() and updates.REPOSITORY:
            self._schedule_updates(5000)

        self.add_message("Система", "Сканирую программы на ПК...")
        threading.Thread(target=self._startup_tasks, daemon=True).start()

    def _init_tray(self, icon_path):
        # Tk already dispatches Windows messages on the UI thread.
        self.tray_visible = False
        self.tray_icon = win32gui.LoadImage(
            0, icon_path, win32con.IMAGE_ICON, 0, 0,
            win32con.LR_LOADFROMFILE | win32con.LR_DEFAULTSIZE
        )
        self.taskbar_created = win32gui.RegisterWindowMessage("TaskbarCreated")
        window_class = win32gui.WNDCLASS()
        window_class.hInstance = win32api.GetModuleHandle(None)
        window_class.lpszClassName = TRAY_CLASS
        window_class.lpfnWndProc = self._tray_proc
        win32gui.RegisterClass(window_class)
        self.tray_hwnd = win32gui.CreateWindow(
            TRAY_CLASS, "Jarvis_CJ", 0, 0, 0, 0, 0, 0, 0, window_class.hInstance, None
        )
        self._update_tray()
        self.protocol("WM_DELETE_WINDOW", self._hide_to_tray)

    def _update_tray(self):
        status = "включён" if self.mic_active else "выключен"
        flags = win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP
        data = (self.tray_hwnd, 1, flags, TRAY_EVENT, self.tray_icon,
                f"Jarvis_CJ — микрофон {status}")
        try:
            action = win32gui.NIM_MODIFY if self.tray_visible else win32gui.NIM_ADD
            win32gui.Shell_NotifyIcon(action, data)
            self.tray_visible = True
        except win32gui.error:
            self.tray_visible = False
            self.deiconify()

    def _hide_to_tray(self):
        self._update_tray()
        if self.tray_visible:
            if self.settings_window is not None:
                self._close_settings()
            self.withdraw()
            self._show_quick_bar()
        elif messagebox.askyesno("Jarvis_CJ", "Трей недоступен. Завершить работу?", parent=self):
            self._exit_app()

    def _show_chat(self):
        self.quick_bar.withdraw()
        self.deiconify()
        self.lift()
        self.entry.focus_force()

    def _on_window_unmap(self, event):
        if event.widget is self:
            self.after_idle(self._show_quick_bar)

    def _on_window_map(self, event):
        if event.widget is self:
            self.quick_bar.withdraw()

    def _build_quick_bar(self):
        bar = self.quick_bar = tk.Toplevel(self)
        bar.withdraw()
        bar.overrideredirect(True)
        bar.attributes("-topmost", True)
        bar.configure(bg="#ff00fe")
        bar.attributes("-transparentcolor", "#ff00fe")
        bar.bind("<Escape>", lambda event: bar.withdraw())
        bar.protocol("WM_DELETE_WINDOW", bar.withdraw)
        self.quick_position = updates.load_bar_position()
        self.drag_origin = None
        self.bar_dragged = False
        bar.bind("<ButtonPress-1>", self._start_bar_drag)
        bar.bind("<B1-Motion>", self._move_bar)
        bar.bind("<ButtonRelease-1>", self._finish_bar_drag)

        pill = ctk.CTkFrame(bar, corner_radius=18, fg_color="#3b3e42",
                            bg_color="#ff00fe", border_width=1, border_color="#515459")
        pill.pack(fill="both", expand=True)
        small_logo = ctk.CTkImage(light_image=self.logo.cget("light_image"), size=(18, 18))
        self.quick_handle = ctk.CTkLabel(pill, text="", image=small_logo, width=22, height=22, cursor="fleur")
        self.quick_handle.pack(side="left", padx=(8, 0), pady=6)
        self.quick_icons = {active: ctk.CTkImage(light_image=icon.cget("light_image"), size=(17, 17))
                            for active, icon in self.mic_icons.items()}
        self.quick_mic = ctk.CTkButton(
            pill, text="", image=self.quick_icons[self.mic_active], width=28, height=28,
            corner_radius=14, fg_color="transparent", hover_color="#55595e",
            command=self.toggle_mic
        )
        self.quick_mic.pack(side="right", padx=(0, 5), pady=4)
        self.quick_entry = ctk.CTkEntry(
            pill, width=170, height=26, border_width=0, fg_color="#3b3e42",
            text_color="white", placeholder_text="Команда Джарвису",
            placeholder_text_color="#d5d7da", font=("Segoe UI", 13)
        )
        self.quick_entry.pack(side="left", fill="x", expand=True, padx=4, pady=5)
        self.quick_entry.bind("<Return>", lambda event: self.send_text_message(self.quick_entry))

    def _show_quick_bar(self):
        if self.state() not in ("iconic", "withdrawn") or self.quick_bar.winfo_ismapped():
            return
        bar = self.quick_bar
        bar.update_idletasks()
        if self.quick_position is None:
            monitor = win32api.MonitorFromWindow(self.winfo_id(), win32con.MONITOR_DEFAULTTONEAREST)
            left, top, right, bottom = win32api.GetMonitorInfo(monitor)["Work"]
            x = (left + right - bar.winfo_reqwidth()) // 2
            self.quick_position = (x, top + 18)
        self._position_bar(*self.quick_position)
        bar.deiconify()
        bar.lift()

    def _position_bar(self, x, y):
        monitor = win32api.MonitorFromPoint((x + self.quick_bar.winfo_reqwidth() // 2,
                                             y + self.quick_bar.winfo_reqheight() // 2),
                                            win32con.MONITOR_DEFAULTTONEAREST)
        left, top, right, bottom = win32api.GetMonitorInfo(monitor)["Work"]
        x = max(left, min(x, right - self.quick_bar.winfo_reqwidth()))
        y = max(top, min(y, bottom - self.quick_bar.winfo_reqheight()))
        self.quick_position = (x, y)
        self.quick_bar.geometry(f"+{x}+{y}")

    def _start_bar_drag(self, event):
        if str(event.widget).startswith(str(self.quick_mic) + ".") or event.widget is self.quick_mic:
            return
        self.bar_dragged = False
        self.drag_origin = (event.x_root, event.y_root, *self.quick_position)

    def _move_bar(self, event):
        if self.drag_origin is None:
            return
        start_x, start_y, left, top = self.drag_origin
        dx, dy = event.x_root - start_x, event.y_root - start_y
        if self.bar_dragged or abs(dx) + abs(dy) >= 5:
            self.bar_dragged = True
            if isinstance(event.widget, tk.Entry):
                event.widget.selection_clear()
            self._position_bar(left + dx, top + dy)

    def _finish_bar_drag(self, event):
        if self.drag_origin is None:
            return
        self.drag_origin = None
        if self.bar_dragged:
            try:
                updates.save_bar_position(self.quick_position)
            except OSError as error:
                self.add_message("Система", f"Не удалось сохранить положение панели. {error}")
        elif str(event.widget).startswith(str(self.quick_handle) + "."):
            self._show_chat()

    def _tray_proc(self, hwnd, msg, wparam, lparam):
        if msg == self.taskbar_created:
            self.tray_visible = False
            self.after_idle(self._update_tray)
        elif msg == SHOW_CHAT or (msg == TRAY_EVENT and lparam == win32con.WM_LBUTTONUP):
            self.after_idle(self._show_chat)
        elif msg == TRAY_EVENT and lparam == win32con.WM_RBUTTONUP:
            self.after_idle(self._tray_menu)
        else:
            return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)
        return 0

    def _tray_menu(self):
        menu = win32gui.CreatePopupMenu()
        try:
            mic_label = "Выключить микрофон" if self.mic_active else "Включить микрофон"
            win32gui.AppendMenu(menu, win32con.MF_STRING, 1, "Открыть Jarvis_CJ")
            win32gui.AppendMenu(menu, win32con.MF_STRING, 2, mic_label)
            win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, None)
            win32gui.AppendMenu(menu, win32con.MF_STRING, 3, "Выход")
            x, y = win32gui.GetCursorPos()
            win32gui.SetForegroundWindow(self.tray_hwnd)
            choice = win32gui.TrackPopupMenu(
                menu, win32con.TPM_RIGHTBUTTON | win32con.TPM_RETURNCMD,
                x, y, 0, self.tray_hwnd, None
            )
            win32gui.PostMessage(self.tray_hwnd, win32con.WM_NULL, 0, 0)
        finally:
            win32gui.DestroyMenu(menu)
        if choice == 1:
            self._show_chat()
        elif choice == 2:
            self.toggle_mic()
        elif choice == 3:
            self._exit_app()

    def _exit_app(self):
        if self.update_cancel:
            self.update_cancel.set()
        self.mic_stop.set()
        try:
            win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE, (self.tray_hwnd, 1))
        finally:
            win32gui.DestroyWindow(self.tray_hwnd)
            win32gui.DestroyIcon(self.tray_icon)
            self.destroy()

    def _open_settings(self):
        if self.settings_window is not None:
            self.settings_window.deiconify()
            self.settings_window.lift()
            return
        window = self.settings_window = ctk.CTkToplevel(self)
        window.title("Настройки Jarvis_CJ")
        window.transient(self)
        window.iconbitmap(os.path.join(os.path.dirname(__file__), "Jarvis_CJ.ico"))
        window.protocol("WM_DELETE_WINDOW", self._close_settings)
        window.bind("<Escape>", lambda event: self._close_settings())
        window.resizable(False, False)
        window.geometry(f"+{self.winfo_rootx() + 24}+{self.winfo_rooty() + 48}")
        ctk.CTkLabel(window, text="Настройки", font=("Segoe UI", 21, "bold")).pack(
            anchor="w", padx=22, pady=(18, 12))
        card = ctk.CTkFrame(window, corner_radius=12)
        card.pack(fill="both", expand=True, padx=20, pady=(0, 20))
        ctk.CTkLabel(card, text="Обновления", font=("Segoe UI", 16, "bold")).pack(
            anchor="w", padx=16, pady=(14, 0))
        ctk.CTkLabel(card, text=f"Версия Jarvis_CJ  {updates.VERSION}", text_color="#b8c5d4").pack(
            anchor="w", padx=16, pady=(0, 12))
        ctk.CTkCheckBox(card, text="Автообновление", variable=self.auto_update,
                        command=self._toggle_updates).pack(anchor="w", padx=16)
        ctk.CTkLabel(card, text="Скачивать новые версии при запуске и каждые 6 часов.",
                     wraplength=320, justify="left", text_color="#b8c5d4").pack(
                         anchor="w", padx=16, pady=(4, 14))
        self.download_button = ctk.CTkButton(
            card, text="Скачать обновление", height=38, command=self._download_update,
            state="disabled" if self.update_cancel else "normal")
        self.download_button.pack(fill="x", padx=16)
        ctk.CTkLabel(card, textvariable=self.update_status, wraplength=320, width=320,
                     justify="left", anchor="w").pack(padx=16, pady=(10, 16))

    def _close_settings(self):
        self.settings_window.destroy()
        self.settings_window = None

    def _toggle_updates(self):
        enabled = self.auto_update.get()
        try:
            updates.save_auto_update(enabled)
        except OSError as error:
            self.auto_update.set(not enabled)
            messagebox.showerror("Настройки", str(error), parent=self.settings_window)
            return
        if self.update_timer is not None:
            self.after_cancel(self.update_timer)
            self.update_timer = None
        if enabled and updates.REPOSITORY:
            self._schedule_updates(0)
        elif not enabled and self.update_cancel and self.automatic_download:
            self.update_cancel.set()

    def _schedule_updates(self, delay):
        self.update_timer = self.after(delay, self._automatic_update)

    def _automatic_update(self):
        self.update_timer = None
        if self.auto_update.get():
            self._schedule_updates(6 * 60 * 60 * 1000)
            self._download_update(automatic=True)

    def _download_update(self, automatic=False):
        if self.update_cancel is not None:
            return
        if not updates.REPOSITORY:
            self.update_status.set("Скачивание станет доступно после публикации первого релиза на GitHub.")
            return
        self.automatic_download = automatic
        self.update_cancel = threading.Event()
        self.update_status.set("Проверяю версию и скачиваю обновление…")
        if self.settings_window is not None:
            self.download_button.configure(state="disabled")
        threading.Thread(target=self._update_worker, args=(self.update_cancel,), daemon=True).start()

    def _update_worker(self, cancel):
        try:
            status = updates.download_update(cancel)
        except Exception as error:
            status = f"Не удалось скачать обновление. {error}"
        try:
            self.after(0, self._finish_update, status)
        except RuntimeError:
            # The user exited while the download was running.
            if not cancel.is_set():
                raise

    def _finish_update(self, status):
        self.update_cancel = None
        self.update_status.set(status)
        if self.settings_window is not None:
            self.download_button.configure(state="normal")
        if status.startswith("Обновление скачано"):
            self.add_message("Обновления", status)

    def _build_ui(self):
        top_bar = ctk.CTkFrame(self, height=50, corner_radius=0)
        top_bar.pack(fill="x", side="top")

        title_lbl = ctk.CTkLabel(top_bar, text="  Jarvis_CJ", image=self.logo, compound="left",
                                 font=("Segoe UI", 18, "bold"))
        title_lbl.pack(side="left", padx=16, pady=10)

        settings_btn = ctk.CTkButton(top_bar, text="⚙", width=36, height=36,
                                     font=("Segoe UI Symbol", 22), fg_color="transparent",
                                     hover_color="#3f4248", command=self._open_settings)
        settings_btn.pack(side="right", padx=(0, 12), pady=8)
        self.tts_switch = ctk.CTkSwitch(top_bar, text="Озвучка", command=self.toggle_tts, width=104)
        self.tts_switch.pack(side="right", padx=(6, 12), pady=10)

        self.chat_box = ctk.CTkTextbox(self, font=("Segoe UI", 14), wrap="word", state="disabled")
        self.chat_box.pack(fill="both", expand=True, padx=14, pady=12)

        bottom_bar = ctk.CTkFrame(self, fg_color="transparent")
        bottom_bar.pack(fill="x", side="bottom", padx=14, pady=(0, 14))

        self.mic_icons = {active: microphone_icon(active) for active in (False, True)}
        self.mic_btn = ctk.CTkButton(
            bottom_bar, text="", image=self.mic_icons[False], width=50, height=40,
            fg_color="#2b2d31", hover_color="#3f4248", command=self.toggle_mic
        )
        self.mic_btn.pack(side="left", padx=(0, 8))
        self.mic_hint = ctk.CTkLabel(self, text="Включить микрофон", fg_color="#363c46",
                                     corner_radius=6, padx=10, text_color="white")
        self.mic_btn.bind("<Enter>", self._show_mic_hint)
        self.mic_btn.bind("<Leave>", lambda event: self.mic_hint.place_forget())

        self.entry = ctk.CTkEntry(
            bottom_bar, placeholder_text="Напиши Джарвису (например: открой спотифай)...",
            height=40, font=("Segoe UI", 14)
        )
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.entry.bind("<Return>", lambda e: self.send_text_message())

        self.send_btn = ctk.CTkButton(
            bottom_bar, text="Отправить", width=100, height=40,
            font=("Segoe UI", 14, "bold"), command=self.send_text_message
        )
        self.send_btn.pack(side="right")

    def _init_jarvis_cursor(self):
        self.cursor_win = tk.Toplevel(self)
        self.cursor_win.overrideredirect(True)
        self.cursor_win.attributes("-topmost", True)
        self.cursor_win.config(bg="black")
        self.cursor_win.attributes("-transparentcolor", "black")
        self.cursor_win.geometry("120x60+500+500")
        self.cursor_win.withdraw()

        self.cursor_win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(self.cursor_win.winfo_id()) or self.cursor_win.winfo_id()
        style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
        ctypes.windll.user32.SetWindowLongW(hwnd, -20, style | 0x00080000 | 0x00000020)

        self.c_canvas = tk.Canvas(self.cursor_win, width=120, height=60, bg="black", highlightthickness=0)
        self.c_canvas.pack()
        self.c_ring = self.c_canvas.create_oval(2, 2, 22, 22, outline="#00f0ff", width=2, state="hidden")
        self.c_arrow = self.c_canvas.create_polygon(
            6, 6, 6, 26, 12, 21, 18, 29, 21, 27, 15, 19, 22, 19,
            fill="#00f0ff", outline="#ffffff", width=1.5
        )
        self.c_canvas.create_rectangle(24, 18, 80, 36, fill="#0b132b", outline="#00f0ff", width=1.5)
        self.c_canvas.create_text(52, 27, text="Jarvis", fill="#00f0ff", font=("Segoe UI", 9, "bold"))
        self._update_cursor_loop()

    def _update_cursor_loop(self):
        if CURSOR_STATE["visible"]:
            self.cursor_win.deiconify()
            x = int(CURSOR_STATE["x"]) - 6
            y = int(CURSOR_STATE["y"]) - 6
            self.cursor_win.geometry(f"120x60+{x}+{y}")
            if CURSOR_STATE["clicking"]:
                self.c_canvas.itemconfig(self.c_ring, state="normal")
                self.c_canvas.itemconfig(self.c_arrow, fill="#ff2e93")
            else:
                self.c_canvas.itemconfig(self.c_ring, state="hidden")
                self.c_canvas.itemconfig(self.c_arrow, fill="#00f0ff")
        else:
            self.cursor_win.withdraw()
        self.after(16, self._update_cursor_loop)

    def _startup_tasks(self):
        try:
            build_app_index()
        finally:
            self.index_ready.set()
        self.after(0, lambda: self.add_message(
            "Джарвис",
            f"Готов к работе! Нашёл {len(APP_INDEX)} приложений на ПК. Пиши или включи микрофон."
        ))

    def toggle_tts(self):
        self.tts_enabled = bool(self.tts_switch.get())

    def add_message(self, sender: str, text: str):
        self.chat_box.configure(state="normal")
        self.chat_box.insert("end", f"{sender}:\n{text}\n\n")
        self.chat_box.see("end")
        self.chat_box.configure(state="disabled")

    def speak(self, text: str):
        if self.tts_enabled:
            try:
                self.speaking.set()
                self.engine.say(text)
                self.engine.runAndWait()
            except Exception:
                pass
            finally:
                self.speaking.clear()

    def send_text_message(self, entry=None):
        if entry is None:
            entry = self.entry
        text = entry.get().strip()
        if not text:
            return
        entry.delete(0, "end")
        self.add_message("Ты", text)
        self.commands.put(([text], None))

    def _process_commands(self):
        self.index_ready.wait()
        while True:
            variants, stop = self.commands.get()
            if stop is None or not stop.is_set():
                self.run_agent(variants[0], variants[1:])

    # --- ПОСТОЯННЫЙ МИКРОФОН (ПЕРЕКЛЮЧАТЕЛЬ) ---

    def _show_mic_hint(self, event):
        x = self.mic_btn.winfo_rootx() - self.winfo_rootx()
        y = self.mic_btn.winfo_rooty() - self.winfo_rooty() - 6
        self.mic_hint.place(x=x / self._get_widget_scaling(),
                            y=y / self._get_widget_scaling(), anchor="sw")
        self.mic_hint.lift()

    def toggle_mic(self):
        self.mic_active = not self.mic_active
        self.mic_btn.configure(image=self.mic_icons[self.mic_active])
        self.quick_mic.configure(
            image=self.quick_icons[self.mic_active],
            fg_color="#c62840" if self.mic_active else "transparent",
            hover_color="#ab2036" if self.mic_active else "#55595e"
        )
        self.mic_hint.configure(text="Выключить микрофон" if self.mic_active else "Включить микрофон")
        if self.mic_active:
            self.mic_btn.configure(fg_color="#c62840", hover_color="#ab2036")
            self.add_message("Система", "Микрофон включён. Слушаю постоянно, пока не выключишь.")
            self.mic_stop = threading.Event()
            threading.Thread(target=self._mic_loop, args=(self.mic_stop,), daemon=True).start()
        else:
            self.mic_stop.set()
            self.mic_btn.configure(fg_color="#2b2d31", hover_color="#3f4248")
            self.add_message("Система", "Микрофон выключен.")
        self._update_tray()

    def _mic_loop(self, stop):
        listener = sr.Recognizer()
        listener.pause_threshold = 1.25
        listener.non_speaking_duration = 0.75
        recordings = queue.Queue(maxsize=5)
        try:
            with sr.Microphone() as source:
                listener.adjust_for_ambient_noise(source, duration=0.6)
                threading.Thread(target=self._transcribe, args=(recordings, stop), daemon=True).start()
                self.after(0, lambda: self._mic_status(stop, "Слушаю."))
                while not stop.is_set():
                    if self.speaking.is_set():
                        source.stream.read(source.CHUNK)
                        continue
                    try:
                        audio = listener.listen(source, timeout=0.5, phrase_time_limit=20)
                        if not self.speaking.is_set() and not stop.is_set():
                            recordings.put_nowait(audio)
                    except sr.WaitTimeoutError:
                        continue
                    except queue.Full:
                        self.after(0, lambda: self._mic_status(stop, "Очередь заполнена. Повтори команду."))
        except Exception as e:
            self.after(0, lambda err=str(e): self._mic_error(stop, err))

    def _mic_status(self, stop, message):
        if not stop.is_set():
            self.add_message("Микрофон", message)

    def _mic_error(self, stop, error):
        if not stop.is_set():
            self.toggle_mic()
            self.add_message("Ошибка микрофона", error)

    def _transcribe(self, recordings, stop):
        recognizer = sr.Recognizer()
        recognizer.operation_timeout = 8
        while not stop.is_set():
            try:
                audio = recordings.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                result = recognizer.recognize_google(audio, language="ru-RU", show_all=True)
                variants = [item["transcript"].strip() for item in result["alternative"]
                            if item.get("transcript", "").strip()]
                if variants and not stop.is_set():
                    self.after(0, lambda t=variants[0]: self._mic_status(stop, t))
                    self.commands.put((variants, stop))
            except sr.UnknownValueError:
                self.after(0, lambda: self._mic_status(stop, "Не расслышал. Повтори, пожалуйста."))
            except Exception as e:
                self.after(0, lambda err=str(e): self._mic_status(stop, f"Ошибка распознавания: {err}"))

    # --- ИНСТРУМЕНТЫ АГЕНТА ---

    def _get_screen_with_grid(self):
        screenshot = pyautogui.screenshot()
        draw = ImageDraw.Draw(screenshot)
        width, height = screenshot.size
        for x in range(0, width, 100):
            draw.line([(x, 0), (x, height)], fill="red", width=1)
            draw.text((x + 5, 5), str(x), fill="red")
        for y in range(0, height, 100):
            draw.line([(0, y), (width, y)], fill="red", width=1)
            draw.text((5, y + 5), str(y), fill="red")
        return screenshot

    def open_app(self, app_name: str) -> str:
        """Переключается на уже открытое окно программы или запускает её с ПК."""
        target_name, choices = resolve_app([normalize(app_name)])
        if choices:
            return "Какое приложение открыть? " + ", ".join(choices)
        if not target_name:
            target_name = app_name.strip()
        if not normalize(target_name):
            return "Какое приложение открыть?"
        target_lower = target_name.lower()

        if target_lower in CUSTOM_PATHS and os.path.exists(CUSTOM_PATHS[target_lower]):
            os.startfile(CUSTOM_PATHS[target_lower])
            time.sleep(1.2)
            return f"Запустил {target_name}."

        is_container = any(c in target_lower for c in CONTAINER_APPS)
        for win in gw.getAllWindows():
            title_lower = win.title.lower()
            if not title_lower.strip():
                continue
            if target_lower in title_lower:
                if not is_container and any(c in title_lower for c in CONTAINER_APPS):
                    continue
                try:
                    if win.isMinimized:
                        win.restore()
                    win.activate()
                    time.sleep(0.4)
                    return f"Переключился на окно: {win.title}"
                except Exception:
                    pass

        match = next((item for item in APP_INDEX if normalize(item["name"]) == normalize(target_name)), None)
        if not match:
            candidates = {item["name"]: item for item in APP_INDEX
                          if normalize(item["name"]).startswith(normalize(target_name) + " ")}
            if len(candidates) == 1:
                match = next(iter(candidates.values()))
            elif candidates:
                return "Какое приложение открыть? " + ", ".join(list(candidates)[:3])

        if match:
            if match["type"] == "store":
                subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{match['target']}"])
            else:
                os.startfile(match["target"])
            time.sleep(1.2)
            return f"Запустил приложение: {match['name']}"

        return f"Приложение {target_name} не найдено на ПК."

    def press_hotkey(self, keys: list[str]) -> str:
        """Нажать комбинацию клавиш."""
        pyautogui.hotkey(*keys)
        time.sleep(0.3)
        return f"Нажал: {'+'.join(keys)}"

    def type_text(self, text: str) -> str:
        """Ввести текст в активное поле."""
        pyperclip.copy(text)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.3)
        return f"Напечатал: {text}"

    def click_at(self, x: int, y: int) -> str:
        """Кликнуть по координатам X, Y на экране."""
        CURSOR_STATE["visible"] = True
        start_x, start_y = CURSOR_STATE["x"], CURSOR_STATE["y"]
        for i in range(1, 21):
            CURSOR_STATE["x"] = start_x + (x - start_x) * (i / 20)
            CURSOR_STATE["y"] = start_y + (y - start_y) * (i / 20)
            time.sleep(0.015)
        CURSOR_STATE["clicking"] = True
        pyautogui.click(x, y)
        time.sleep(0.25)
        CURSOR_STATE["clicking"] = False
        return f"Кликнул ({x}, {y})"

    def ask_confirmation(self, question: str) -> str:
        """Спрашивает подтверждение у пользователя через всплывающее окно."""
        result = {"ok": False}
        ev = threading.Event()

        def show_dialog():
            try:
                self._show_chat()
                result["ok"] = messagebox.askyesno("Подтверждение Jarvis", question, parent=self)
            finally:
                ev.set()

        self.after(0, show_dialog)
        ev.wait()
        return "Пользователь ПОДТВЕРДИЛ." if result["ok"] else "Пользователь ОТМЕНИЛ."

    # --- ЗАПУСК АГЕНТА ---

    def _local_command(self, request, alternatives):
        command = OPEN_COMMAND.fullmatch(normalize(request))
        if not command:
            return None
        name = command[1]
        if re.search(r"\b(?:и|затем|потом|или|чтобы|найди|напиши|отправь)\b", name):
            return None
        names = [name]
        for variant in alternatives:
            other = OPEN_COMMAND.fullmatch(normalize(variant))
            if other and difflib.SequenceMatcher(None, sound_key(name), sound_key(other[1])).ratio() >= 0.65:
                names.append(other[1])
        target, choices = resolve_app(names)
        if target:
            return self.open_app(target)
        if choices:
            return "Какое приложение открыть? " + ", ".join(choices)
        return None

    def run_agent(self, user_request: str, alternatives=()):
        try:
            local_reply = self._local_command(user_request, alternatives)
            if local_reply:
                self.after(0, lambda: self.add_message("Джарвис", local_reply))
                self.speak(local_reply)
                return
        except Exception as e:
            self.after(0, lambda err=str(e): self.add_message("Ошибка запуска", err))
            return
        try:
            known_apps = ", ".join(sorted(set(DESKTOP_APP_NAMES + list(APP_ALIASES.values()))))
            system_prompt = (
                "Ты — автономный ИИ-агент Джарвис на Windows. "
                "Ты можешь просто общаться в чате ИЛИ управлять ПК через инструменты. "
                "ВАЖНО: пользователь часто диктует голосом, поэтому распознавание речи может искажать названия программ "
                "(например, 'онимет' вместо 'animix desktop', 'хаб' вместо 'Happ', 'фоксум' вместо 'Foxium'). "
                f"Вот список программ на ПК пользователя: {known_apps}. "
                "Если слово похоже по звучанию на одну из этих программ — ДОГАДАЙСЯ и сразу вызывай open_app с правильным названием из списка, если совпадение однозначно. При нескольких вариантах уточни название. "
                "Перед отправкой сообщений или удалением файлов ВСЕГДА вызывай ask_confirmation."
            )

            if self.chat_session is None:
                self.chat_session = gemini_client().chats.create(
                    model="gemini-3.5-flash-lite",
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        tools=[self.open_app, self.press_hotkey, self.type_text, self.click_at, self.ask_confirmation],
                    )
                )

            open_windows = ", ".join([w.title for w in gw.getAllWindows() if w.title.strip()][:15])
            screen = self._get_screen_with_grid()
            prompt = f"Запрос: {user_request}\nОткрытые окна: {open_windows}"

            response = self.chat_session.send_message([prompt, screen])
            reply = response.text.strip() if response.text else "Готово."
            self.after(0, lambda: self.add_message("Джарвис", reply))
            self.speak(reply)
        except Exception as e:
            self.after(0, lambda err=str(e): self.add_message("Ошибка", err))
        finally:
            time.sleep(0.4)
            CURSOR_STATE["visible"] = False


if __name__ == "__main__":
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("JarvisCJ.JarvisCJ")
    existing = win32gui.FindWindow(TRAY_CLASS, "Jarvis_CJ")
    if existing:
        win32gui.PostMessage(existing, SHOW_CHAT, 0, 0)
    else:
        app = JarvisApp()
        app.mainloop()

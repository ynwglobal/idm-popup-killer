"""
IDM Cleaner & Popup Killer v5.3.0 — Ultimate Utility
==================================================
- Elevated Glassmorphic UI with 100% custom SVG logos & icons (zero emojis).
- Frameless window: native pywebview edge-resize + reliable JS-driven drag.
- Combined Headless Mode (Cleanup + Popup Killer) & Startup Terminal Menu.

v5.3.0 changelog
----------------
* Fix: detect IDM's blank-title, custom-drawn expired-trial window.
* Fix: stop classifying arbitrary owned IDM dialogs as popup nags.
* Fix: use pywebview's native drag region instead of a delayed Python bridge.
* Add: native Windows acrylic blur and layered window translucency.
* Fix: init() awaited pywebview.api before pywebview injected it.
* Fix: removed duplicate/conflicting manual resize handlers (native wins).
* Fix: double-click-to-maximize restored via deferred drag + fast-path.
* Fix: _resolve_app_hwnd tightened to skip console/owned/small windows.
* Fix: headless Ctrl+C now signals the popup worker in a finally block.
* Fix: text_select=True so log panel can be selected and copied.
* Fix: STRICT IDM-ONLY targeting — popup killer no longer touches windows
       from non-IDM processes even if their text matches trial hints.
"""

from __future__ import annotations

import argparse
import base64
import ctypes
from ctypes import wintypes  # noqa: F401  (kept for downstream forks)
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import unicodedata
import urllib.error
import urllib.request


# ── Enable ANSI Colors on Windows ───────────────────────────────────────
def enable_windows_ansi():
    if sys.platform == "win32":
        try:
            kernel32 = ctypes.windll.kernel32
            kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
        except Exception:
            pass


enable_windows_ansi()

# ── Win32 Imports & Setup ───────────────────────────────────────────────
_PTR_SIZE = ctypes.sizeof(ctypes.c_void_p)
if _PTR_SIZE == 8:
    _UINT_PTR = ctypes.c_uint64
    _LONG_PTR = ctypes.c_int64
elif _PTR_SIZE == 4:
    _UINT_PTR = ctypes.c_uint32
    _LONG_PTR = ctypes.c_int32
else:
    raise SystemError("unsupported pointer width")

HWND = ctypes.c_void_p
HINSTANCE = ctypes.c_void_p
WPARAM = _UINT_PTR
LPARAM = _LONG_PTR
LRESULT = _LONG_PTR
BOOL = ctypes.c_int
DWORD = ctypes.c_uint32
UINT = ctypes.c_uint32
HANDLE = ctypes.c_void_p
LPWSTR = ctypes.c_wchar_p

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
EnumProc = ctypes.WINFUNCTYPE(BOOL, HWND, LPARAM)


def _sig(fn, args, restype):
    fn.argtypes = args
    fn.restype = restype


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


_sig(user32.GetWindowTextLengthW, [HWND], ctypes.c_int)
_sig(user32.GetWindowTextW, [HWND, LPWSTR, ctypes.c_int], ctypes.c_int)
_sig(user32.GetClassNameW, [HWND, LPWSTR, ctypes.c_int], ctypes.c_int)
_sig(user32.IsWindowVisible, [HWND], BOOL)
_sig(user32.IsWindow, [HWND], BOOL)
_sig(user32.IsIconic, [HWND], BOOL)
_sig(user32.IsZoomed, [HWND], BOOL)
_sig(user32.GetWindow, [HWND, UINT], HWND)
_sig(user32.GetWindowThreadProcessId, [HWND, ctypes.POINTER(DWORD)], DWORD)
_sig(user32.EnumWindows, [EnumProc, LPARAM], BOOL)
_sig(user32.EnumChildWindows, [HWND, EnumProc, LPARAM], BOOL)
_sig(user32.PostMessageW, [HWND, UINT, WPARAM, LPARAM], BOOL)
_sig(
    user32.SendMessageTimeoutW,
    [HWND, UINT, WPARAM, LPARAM, UINT, UINT, ctypes.POINTER(_UINT_PTR)],
    LRESULT,
)
_sig(user32.SendMessageW, [HWND, UINT, WPARAM, LPARAM], LRESULT)
_sig(user32.ReleaseCapture, [], BOOL)
_sig(user32.GetForegroundWindow, [], HWND)
_sig(user32.FindWindowW, [LPWSTR, LPWSTR], HWND)
_sig(user32.GetClientRect, [HWND, ctypes.POINTER(_RECT)], BOOL)
_sig(user32.GetWindowRect, [HWND, ctypes.POINTER(_RECT)], BOOL)
_sig(user32.ScreenToClient, [HWND, ctypes.POINTER(_POINT)], BOOL)
_sig(kernel32.OpenProcess, [DWORD, BOOL, DWORD], HANDLE)
_sig(kernel32.CloseHandle, [HANDLE], BOOL)
_sig(
    kernel32.QueryFullProcessImageNameW,
    [HANDLE, DWORD, LPWSTR, ctypes.POINTER(DWORD)],
    BOOL,
)

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
GW_OWNER = 4
WM_CLOSE = 0x0010
WM_COMMAND = 0x0111
WM_SYSCOMMAND = 0x0112
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_NCLBUTTONDOWN = 0x00A1
WM_NCLBUTTONUP = 0x00A2
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
MK_LBUTTON = 0x0001
SC_CLOSE = 0xF060
BM_CLICK = 0x00F5
IDCANCEL = 2
IDNO = 7
VK_ESCAPE = 0x1B
VK_F4 = 0x73
HTCAPTION = 2
HTLEFT = 10
HTRIGHT = 11
HTTOP = 12
HTTOPLEFT = 13
HTTOPRIGHT = 14
HTBOTTOM = 15
HTBOTTOMLEFT = 16
HTBOTTOMRIGHT = 17
HTCLOSE = 20
SMTO_BLOCK = 0x0001
SMTO_ABORTIFHUNG = 0x0002
CREATE_NO_WINDOW = 0x08000000

# ── App Constants ────────────────────────────────────────────────────────
APP_NAME = "IDM Cleaner & Popup Killer"
APP_VERSION = "5.3.0"
GITHUB_REPOSITORY = "ynwglobal/idm-popup-killer"
UPDATE_URL = (
    "https://api.github.com/repos/" + GITHUB_REPOSITORY
    + "/contents/idm_cleaner.py?ref=main"
)
BACKUP_ROOT = os.path.join(os.path.expanduser("~"), "IDM_Cleaner_Backups")

IDM_PROCESSES = [
    "IDMan.exe",
    "IDMIntegrator64.exe",
    "IDMIntegrator.exe",
    "IDMGrHlp.exe",
    "IEMonitor.exe",
    "IDMShellExt.exe",
    "IDMHelper.exe",
]

# Casefolded frozenset used for strict, exact-match IDM process identification.
_IDM_PROCESSES_LOWER = frozenset(name.casefold() for name in IDM_PROCESSES)
_PID_NAME_CACHE = {}


def _bootstrap_pywebview():
    try:
        import webview  # noqa: F401

        return
    except ImportError:
        pass
    print("[*] pywebview not found — installing...")
    try:
        subprocess.check_call([
            sys.executable,
            "-m",
            "pip",
            "install",
            "--user",
            "--disable-pip-version-check",
            "pywebview",
        ])
        os.execv(sys.executable, [sys.executable] + sys.argv)
    except Exception as e:
        print(f"[!] Could not install pywebview: {e}")
        sys.exit(1)


def is_windows():
    return sys.platform.startswith("win")


def is_admin():
    if not is_windows():
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin():
    if is_admin():
        return
    try:
        params = " ".join(f'"{a}"' for a in sys.argv)
        rc = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, params, None, 1
        )
        if rc <= 32:
            print(f"[!] Elevation failed (code {rc})")
    except Exception as e:
        print(f"[!] Could not elevate: {e}")
    sys.exit(0)


# ── Popup Killer Text & Locales ──────────────────────────────────────────
EXPIRED_TRIAL_HINTS = [
    "free trial period has expired",
    "trial period has expired",
    "trial period expired",
    "trial has expired",
    "trial expired",
]
_LOCALES = [
    (
        "en",
        [
            "register",
            "buy now",
            "unregistered",
            "activate",
            "purchase",
            "license",
            "trial",
            "30-day",
            "30 day",
            "serial",
            "activation",
            "registration",
            "do you want to register",
            "register it now",
            "not registered",
        ],
        [
            "remind me later",
            "remind me",
            "later",
            "not now",
            "no thanks",
            "no, thanks",
        ],
    ),
    (
        "es",
        [
            "registrar",
            "compra ahora",
            "comprar ahora",
            "no registrado",
            "no registrada",
            "activar",
            "licencia",
            "periodo de prueba",
            "período de prueba",
            "numero de serie",
            "número de serie",
            "activacion",
            "activación",
            "registrarse",
        ],
        [
            "recordar mas tarde",
            "recordar más tarde",
            "recordarme mas tarde",
            "recordarme más tarde",
            "mas tarde",
            "más tarde",
            "ahora no",
            "no, gracias",
        ],
    ),
    (
        "ru",
        [
            "регистрац",
            "зарегистрир",
            "купить",
            "незарегистрир",
            "активац",
            "лиценз",
            "пробн",
            "серийн",
        ],
        [
            "напомнить позже",
            "напомнить позднее",
            "позже",
            "не сейчас",
            "нет, спасибо",
        ],
    ),
    (
        "de",
        [
            "registrier",
            "jetzt kaufen",
            "unregistriert",
            "nicht registriert",
            "aktivier",
            "lizenz",
            "testversion",
            "seriennummer",
        ],
        [
            "spater erinnern",
            "später erinnern",
            "spater",
            "später",
            "nicht jetzt",
            "nein danke",
        ],
    ),
    (
        "fr",
        [
            "enregistrer",
            "acheter",
            "non enregist",
            "activer",
            "licence",
            "periode d'essai",
            "période d'essai",
            "numero de serie",
            "numéro de série",
            "inscription",
        ],
        [
            "rappeler plus tard",
            "me le rappeler plus tard",
            "plus tard",
            "pas maintenant",
            "non merci",
        ],
    ),
    (
        "pt",
        [
            "registrar",
            "registar",
            "comprar agora",
            "nao registrado",
            "não registrado",
            "nao registrada",
            "não registrada",
            "nao registado",
            "não registado",
            "ativar",
            "licenca",
            "licença",
            "avaliacao",
            "avaliação",
            "versao de teste",
            "versão de teste",
            "numero de serie",
            "número de série",
            "activacao",
            "ativação",
        ],
        [
            "lembrar mais tarde",
            "lembrar-me mais tarde",
            "mais tarde",
            "agora nao",
            "agora não",
            "nao, obrigado",
            "não, obrigado",
        ],
    ),
    (
        "ar",
        [
            "تسجيل",
            "غير مسجل",
            "شراء",
            "اشتري",
            "ترخيص",
            "تفعيل",
            "تجريب",
            "رقم تسلسلي",
            "التسجيل",
        ],
        [
            "ذكرني لاحقا",
            "ذكّرني لاحقاً",
            "لاحقا",
            "ليس الان",
            "ليس الآن",
            "لا شكرا",
            "لا شكراً",
        ],
    ),
    (
        "vi",
        [
            "dang ky",
            "đăng ký",
            "chua dang ky",
            "chưa đăng ký",
            "mua ngay",
            "kich hoat",
            "kích hoạt",
            "giay phep",
            "giấy phép",
            "dung thu",
            "dùng thử",
            "so seri",
            "số seri",
        ],
        [
            "nhac toi sau",
            "nhắc tôi sau",
            "nhac lai sau",
            "nhắc lại sau",
            "de sau",
            "để sau",
            "khong phai bay gio",
            "không phải bây giờ",
        ],
    ),
    (
        "zh-Hans",
        [
            "注册",
            "立即购买",
            "未注册",
            "激活",
            "许可证",
            "试用",
            "序列号",
            "购买",
            "登记",
        ],
        ["稍后提醒", "以后提醒", "稍后", "以后再说", "暂不", "暂不注册"],
    ),
    (
        "zh-Hant",
        [
            "註冊",
            "立即購買",
            "未註冊",
            "啟用",
            "許可證",
            "試用",
            "序號",
            "購買",
            "登記",
        ],
        ["稍後提醒", "以後提醒", "稍後", "以後再說", "暫不", "暫不註冊"],
    ),
    (
        "tr",
        [
            "kayit ol",
            "kayıt ol",
            "kaydol",
            "satin al",
            "satın al",
            "lisanssiz",
            "lisanssız",
            "etkinlestir",
            "etkinleştir",
            "lisans",
            "deneme",
            "seri numarasi",
            "seri numarası",
        ],
        [
            "daha sonra hatirlat",
            "daha sonra hatırlat",
            "hatirlat",
            "hatırlat",
            "daha sonra",
            "simdi degil",
            "şimdi değil",
        ],
    ),
    (
        "id",
        [
            "belum terdaftar",
            "beli sekarang",
            "aktivasi",
            "lisensi",
            "uji coba",
            "nomor seri",
            "mendaftar",
            "registrasi",
        ],
        ["ingatkan saya nanti", "nanti saja", "jangan sekarang"],
    ),
    (
        "fa",
        [
            "ثبت نام",
            "ثبت‌نام",
            "خرید",
            "مجوز",
            "فعال سازی",
            "فعال‌سازی",
            "فعالسازی",
            "ازمایشی",
            "آزمایشی",
            "شماره سریال",
        ],
        [
            "بعدا یادآوری کن",
            "بعداً یادآوری کن",
            "یادآوری بعدی",
            "بعدا",
            "بعداً",
            "الان نه",
            "الآن نه",
        ],
    ),
]
_FALLBACK_GROUPS = [
    [
        "no",
        "non",
        "nein",
        "nao",
        "não",
        "нет",
        "لا",
        "không",
        "否",
        "hayır",
        "tidak",
        "خیر",
    ],
    [
        "cancel",
        "cancelar",
        "annuler",
        "abbrechen",
        "отмена",
        "إلغاء",
        "الغاء",
        "hủy",
        "取消",
        "iptal",
        "batal",
        "لغو",
        "انصراف",
    ],
    [
        "close",
        "cerrar",
        "fechar",
        "fermer",
        "schließen",
        "закрыть",
        "إغلاق",
        "اغلاق",
        "đóng",
        "关闭",
        "關閉",
        "kapat",
        "tutup",
        "بستن",
    ],
    ["dismiss", "dispensar"],
    ["ok", "okay", "tamam", "موافق", "确定", "確定"],
    ["×", "✕", "✖", "⨯", "✗", "✘", "╳"],
]
_ACCEL_SUFFIX = re.compile(r"[(（]\s*&[^)）]{0,4}[)）]")
_FORMAT_CHARS = dict.fromkeys(
    (
        0x200C,
        0x200D,
        0x200E,
        0x200F,
        0x202A,
        0x202B,
        0x202C,
        0x2066,
        0x2067,
        0x2069,
        0xFEFF,
        0x0640,
    ),
    None,
)


def strip_accel(text):
    text = _ACCEL_SUFFIX.sub("", text)
    out, i, n = [], 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "&":
            if i + 1 < n and text[i + 1] == "&":
                out.append("&")
                i += 2
            else:
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def norm_text(text):
    if not text:
        return ""
    folded = unicodedata.normalize("NFKC", text)
    folded = strip_accel(folded)
    folded = folded.translate(_FORMAT_CHARS)
    folded = folded.casefold().replace("đ", "d")
    decomposed = unicodedata.normalize("NFKD", folded)
    chars = []
    for ch in decomposed:
        if unicodedata.combining(ch):
            continue
        cp = ord(ch)
        if 0x064B <= cp <= 0x065F or cp in (
            0x0670,
            0x06D6,
            0x06D7,
            0x06D8,
            0x06D9,
            0x06DA,
            0x06DB,
            0x06DC,
            0x06DF,
            0x06E0,
            0x06E1,
            0x06E2,
            0x06E3,
            0x06E4,
            0x06E7,
            0x06E8,
            0x06EA,
            0x06EB,
            0x06EC,
            0x06ED,
        ):
            continue
        chars.append(ch)
    return " ".join("".join(chars).split())


def _dedupe(items):
    out, seen = [], set()
    for item in items:
        raw = str(item).strip()
        key = norm_text(raw)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(raw)
    return out


REGISTER_HINTS, DISMISS_BUTTONS, FALLBACK_BUTTONS = [], [], []
hints, primary = [], []
for code, locale_hints, locale_buttons in _LOCALES:
    hints.extend(locale_hints)
    primary.extend(locale_buttons)
generics = [label for group in _FALLBACK_GROUPS for label in group]
REGISTER_HINTS = _dedupe(hints)
DISMISS_BUTTONS = _dedupe(primary + generics)
FALLBACK_BUTTONS = _dedupe(generics)


# ── Win32 Helpers ────────────────────────────────────────────────────────
def get_window_text(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def get_class_name(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def get_pid(hwnd):
    pid = DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def pid_to_name(pid):
    if not pid:
        return ""
    now = time.monotonic()
    cached = _PID_NAME_CACHE.get(pid)
    if cached and now - cached[0] < 10:
        return cached[1]
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        _PID_NAME_CACHE[pid] = (now, "")
        return ""
    try:
        size = DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(
            handle, 0, buf, ctypes.byref(size)
        ):
            name = buf.value.rsplit("\\", 1)[-1]
        else:
            name = ""
        _PID_NAME_CACHE[pid] = (now, name)
        return name
    finally:
        kernel32.CloseHandle(handle)


def _is_idm_process(process_name):
    """STRICT: only true for exact IDM helper binary names.

    This is the *only* criterion the popup killer uses to decide whether
    a window is in scope. Non-IDM windows are never touched, even if
    their visible text happens to match IDM's trial-expired phrasing.
    """
    if not process_name:
        return False
    return process_name.casefold() in _IDM_PROCESSES_LOWER


def child_texts(hwnd):
    out = []

    def cb(child, _):
        buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(child, buf, 512)
        text = buf.value.strip()
        if text:
            out.append(text)
        return True

    user32.EnumChildWindows(hwnd, EnumProc(cb), 0)
    return out


def _contains_expired_trial_text(texts):
    blob = norm_text(" ".join(texts))
    return any(norm_text(hint) in blob for hint in EXPIRED_TRIAL_HINTS)


def _is_idm_main_window(hwnd):
    found = []

    def cb(child, _):
        if get_class_name(child) == "SysListView32":
            found.append(child)
            return False
        return True

    user32.EnumChildWindows(hwnd, EnumProc(cb), 0)
    return bool(found)


def idm_dialog_windows():
    """Return visible top-level windows owned by an exact IDM process.

    STRICT IDM-ONLY POLICY
    ----------------------
    A window is in scope only if its owning process basename exactly
    matches one of the known IDM helper binaries (case-insensitive).
    There is no text-matching fallback: a non-IDM window whose contents
    happen to mention trial expiry is *not* targeted, even if the text
    matches exactly. IDM's main window is also skipped.
    """
    found, seen = [], set()

    def top_cb(hwnd, _):
        if hwnd in seen:
            return True
        if not user32.IsWindowVisible(hwnd):
            return True
        if user32.IsIconic(hwnd):
            return True
        seen.add(hwnd)
        process_name = pid_to_name(get_pid(hwnd))
        # Hard gate: only IDM-owned windows are candidates.
        if not _is_idm_process(process_name):
            return True
        # Skip the main IDM window (it has a SysListView32 child).
        if _is_idm_main_window(hwnd):
            return True
        found.append(hwnd)
        return True

    user32.EnumWindows(EnumProc(top_cb), 0)
    return found


def fingerprint(hwnd):
    texts = child_texts(hwnd)
    raw = " ".join([get_window_text(hwnd)] + texts)
    process_name = pid_to_name(get_pid(hwnd))
    rect = _RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return {
        "hwnd": hwnd,
        "title": get_window_text(hwnd),
        "class": get_class_name(hwnd),
        "has_owner": bool(user32.GetWindow(hwnd, GW_OWNER)),
        "children": texts,
        "blob": norm_text(raw),
        "process": process_name,
        "is_idm": _is_idm_process(process_name),
        "rect": (rect.left, rect.top, rect.right, rect.bottom),
    }


def classify(win):
    if not win:
        return None
    if not win.get("is_idm"):
        return None
    blob = win["blob"]
    if any(norm_text(hint) in blob for hint in EXPIRED_TRIAL_HINTS):
        return "expired_trial"
    # IDM sometimes exposes its trial notice as an owner-linked standard
    # dialog with neither a title nor readable child text. idm_dialog_windows
    # has already enforced the exact IDM process allowlist before this runs.
    if win["class"] == "#32770" and win.get("has_owner") and not blob:
        return "expired_trial"
    # The IDM expired-trial offer is custom-drawn: its visible headline and
    # controls are absent from Win32 text enumeration, and it may have no
    # owner. In the observed IDM build it is a large blank #32770 window.
    # Keep this exception narrow so ordinary IDM dialogs stay alone.
    rect = win.get("rect")
    if (
        win["class"] == "#32770"
        and win.get("process", "").casefold() == "idman.exe"
        and not blob
        and rect
        and rect[2] - rect[0] >= 700
        and rect[3] - rect[1] >= 380
    ):
        return "expired_trial"
    if win["class"] != "#32770":
        return None
    if "about internet download manager" in blob and "trial" not in blob:
        return "main"
    for hint in REGISTER_HINTS:
        if norm_text(hint) in blob:
            return "register"
    return "main"


def _child_labels(hwnd):
    found = []

    def cb(child, _):
        buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(child, buf, 512)
        text = buf.value.strip()
        if text:
            found.append((child, text, norm_text(text)))
        return True

    user32.EnumChildWindows(hwnd, EnumProc(cb), 0)
    return found


def fire_first_label(hwnd, labels):
    wanted, seen = [], set()
    for label in labels:
        key = norm_text(label)
        if key and key not in seen:
            seen.add(key)
            wanted.append(key)
    if not wanted:
        return None
    kids = _child_labels(hwnd)
    for key in wanted:
        for child, raw, folded in kids:
            if folded == key:
                user32.PostMessageW(child, BM_CLICK, 0, 0)
                return raw
    return None


def _find_close_child(hwnd):
    parent_rect = _RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(parent_rect)):
        return None
    width, height = parent_rect.right, parent_rect.bottom
    if width < 40 or height < 40:
        return None
    candidates = []

    def cb(child, _):
        if not user32.IsWindowVisible(child):
            return True
        r = _RECT()
        if not user32.GetWindowRect(child, ctypes.byref(r)):
            return True
        cw, ch = r.right - r.left, r.bottom - r.top
        if cw < 4 or ch < 4 or cw > width // 3 or ch > height // 3:
            return True
        pt = _POINT(r.left, r.top)
        if not user32.ScreenToClient(hwnd, ctypes.byref(pt)):
            return True
        cx, cy = pt.x + cw // 2, pt.y + ch // 2
        if cx < width * 0.75 or cy > height * 0.20:
            return True
        candidates.append((child, cx, cy, cw, ch))
        return True

    user32.EnumChildWindows(hwnd, EnumProc(cb), 0)
    if not candidates:
        return None
    candidates.sort(key=lambda t: (t[3] * t[4],))
    return candidates[0]


def _click_top_right(hwnd, log, stop_event=None):
    rect = _RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        return False
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width < 40 or height < 40:
        return False
    fired = False
    child = _find_close_child(hwnd)
    if child is not None:
        ch, cx, cy, cw, chh = child
        cls = get_class_name(ch).casefold()
        if "button" in cls:
            user32.PostMessageW(ch, BM_CLICK, 0, 0)
            log("    hwnd=%s BM_CLICK child %r" % (ch, get_window_text(ch)))
            return True
        lparam = (((chh // 2) & 0xFFFF) << 16) | ((cw // 2) & 0xFFFF)
        user32.PostMessageW(ch, WM_LBUTTONDOWN, MK_LBUTTON, lparam)
        user32.PostMessageW(ch, WM_LBUTTONUP, 0, lparam)
        log(
            "    hwnd=%s click child %s at (%d,%d)"
            % (ch, cls, cw // 2, chh // 2)
        )
        return True
    x_offsets = (5, 9, 14, 20, 28, 38)
    y_offsets = (2, 6, 11, 18, 26)
    points = []
    for xo in x_offsets:
        for yo in y_offsets:
            cx, cy = width - xo, yo
            if cx <= 1 or cy >= height - 1:
                continue
            points.append((cx, cy))
    points.append((
        max(1, width - max(12, round(width * 0.029))),
        max(1, round(height * 0.04)),
    ))
    for cx, cy in points:
        if stop_event is not None and stop_event.is_set():
            return fired
        if not user32.IsWindow(hwnd):
            return True
        lparam = ((cy & 0xFFFF) << 16) | (cx & 0xFFFF)
        user32.PostMessageW(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, lparam)
        user32.PostMessageW(hwnd, WM_LBUTTONUP, 0, lparam)
        fired = True
        log("    hwnd=%s WM_LBUTTONDOWN at (%d,%d)" % (hwnd, cx, cy))
        if stop_event is not None:
            if stop_event.wait(0.04):
                return True
        else:
            time.sleep(0.02)
    return fired


def close_popups_batch(
    wins, log, aggressive=None, pass_delay=0.15, stop_event=None
):
    if not wins:
        return []
    remaining = list(wins)

    def aggr(win):
        return bool(win.get("_aggressive", aggressive))

    def stopped():
        return stop_event is not None and stop_event.is_set()

    def next_pass(seconds):
        if stop_event is not None:
            return stop_event.wait(seconds)
        time.sleep(seconds)
        return False

    def refresh():
        return [w for w in remaining if user32.IsWindow(w["hwnd"])]

    # Expired-trial and registration windows usually honor WM_CLOSE. Try it
    # first so the normal path takes one message and a short confirmation wait.
    for win in remaining:
        if stopped():
            break
        hwnd = win["hwnd"]
        if aggr(win) and user32.IsWindow(hwnd):
            user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            log("    hwnd=%s WM_CLOSE (fast path)" % hwnd)
    if next_pass(0.05):
        return refresh()
    remaining = refresh()

    for win in remaining:
        if stopped():
            break
        hwnd = win["hwnd"]
        if not aggr(win) or not user32.IsWindow(hwnd):
            continue
        _click_top_right(hwnd, log, stop_event=stop_event)
    if next_pass(pass_delay):
        return refresh()
    remaining = refresh()

    for win in remaining:
        hwnd = win["hwnd"]
        if stopped() or not user32.IsWindow(hwnd):
            continue
        clicked = fire_first_label(hwnd, DISMISS_BUTTONS)
        if clicked:
            log("    hwnd=%s click %r" % (hwnd, clicked))
    if next_pass(pass_delay):
        return refresh()
    remaining = refresh()

    for win in remaining:
        hwnd = win["hwnd"]
        if stopped():
            break
        clicked = fire_first_label(hwnd, FALLBACK_BUTTONS)
        if clicked:
            log("    hwnd=%s click %r (pass 2)" % (hwnd, clicked))
    if next_pass(pass_delay):
        return refresh()
    remaining = refresh()

    def post_aggressive(message, wparam, label):
        acted = False
        for win in remaining:
            if not aggr(win):
                continue
            hwnd = win["hwnd"]
            if not user32.IsWindow(hwnd):
                continue
            user32.PostMessageW(hwnd, message, wparam, 0)
            log("    hwnd=%s %s" % (hwnd, label))
            acted = True
        return acted

    def send_aggressive(message, wparam, lparam, timeout_ms, label):
        acted = False
        result = _UINT_PTR(0)
        for win in remaining:
            if not aggr(win):
                continue
            hwnd = win["hwnd"]
            if not user32.IsWindow(hwnd):
                continue
            user32.SendMessageTimeoutW(
                hwnd,
                message,
                wparam,
                lparam,
                SMTO_BLOCK | SMTO_ABORTIFHUNG,
                timeout_ms,
                ctypes.byref(result),
            )
            log("    hwnd=%s %s (sync)" % (hwnd, label))
            acted = True
        return acted

    if any(aggr(w) for w in remaining) and not stopped():
        if post_aggressive(WM_COMMAND, IDNO, "WM_COMMAND IDNO"):
            if next_pass(pass_delay):
                return refresh()
            remaining = refresh()
        if any(aggr(w) for w in remaining) and post_aggressive(
            WM_COMMAND, IDCANCEL, "WM_COMMAND IDCANCEL"
        ):
            if next_pass(pass_delay):
                return refresh()
            remaining = refresh()
        if any(aggr(w) for w in remaining) and post_aggressive(
            WM_SYSCOMMAND, SC_CLOSE, "WM_SYSCOMMAND SC_CLOSE"
        ):
            if next_pass(pass_delay):
                return refresh()
            remaining = refresh()
        if any(aggr(w) for w in remaining):
            post_aggressive(WM_CLOSE, 0, "WM_CLOSE")
            if next_pass(pass_delay * 2):
                return refresh()
            remaining = refresh()
        if any(aggr(w) for w in remaining):
            for win in remaining:
                if not aggr(win):
                    continue
                hwnd = win["hwnd"]
                if not user32.IsWindow(hwnd):
                    continue
                user32.PostMessageW(hwnd, WM_KEYDOWN, VK_ESCAPE, 0x00000001)
                user32.PostMessageW(hwnd, WM_KEYUP, VK_ESCAPE, 0xC0000001)
                log("    hwnd=%s WM_KEYDOWN VK_ESCAPE" % hwnd)
            if next_pass(pass_delay):
                return refresh()
            remaining = refresh()
        if any(aggr(w) for w in remaining):
            for win in remaining:
                if not aggr(win):
                    continue
                hwnd = win["hwnd"]
                if not user32.IsWindow(hwnd):
                    continue
                user32.PostMessageW(hwnd, WM_SYSKEYDOWN, VK_F4, 0x20000001)
                user32.PostMessageW(hwnd, WM_SYSKEYUP, VK_F4, 0xC0000001)
                log("    hwnd=%s WM_SYSKEYDOWN VK_F4 (Alt+F4)" % hwnd)
            if next_pass(pass_delay):
                return refresh()
            remaining = refresh()
        if any(aggr(w) for w in remaining):
            if send_aggressive(WM_CLOSE, 0, 0, 1000, "WM_CLOSE"):
                if next_pass(pass_delay * 2):
                    return refresh()
                remaining = refresh()
        if any(aggr(w) for w in remaining):
            if send_aggressive(
                WM_SYSCOMMAND, SC_CLOSE, 0, 1000, "WM_SYSCOMMAND SC_CLOSE"
            ):
                if next_pass(pass_delay):
                    return refresh()
                remaining = refresh()
        if any(aggr(w) for w in remaining):
            if send_aggressive(
                WM_NCLBUTTONDOWN, HTCLOSE, 0, 500, "WM_NCLBUTTONDOWN HTCLOSE"
            ):
                for win in remaining:
                    if aggr(win) and user32.IsWindow(win["hwnd"]):
                        user32.PostMessageW(
                            win["hwnd"], WM_NCLBUTTONUP, HTCLOSE, 0
                        )
                if next_pass(pass_delay):
                    return refresh()
                remaining = refresh()
        if any(aggr(w) for w in remaining):
            for win in remaining:
                if not aggr(win):
                    continue
                hwnd = win["hwnd"]
                if not user32.IsWindow(hwnd):
                    continue
                _click_top_right(hwnd, log, stop_event=stop_event)
            if next_pass(pass_delay):
                return refresh()
            remaining = refresh()

    return [w for w in remaining if user32.IsWindow(w["hwnd"])]


# ── App State & API ──────────────────────────────────────────────────────
_WINDOW = None
_APP_HWND = None


def _resolve_app_hwnd():
    """Find the current process's main visible top-level window.

    Tightened in v5.1.1: prefer the largest visible window of this process,
    skip console host windows, skip owned/dialog windows, and require a
    minimum size so we never accidentally grab a splash, tooltip or
    background popup helper.
    """
    global _APP_HWND
    if _APP_HWND and user32.IsWindow(_APP_HWND):
        return _APP_HWND

    my_pid = os.getpid()
    candidates = []

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        if user32.IsIconic(hwnd):
            return True
        if get_pid(hwnd) != my_pid:
            return True
        if user32.GetWindow(hwnd, GW_OWNER):
            return True
        cls = get_class_name(hwnd)
        if cls in ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS"):
            return True
        rect = _RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return True
        w = rect.right - rect.left
        h = rect.bottom - rect.top
        if w < 400 or h < 300:
            return True
        candidates.append((w * h, hwnd))
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    if candidates:
        candidates.sort(reverse=True)
        _APP_HWND = candidates[0][1]
    return _APP_HWND


def _apply_glass_effect(hwnd):
    """Enable Windows acrylic plus real desktop translucency on the host."""
    # WinForms/WebView2 ignores pywebview's `transparent` flag on Windows.
    # Use the native layered-window alpha and Windows 10 acrylic backdrop.
    get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
    set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
    get_long.argtypes = [HWND, ctypes.c_int]
    get_long.restype = _LONG_PTR
    set_long.argtypes = [HWND, ctypes.c_int, _LONG_PTR]
    set_long.restype = _LONG_PTR
    ex_style = get_long(hwnd, -20)  # GWL_EXSTYLE
    if not ex_style & 0x00080000:  # WS_EX_LAYERED
        set_long(hwnd, -20, ex_style | 0x00080000)
    set_alpha = user32.SetLayeredWindowAttributes
    set_alpha.argtypes = [HWND, DWORD, ctypes.c_ubyte, DWORD]
    set_alpha.restype = BOOL
    set_alpha(hwnd, 0, 190, 0x00000002)  # LWA_ALPHA; ~75% opacity

    class _ACCENT_POLICY(ctypes.Structure):
        _fields_ = [
            ("state", ctypes.c_int),
            ("flags", ctypes.c_int),
            ("gradient", DWORD),
            ("animation", ctypes.c_int),
        ]

    class _COMPOSITION_DATA(ctypes.Structure):
        _fields_ = [
            ("attribute", ctypes.c_int),
            ("data", ctypes.c_void_p),
            ("size", ctypes.c_size_t),
        ]

    policy = _ACCENT_POLICY(4, 2, 0xCC211710, 0)  # acrylic blur + dark tint
    data = _COMPOSITION_DATA(
        19, ctypes.cast(ctypes.byref(policy), ctypes.c_void_p), ctypes.sizeof(policy)
    )
    try:
        set_composition = user32.SetWindowCompositionAttribute
        set_composition.argtypes = [HWND, ctypes.POINTER(_COMPOSITION_DATA)]
        set_composition.restype = BOOL
        set_composition(hwnd, ctypes.byref(data))
    except (AttributeError, OSError):
        pass


def _version_key(value):
    parts = re.findall(r"\d+", value or "")
    return tuple(int(part) for part in parts[:4]) or (0,)


def _fetch_update_candidate(timeout=8):
    request = urllib.request.Request(
        UPDATE_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "Cache-Control": "no-cache",
            "User-Agent": f"IDM-Cleaner/{APP_VERSION}",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read(2_500_000).decode("utf-8"))
    if payload.get("type") != "file" or payload.get("path") != "idm_cleaner.py":
        raise ValueError("GitHub did not return the expected script")
    if payload.get("encoding") != "base64" or not payload.get("content"):
        raise ValueError("GitHub returned an unsupported file encoding")
    raw = base64.b64decode(payload["content"], validate=False)
    if len(raw) > 2_000_000:
        raise ValueError("GitHub update file is unexpectedly large")
    git_blob = hashlib.sha1(
        b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw
    ).hexdigest()
    if git_blob != payload.get("sha"):
        raise ValueError("GitHub file hash verification failed")
    text = raw.decode("utf-8-sig")
    match = re.search(r'^APP_VERSION\s*=\s*["\']([^"\']+)', text, re.MULTILINE)
    if (
        not match
        or 'APP_NAME = "IDM Cleaner & Popup Killer"' not in text
        or 'if __name__ == "__main__":' not in text
    ):
        raise ValueError("GitHub file does not look like an IDM Cleaner release")
    compile(text, UPDATE_URL, "exec")
    return {
        "raw": raw,
        "text": text,
        "version": match.group(1),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def _validate_update_candidate(path, expected_version):
    try:
        result = subprocess.run(
            [sys.executable, path, "--self-test"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            env=dict(os.environ, IDM_CLEANER_SELF_TEST="1"),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    marker = f"idm-cleaner-self-test-ok {expected_version}"
    output = (result.stdout or "") + (result.stderr or "")
    return result.returncode == 0 and marker in output, output[-500:]


class CleanerApi:

    def __init__(self):
        self._running = False
        self._backup_dir = BACKUP_ROOT
        self._auto_update_enabled = True
        self._update_lock = threading.Lock()
        self._popup_thread = None
        self._popup_stop = threading.Event()
        self._popup_stats = {
            "register": 0,
            "nag": 0,
            "expired_trial": 0,
            "fail": 0,
        }

    # Native Win32 drag trigger for frameless window.
    # Edge resize is handled natively by pywebview (frameless=True,
    # resizable=True); the begin_resize helper is kept below only as an
    # escape hatch — it is no longer wired to the UI.
    def begin_drag(self):
        hwnd = _resolve_app_hwnd()
        if hwnd:
            user32.ReleaseCapture()
            user32.SendMessageW(hwnd, WM_NCLBUTTONDOWN, HTCAPTION, 0)

    def begin_resize(self, edge):
        hwnd = _resolve_app_hwnd()
        if not hwnd:
            return
        if user32.IsZoomed(hwnd):
            return
        hit_map = {
            "left": HTLEFT,
            "right": HTRIGHT,
            "top": HTTOP,
            "top-left": HTTOPLEFT,
            "top-right": HTTOPRIGHT,
            "bottom": HTBOTTOM,
            "bottom-left": HTBOTTOMLEFT,
            "bottom-right": HTBOTTOMRIGHT,
        }
        ht = hit_map.get(edge)
        if ht:
            user32.ReleaseCapture()
            user32.SendMessageW(hwnd, WM_NCLBUTTONDOWN, ht, 0)

    def minimize(self):
        if _WINDOW:
            _WINDOW.minimize()

    def maximize(self):
        if _WINDOW:
            if _WINDOW.maximized:
                _WINDOW.restore()
            else:
                _WINDOW.maximize()

    def fullscreen(self):
        if _WINDOW:
            toggle = getattr(_WINDOW, "toggle_fullscreen", None)
            if toggle:
                toggle()
            elif _WINDOW.maximized:
                _WINDOW.restore()
            else:
                _WINDOW.maximize()

    def close(self):
        if _WINDOW:
            _WINDOW.destroy()
        self.stop_popup_killer()

    def copy_text(self, value):
        """Write Unicode text through the native clipboard API."""
        if not isinstance(value, str):
            return {"ok": False, "error": "Clipboard input must be text."}
        if len(value) > 5_000_000:
            return {"ok": False, "error": "Log is too large to copy."}

        user32.OpenClipboard.argtypes = [HWND]
        user32.OpenClipboard.restype = BOOL
        user32.EmptyClipboard.argtypes = []
        user32.EmptyClipboard.restype = BOOL
        user32.SetClipboardData.argtypes = [UINT, HANDLE]
        user32.SetClipboardData.restype = HANDLE
        user32.CloseClipboard.argtypes = []
        user32.CloseClipboard.restype = BOOL
        kernel32.GlobalAlloc.argtypes = [UINT, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = HANDLE
        kernel32.GlobalLock.argtypes = [HANDLE]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [HANDLE]
        kernel32.GlobalUnlock.restype = BOOL
        kernel32.GlobalFree.argtypes = [HANDLE]
        kernel32.GlobalFree.restype = HANDLE

        opened = False
        for _ in range(20):
            if user32.OpenClipboard(_resolve_app_hwnd()):
                opened = True
                break
            time.sleep(0.025)
        if not opened:
            return {"ok": False, "error": "Windows clipboard is busy."}

        memory = None
        try:
            if not user32.EmptyClipboard():
                return {"ok": False, "error": "Could not clear the clipboard."}
            buffer = ctypes.create_unicode_buffer(value)
            memory = kernel32.GlobalAlloc(0x0042, ctypes.sizeof(buffer))
            if not memory:
                return {"ok": False, "error": "Could not allocate clipboard memory."}
            pointer = kernel32.GlobalLock(memory)
            if not pointer:
                return {"ok": False, "error": "Could not lock clipboard memory."}
            ctypes.memmove(pointer, ctypes.addressof(buffer), ctypes.sizeof(buffer))
            kernel32.GlobalUnlock(memory)
            if not user32.SetClipboardData(13, memory):  # CF_UNICODETEXT
                return {"ok": False, "error": "Windows rejected clipboard text."}
            memory = None  # Ownership transfers to Windows on success.
            return {"ok": True}
        finally:
            user32.CloseClipboard()
            if memory:
                kernel32.GlobalFree(memory)

    def get_info(self):
        return {
            "admin": is_admin(),
            "version": APP_VERSION,
            "backup_root": self._backup_dir,
            "steps": [
                {
                    "id": "configtime",
                    "name": "ConfigTime Registry Key",
                    "desc": "Clear trial timestamp and evaluation tracking entry.",
                    "icon": "config",
                },
                {
                    "id": "clsid",
                    "name": "CLSID License Identifier",
                    "desc": (
                        "Remove registration license lock and serial"
                        " identifiers."
                    ),
                    "icon": "license",
                },
                {
                    "id": "appdata",
                    "name": "IDM AppData & Cache",
                    "desc": (
                        "Delete cached configuration, logs, and local"
                        " settings."
                    ),
                    "icon": "appdata",
                },
            ],
        }

    def check_for_updates(self):
        if not self._auto_update_enabled:
            return {"ok": True, "current": APP_VERSION, "available": False, "skipped": True}
        try:
            candidate = _fetch_update_candidate()
            available = _version_key(candidate["version"]) > _version_key(APP_VERSION)
            return {
                "ok": True,
                "current": APP_VERSION,
                "latest": candidate["version"],
                "available": available,
                "sha256": candidate["sha256"],
                "repository": GITHUB_REPOSITORY,
            }
        except (OSError, urllib.error.URLError, UnicodeError, SyntaxError, ValueError) as exc:
            return {"ok": False, "current": APP_VERSION, "error": str(exc)}

    def install_update(self):
        if not self._update_lock.acquire(blocking=False):
            return {"ok": False, "error": "An update is already running."}
        temp_path = None
        try:
            candidate = _fetch_update_candidate(timeout=20)
            version = candidate["version"]
            if _version_key(version) <= _version_key(APP_VERSION):
                return {"ok": False, "error": "No newer version is available."}

            script_path = os.path.abspath(__file__)
            directory = os.path.dirname(script_path)
            fd, temp_path = tempfile.mkstemp(
                prefix=".idm-cleaner-update-", suffix=".py", dir=directory
            )
            with os.fdopen(fd, "wb") as stream:
                stream.write(candidate["raw"])
                stream.flush()
                os.fsync(stream.fileno())

            valid, reason = _validate_update_candidate(temp_path, version)
            if not valid:
                return {"ok": False, "error": f"Update self-test failed: {reason}"}

            backup_path = script_path + ".bak"
            shutil.copy2(script_path, backup_path)
            os.replace(temp_path, script_path)
            temp_path = None

            if _WINDOW is not None:
                self.stop_popup_killer()
                try:
                    _WINDOW.destroy()
                finally:
                    try:
                        subprocess.Popen(
                            [sys.executable, script_path, "--ui"],
                            cwd=directory,
                            close_fds=True,
                        )
                    except OSError:
                        shutil.copy2(backup_path, script_path)
                        raise
                return {"ok": True, "version": version, "restarting": True}
            return {
                "ok": True,
                "version": version,
                "backup": backup_path,
                "restarting": False,
            }
        except (OSError, urllib.error.URLError, UnicodeError, SyntaxError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}
        finally:
            if temp_path and os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass
            self._update_lock.release()

    def _emit(self, event, data=None):
        global _WINDOW
        if _WINDOW is not None:
            try:
                payload = json.dumps(data or {})
                _WINDOW.evaluate_js(
                    f"window.handleEvent({json.dumps(event)}, {payload})"
                )
                return
            except Exception:
                pass

        # Fallback terminal output
        if event == "log":
            msg = data.get("msg", "")
            level = data.get("level", "info")
            color = {
                "info": "\033[94m",
                "success": "\033[92m",
                "warn": "\033[93m",
                "error": "\033[91m",
                "muted": "\033[90m",
            }.get(level, "\033[0m")
            print(f"{color}[{level.upper()}]\033[0m {msg}")
        elif event == "stage":
            print(f"\n\033[96m>>> {data.get('name')} <<<\033[0m")
        elif event == "progress":
            val = data.get("value", 0)
            bar = "█" * (val // 2) + "░" * (50 - (val // 2))
            sys.stdout.write(f"\r\033[96m[{bar}]\033[0m {val}% ")
            sys.stdout.flush()
            if val == 100:
                print()

    def _log(self, msg, level="info"):
        self._emit("log", {"msg": msg, "level": level})

    def _prune_backups(self, keep=3):
        if not os.path.exists(self._backup_dir):
            return
        files = []
        for f in os.listdir(self._backup_dir):
            if f.endswith(".reg") or f.endswith(".zip"):
                path = os.path.join(self._backup_dir, f)
                files.append((os.path.getmtime(path), path))

        files.sort(key=lambda x: x[0], reverse=True)
        deleted = 0
        for mtime, path in files[keep:]:
            try:
                os.remove(path)
                deleted += 1
            except Exception:
                pass
        if deleted > 0:
            self._log(
                f"Pruned {deleted} old backup file(s) to conserve space.",
                "muted",
            )

    # ── Cleanup Logic ──
    def start_clean(self):
        if self._running:
            return {"ok": False}
        self._running = True
        threading.Thread(target=self._worker, daemon=True).start()
        return {"ok": True}

    def _find_idm_pids(self):
        found = []
        for proc in IDM_PROCESSES:
            try:
                r = subprocess.run(
                    [
                        "tasklist",
                        "/FI",
                        f"IMAGENAME eq {proc}",
                        "/NH",
                        "/FO",
                        "CSV",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=6,
                    creationflags=CREATE_NO_WINDOW,
                )
                for line in (r.stdout or "").splitlines():
                    line = line.strip()
                    if not line or line.upper().startswith("INFO:"):
                        continue
                    parts = [p.strip('"') for p in line.split(",")]
                    if len(parts) >= 2 and parts[0].lower() == proc.lower():
                        found.append((proc, int(parts[1])))
            except Exception:
                pass
        return found

    def _force_kill_idm(self):
        procs = self._find_idm_pids()
        if not procs:
            return []
        killed = []
        for proc, pid in procs:
            self._log(f"Terminating {proc} (PID: {pid})...", "warn")
            try:
                r = subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(pid)],
                    capture_output=True,
                    timeout=8,
                    creationflags=CREATE_NO_WINDOW,
                )
                if r.returncode == 0:
                    killed.append(proc)
                    continue
                r2 = subprocess.run(
                    ["taskkill", "/F", "/T", "/IM", proc],
                    capture_output=True,
                    timeout=8,
                    creationflags=CREATE_NO_WINDOW,
                )
                if r2.returncode == 0:
                    killed.append(proc)
            except Exception as e:
                self._log(f"Failed to kill {proc}: {e}", "error")
        if killed:
            time.sleep(1.0)
        return killed

    def _worker(self):
        try:
            self._do_clean()
        except Exception as e:
            self._log(f"Fatal: {e}", "error")
            self._emit("done", {"ok": False, "ok_count": 0, "fail_count": 1})
        finally:
            self._running = False

    def _do_clean(self):
        steps = self.get_info()["steps"]
        self._emit("stage", {"name": "Initializing cleanup"})
        self._emit("progress", {"value": 5})

        self._log("Scanning for active IDM processes...", "info")
        if self._find_idm_pids():
            self._force_kill_idm()
            self._log("Active IDM processes terminated.", "success")
        else:
            self._log("No active IDM processes found.", "success")

        self._emit("progress", {"value": 15})
        os.makedirs(self._backup_dir, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")

        total = len(steps)
        succeeded, failed = 0, 0

        for idx, step in enumerate(steps):
            progress = 15 + int((idx / total) * 80)
            self._emit("progress", {"value": progress})
            self._emit("stage", {"name": f"Processing: {step['name']}"})
            self._emit("step_state", {"id": step["id"], "state": "running"})
            self._log(f"Processing target: {step['name']}...", "info")

            try:
                ok, msg = False, ""
                if step["id"] == "appdata":
                    path = os.path.expandvars(r"%APPDATA%\IDM")
                    if not os.path.isdir(path):
                        ok, msg = True, "Target directory already clean"
                    else:
                        zip_name = os.path.join(
                            self._backup_dir, f"appdata_{stamp}.zip"
                        )
                        try:
                            self._log("Compressing backup archive...", "muted")
                            shutil.make_archive(
                                zip_name.replace(".zip", ""), "zip", path
                            )
                        except Exception as e:
                            self._log(f"Backup archive warning: {e}", "warn")
                        try:
                            shutil.rmtree(path)
                            ok, msg = True, "Removed AppData directory"
                        except PermissionError:
                            r = subprocess.run(
                                ["cmd", "/c", "rmdir", "/S", "/Q", path],
                                capture_output=True,
                                text=True,
                                timeout=15,
                                creationflags=CREATE_NO_WINDOW,
                            )
                            if r.returncode == 0 or not os.path.exists(path):
                                ok, msg = True, "Removed AppData directory"
                            else:
                                ok, msg = False, "Access denied on AppData"
                else:
                    key = (
                        r"HKEY_CURRENT_USER\SOFTWARE\DownloadManager\ConfigTime"
                        if step["id"] == "configtime"
                        else r"HKEY_CURRENT_USER\SOFTWARE\Classes\WOW6432Node\CLSID\{07999AC3-058B-40BF-984F-69EB1E554CA7}"
                    )
                    backup = os.path.join(
                        self._backup_dir, f"{step['id']}_{stamp}.reg"
                    )
                    subprocess.run(
                        ["reg", "export", key, backup, "/y"],
                        capture_output=True,
                        creationflags=CREATE_NO_WINDOW,
                    )
                    r = subprocess.run(
                        ["reg", "delete", key, "/VA", "/F"],
                        capture_output=True,
                        text=True,
                        timeout=10,
                        creationflags=CREATE_NO_WINDOW,
                    )
                    out = ((r.stdout or "") + (r.stderr or "")).strip()
                    if r.returncode == 0:
                        ok, msg = True, f"Cleared {step['name']}"
                    elif (
                        "unable to find" in out.lower()
                        or "cannot find" in out.lower()
                    ):
                        ok, msg = True, "Registry key already clean"
                    else:
                        ok, msg = False, out
            except Exception as e:
                ok, msg = False, str(e)

            if ok:
                succeeded += 1
                self._emit("step_state", {"id": step["id"], "state": "ok"})
                self._log(msg, "success")
            else:
                failed += 1
                self._emit("step_state", {"id": step["id"], "state": "fail"})
                self._log(msg, "error")

            self._emit(
                "time_remaining",
                {"text": f"~0:{max(5, 45 - (idx * 15)):02d}s"},
            )
            time.sleep(0.45)

        self._emit("progress", {"value": 100})
        self._emit("stage", {"name": "Cleanup Complete"})
        self._emit("time_remaining", {"text": "0:00s"})

        if failed == 0:
            self._log(
                f"Complete — {succeeded}/{total} targets cleaned successfully.",
                "success",
            )
        else:
            self._log(
                f"Finished — {succeeded} cleaned, {failed} failed.", "warn"
            )

        self._prune_backups()
        self._emit(
            "done",
            {"ok": failed == 0, "ok_count": succeeded, "fail_count": failed},
        )

    # ── Backup Helpers ──
    def restore_previous(self):
        threading.Thread(target=self._do_restore, daemon=True).start()
        return {"ok": True}

    def _do_restore(self):
        self._emit("stage", {"name": "Restoring backup"})
        self._log("Searching backup directory...", "info")
        if not os.path.exists(self._backup_dir):
            self._log("Backup directory does not exist.", "error")
            self._emit("done", {"ok": False, "ok_count": 0, "fail_count": 1})
            return

        files = os.listdir(self._backup_dir)
        reg_files = [f for f in files if f.endswith(".reg")]
        zip_files = [f for f in files if f.endswith(".zip")]

        if reg_files:
            for rf in reg_files:
                self._log(f"Importing {rf}...", "info")
                subprocess.run(
                    ["reg", "import", os.path.join(self._backup_dir, rf)],
                    capture_output=True,
                    creationflags=CREATE_NO_WINDOW,
                )
            self._log("Registry entries restored.", "success")
        else:
            self._log("No registry backups found.", "warn")

        if zip_files:
            latest_zip = sorted(zip_files)[-1]
            self._log(f"Extracting {latest_zip} to AppData...", "info")
            try:
                shutil.unpack_archive(
                    os.path.join(self._backup_dir, latest_zip),
                    os.path.dirname(os.path.expandvars(r"%APPDATA%\IDM")),
                )
                self._log("AppData directory restored.", "success")
            except Exception as e:
                self._log(f"Extraction failed: {e}", "error")
        else:
            self._log("No AppData archives found.", "warn")

        self._log("Restore operation finished.", "success")
        self._emit(
            "done",
            {
                "ok": True,
                "ok_count": len(reg_files) + len(zip_files),
                "fail_count": 0,
            },
        )

    def clean_old_backups(self):
        if not os.path.exists(self._backup_dir):
            return {"ok": False, "msg": "No backup directory found."}

        files = []
        for f in os.listdir(self._backup_dir):
            if f.endswith(".reg") or f.endswith(".zip"):
                path = os.path.join(self._backup_dir, f)
                files.append((os.path.getmtime(path), path))

        files.sort(key=lambda x: x[0], reverse=True)
        deleted = 0
        for mtime, path in files[3:]:
            try:
                os.remove(path)
                deleted += 1
            except Exception:
                pass

        self._log(f"Removed {deleted} legacy backup file(s).", "info")
        return {"ok": True, "msg": f"Removed {deleted} old backup(s)."}

    def change_backup_dir(self):
        if not _WINDOW:
            return {"ok": False}
        import webview

        result = _WINDOW.create_file_dialog(webview.FOLDER_DIALOG)
        if result and len(result) > 0:
            self._backup_dir = result[0]
            self._log(f"Backup folder updated: {self._backup_dir}", "info")
            return {"ok": True, "path": self._backup_dir}
        return {"ok": False}

    # ── Popup Killer Logic ──
    def start_popup_killer(self):
        if self._popup_thread and self._popup_thread.is_alive():
            return {"ok": True}
        self._popup_stop.clear()
        self._popup_thread = threading.Thread(
            target=self._popup_monitor_loop, daemon=True
        )
        self._popup_thread.start()
        return {"ok": True}

    def stop_popup_killer(self):
        if self._popup_thread:
            self._popup_stop.set()
            self._popup_thread.join(timeout=2)
        return {"ok": True}

    def get_popup_stats(self):
        return self._popup_stats

    def _popup_monitor_loop(self):
        while not self._popup_stop.is_set():
            try:
                targets = []
                for hwnd in idm_dialog_windows():
                    win = fingerprint(hwnd)
                    cls = classify(win)
                    if cls in ("register", "nag", "expired_trial"):
                        win["_class"] = cls
                        win["_aggressive"] = (
                            cls == "register" or cls == "expired_trial"
                        )
                        targets.append(win)

                if targets:
                    self._log(
                        f"Intercepted {len(targets)} IDM dialog(s) —"
                        " dismissing...",
                        "warn",
                    )
                    for target in targets:
                        self._log(
                            "Popup candidate: process=%s class=%r owner=%s "
                            "rect=%s title=%r controls=%r"
                            % (
                                target.get("process", ""),
                                target.get("class", ""),
                                target.get("has_owner", False),
                                target.get("rect", (0, 0, 0, 0)),
                                target.get("title", ""),
                                target.get("children", []),
                            ),
                            "muted",
                        )
                    survivors = close_popups_batch(
                        targets, self._log, stop_event=self._popup_stop
                    )

                    closed_count = len(targets) - len(survivors)
                    for t in targets:
                        if t not in survivors:
                            self._popup_stats[t["_class"]] = (
                                self._popup_stats.get(t["_class"], 0) + 1
                            )

                    if closed_count > 0:
                        self._emit("popup_stats", self._popup_stats)

            except Exception:
                pass
            self._popup_stop.wait(0.25)


def inspect_windows(watch=False, interval=0.5):
    """Read-only Win32 window inventory for popup debugging."""
    print("Read-only inventory of visible top-level windows. Press Ctrl+C to stop.")
    previous = {}
    try:
        while True:
            rows = []

            def cb(hwnd, _):
                if not user32.IsWindowVisible(hwnd):
                    return True
                pid = get_pid(hwnd)
                proc = pid_to_name(pid)
                win = fingerprint(hwnd)
                rect = _RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
                rows.append((hwnd, pid, proc, win, rect))
                return True

            user32.EnumWindows(EnumProc(cb), 0)
            now = time.strftime("%H:%M:%S")
            current = {}
            for hwnd, pid, proc, win, rect in rows:
                details = (
                    pid,
                    proc,
                    win["class"],
                    win["title"],
                    tuple(win["children"]),
                    win["has_owner"],
                    (rect.left, rect.top, rect.right, rect.bottom),
                )
                current[hwnd] = details
                if not watch or previous.get(hwnd) != details:
                    print(
                        f"[{now}] hwnd={hwnd} pid={pid} process={proc!r} "
                        f"class={win['class']!r} "
                        f"idm-classification={classify(win) or 'unclassified'} "
                        f"owner={win['has_owner']} rect=({rect.left},{rect.top},"
                        f"{rect.right},{rect.bottom}) title={win['title']!r} "
                        f"controls={win['children']!r}"
                    )
            for hwnd in previous.keys() - current.keys():
                print(f"[{now}] closed hwnd={hwnd}")
            previous = current
            sys.stdout.flush()
            if not watch:
                return
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\nPopup inspector stopped.")


# ── Frontend UI ──────────────────────────────────────────────────────────
HTML = r"""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>IDM Cleaner</title>
<style>
:root{
  --bg:#0d111a;
  --surface:#161c28;
  --surface-elevated:#1c2333;
  --surface-hover:#222a3d;
  --border:rgba(255,255,255,0.08);
  --border-strong:rgba(255,255,255,0.14);
  --text:#f1f5f9;
  --text-secondary:#94a3b8;
  --text-muted:#64748b;
  --cyan:#22d3ee;
  --blue:#3b82f6;
  --purple:#9333ea;
  --green:#10b981;
  --amber:#f59e0b;
  --red:#ef4444;
}
*{box-sizing:border-box;margin:0;padding:0}
html,body{
  height:100%;overflow:hidden;
  font-family:'Segoe UI Variable','Segoe UI',system-ui,-apple-system,sans-serif;
  color:var(--text);background:transparent;
  user-select:none;
}

body{
  background:
    radial-gradient(ellipse 70% 55% at 12% 8%, rgba(34,211,238,0.10), transparent 60%),
    radial-gradient(ellipse 65% 55% at 88% 92%, rgba(147,51,234,0.12), transparent 60%),
    linear-gradient(180deg, rgba(16,21,34,0.18) 0%, rgba(11,14,22,0.25) 100%);
  border:1px solid rgba(255,255,255,0.10);
  display:flex;flex-direction:column;
}

/* Custom Titlebar */
.titlebar{
  position:relative;
  height:42px;flex-shrink:0;
  display:flex;align-items:center;justify-content:space-between;
  padding:0 12px 0 18px;
  background:rgba(15,19,30,0.44);
  border-bottom:1px solid var(--border);
  cursor:default;
}
.titlebar-center{
  position:absolute;inset:0 126px 0 0;z-index:1;
  display:flex;align-items:center;justify-content:center;gap:10px;
  cursor:grab;
}
.titlebar-center:active{cursor:grabbing}
.win-controls{position:relative;z-index:2}
.pywebview-drag-region{user-select:none;-webkit-user-select:none}
}
.titlebar-title{font-size:13.5px;font-weight:600;color:#fff;letter-spacing:0.2px}
.titlebar-ver{font-size:12px;font-weight:500;color:var(--text-secondary)}
.update-strip{display:none;align-items:center;justify-content:space-between;gap:12px;padding:9px 18px;background:rgba(8,70,59,0.88);border-bottom:1px solid rgba(52,211,153,0.38);color:#d1fae5;font-size:12px}
.update-strip.visible{display:flex;animation:log-enter 0.24s ease-out both}
.update-strip button{padding:5px 11px;border:1px solid rgba(167,243,208,0.42);border-radius:7px;background:rgba(16,185,129,0.18);color:#ecfdf5;font:inherit;font-size:11px;font-weight:600;cursor:pointer}
.update-strip button:hover{background:rgba(16,185,129,0.32)}

.win-controls{display:flex;align-items:center;gap:4px}
.win-btn{
  width:30px;height:28px;border:0;border-radius:6px;
  background:transparent;color:var(--text-secondary);
  display:grid;place-items:center;cursor:pointer;
  transition:background 0.15s, color 0.15s;
}
.win-btn:hover{background:rgba(255,255,255,0.09);color:#fff}
.win-btn.close:hover{background:#e11d48;color:#fff}
.win-btn,.btn-glass,.btn-log,.btn-cta{-webkit-tap-highlight-color:transparent;transform-origin:center}
.win-btn:active,.btn-glass:active,.btn-log:active,.btn-cta:active:not(:disabled){transform:scale(0.96)}
.win-btn:focus-visible,.btn-glass:focus-visible,.btn-log:focus-visible,.btn-cta:focus-visible{outline:2px solid rgba(103,232,249,0.8);outline-offset:2px}

/* Main Workspace */
.workspace{
  flex:1;display:flex;flex-direction:column;
  padding:20px 24px 22px;gap:18px;
  overflow-y:auto;overflow-x:hidden;
}
.workspace::-webkit-scrollbar{width:6px}
.workspace::-webkit-scrollbar-thumb{background:rgba(255,255,255,0.12);border-radius:3px}

/* Top Split Grid */
.top-grid{
  display:grid;
  grid-template-columns:minmax(0, 1.35fr) minmax(290px, 0.9fr);
  gap:22px;align-items:stretch;
}
@media (max-width: 780px){
  .top-grid{grid-template-columns:1fr}
}

.col-header{
  font-size:15px;font-weight:600;color:#fff;
  margin-bottom:12px;letter-spacing:0.1px;
}
.col-header.centered{text-align:center}

/* Cleanup Target Cards */
.targets-stack{display:flex;flex-direction:column;gap:12px}
.target-card{
  position:relative;display:flex;align-items:center;gap:15px;
  padding:16px 18px;
  background:linear-gradient(145deg, rgba(28,35,51,0.56), rgba(22,28,40,0.62));
  border:1px solid var(--border);border-radius:14px;
  box-shadow:0 4px 16px rgba(0,0,0,0.22), inset 0 1px 0 rgba(255,255,255,0.04);
  transition:border-color 0.25s, transform 0.2s, box-shadow 0.25s;
}
.target-card:hover{border-color:var(--border-strong);background:rgba(45,56,77,0.72)}
.target-card.running{
  border-color:rgba(59,130,246,0.55);
  box-shadow:0 0 24px rgba(59,130,246,0.18), inset 0 1px 0 rgba(255,255,255,0.06);
}
.target-card.ok{border-color:rgba(16,185,129,0.42)}
.target-card.fail{border-color:rgba(239,68,68,0.45)}

/* Top-Right Corner Check Badge on Cards */
.corner-check{
  position:absolute;top:9px;right:10px;
  width:17px;height:17px;border-radius:50%;
  background:rgba(148,163,184,0.25);color:#cbd5e1;
  display:grid;place-items:center;
  transition:all 0.25s;
}
.target-card.running .corner-check{background:var(--blue);color:#fff}
.target-card.ok .corner-check{background:#60a5fa;color:#0f172a}
.target-card.fail .corner-check{background:var(--red);color:#fff}

.target-icon-box{
  width:46px;height:46px;border-radius:12px;flex-shrink:0;
  background:rgba(15,20,32,0.65);border:1px solid rgba(255,255,255,0.06);
  display:grid;place-items:center;
}
.target-body{flex:1;min-width:0}
.target-title{font-size:14.5px;font-weight:600;color:#fff;margin-bottom:3px}
.target-desc{font-size:12px;color:var(--text-secondary);line-height:1.38}

.status-pill{
  flex-shrink:0;margin-top:8px;
  padding:5px 14px;border-radius:999px;
  font-size:11.5px;font-weight:500;
  background:rgba(255,255,255,0.06);
  border:1px solid rgba(255,255,255,0.10);
  color:#cbd5e1;min-width:84px;text-align:center;
  transition:all 0.25s;
}
.status-pill.pending{color:#fde68a;background:rgba(245,158,11,0.12);border-color:rgba(245,158,11,0.25)}
.status-pill.running{color:#bae6fd;background:rgba(56,189,248,0.16);border-color:rgba(56,189,248,0.32)}
.status-pill.ok{color:#a7f3d0;background:rgba(16,185,129,0.15);border-color:rgba(16,185,129,0.32)}
.status-pill.fail{color:#fecaca;background:rgba(239,68,68,0.16);border-color:rgba(239,68,68,0.35)}

/* Right Column: Progress & Backup */
.right-stack{display:flex;flex-direction:column;justify-content:space-between;gap:14px}

.progress-panel{
  display:flex;flex-direction:column;align-items:center;justify-content:center;
  padding:6px 12px 4px;
}
.ring-wrap{position:relative;width:146px;height:146px;margin-bottom:10px}
.ring-svg{transform:rotate(-90deg)}
.ring-bg{fill:transparent;stroke:rgba(255,255,255,0.08);stroke-width:12}
.ring-fg{
  fill:transparent;stroke:url(#cyanPurpleGrad);stroke-width:12;
  stroke-linecap:round;stroke-dasharray:389.56;stroke-dashoffset:389.56;
  transition:stroke-dashoffset 0.45s cubic-bezier(0.22,1,0.36,1);
  filter:drop-shadow(0 0 8px rgba(56,189,248,0.3));
}
.ring-value{
  position:absolute;inset:0;display:flex;align-items:center;justify-content:center;
  font-size:30px;font-weight:700;color:#fff;letter-spacing:-0.5px;
}
.progress-status{font-size:13px;font-weight:500;color:#e2e8f0;text-align:center}
.progress-eta{font-size:12.5px;color:var(--text-secondary);margin-top:3px;text-align:center}

/* Backup & Restore Card */
.backup-panel{
  background:linear-gradient(145deg, rgba(28,35,51,0.56), rgba(22,28,40,0.62));
  border:1px solid var(--border);border-radius:14px;
  padding:15px 16px;
  box-shadow:0 4px 16px rgba(0,0,0,0.22), inset 0 1px 0 rgba(255,255,255,0.04);
}
.backup-top{display:flex;align-items:flex-start;gap:12px;margin-bottom:12px}
.backup-svg-wrap{flex-shrink:0;margin-top:2px}
.backup-meta{flex:1;min-width:0}
.backup-meta h3{font-size:14px;font-weight:600;color:#fff;margin-bottom:3px}
.backup-meta .sub{font-size:11.5px;color:var(--text-secondary)}
.backup-path{
  font-family:'Cascadia Code','Consolas',monospace;
  font-size:11px;color:#cbd5e1;line-height:1.4;
  word-break:break-all;margin-top:2px;
}
.backup-btns{display:flex;gap:8px}
.btn-glass{
  flex:1;padding:7px 10px;border-radius:8px;
  background:rgba(255,255,255,0.06);
  border:1px solid rgba(255,255,255,0.12);
  color:#f1f5f9;font-size:12px;font-weight:500;
  cursor:pointer;transition:all 0.18s;
}
.btn-glass:hover{background:rgba(255,255,255,0.12);border-color:rgba(255,255,255,0.2)}
.btn-glass.danger{color:#fca5a5;border-color:rgba(239,68,68,0.25)}
.btn-glass.danger:hover{background:rgba(239,68,68,0.15)}

/* Popup Killer Strip */
.pk-bar{
  display:flex;align-items:center;justify-content:space-between;gap:16px;
  padding:12px 18px;
  background:linear-gradient(135deg, rgba(20,33,46,0.50), rgba(24,29,46,0.58));
  border:1px solid rgba(34,211,238,0.22);border-radius:14px;
  flex-wrap:wrap;
}
.pk-left{display:flex;align-items:center;gap:12px}
.pk-icon{
  width:36px;height:36px;border-radius:10px;
  background:rgba(34,211,238,0.12);border:1px solid rgba(34,211,238,0.25);
  display:grid;place-items:center;color:var(--cyan);flex-shrink:0;
}
.pk-title-row{display:flex;align-items:center;gap:8px}
.pk-title-row h3{font-size:13.5px;font-weight:600;color:#fff}
.pk-tag{
  font-size:10px;font-weight:600;letter-spacing:0.4px;text-transform:uppercase;
  padding:2px 8px;border-radius:999px;
  background:rgba(34,211,238,0.14);color:#67e8f9;border:1px solid rgba(34,211,238,0.28);
}
.pk-sub{font-size:11.5px;color:var(--text-secondary);margin-top:2px}

.pk-right{display:flex;align-items:center;gap:16px}
.pk-counters{display:flex;align-items:center;gap:12px}
.pk-pill{
  display:flex;align-items:center;gap:6px;
  padding:4px 10px;border-radius:8px;
  background:rgba(11,15,25,0.55);border:1px solid var(--border);
  font-size:11px;color:var(--text-secondary);
}
.pk-pill strong{color:#fff;font-family:'Cascadia Code','Consolas',monospace;font-size:12px}

/* Toggle Switch */
.switch{position:relative;display:inline-block;width:44px;height:24px;flex-shrink:0}
.switch input{opacity:0;width:0;height:0}
.slider{
  position:absolute;cursor:pointer;inset:0;
  background:#1e2638;border:1px solid rgba(255,255,255,0.14);
  border-radius:24px;transition:0.25s;
}
.slider:before{
  position:absolute;content:"";height:16px;width:16px;left:3px;bottom:3px;
  background:#94a3b8;border-radius:50%;transition:0.25s;
}
input:checked + .slider{background:rgba(34,211,238,0.25);border-color:var(--cyan)}
input:checked + .slider:before{transform:translateX(20px);background:var(--cyan)}

/* Diagnostic Log */
.log-panel{
  flex:1;min-height:155px;display:flex;flex-direction:column;
  background:linear-gradient(180deg, rgba(22,28,40,0.52), rgba(16,21,31,0.60));
  border:1px solid var(--border);border-radius:14px;
  overflow:hidden;
}
.log-header{
  display:flex;align-items:center;justify-content:space-between;
  padding:10px 16px;border-bottom:1px solid var(--border);
}
.log-title{font-size:14px;font-weight:600;color:#fff;display:flex;align-items:center;gap:8px}
.log-title span{font-size:12.5px;font-weight:400;color:#60a5fa}
.log-tools{display:flex;gap:8px}
.btn-log{
  padding:5px 12px;border-radius:7px;
  background:rgba(255,255,255,0.06);border:1px solid rgba(255,255,255,0.12);
  color:#e2e8f0;font-size:11.5px;font-weight:500;cursor:pointer;
  transition:all 0.15s;
}
.btn-log:hover{background:rgba(255,255,255,0.12)}
.btn-log.copied{color:#a7f3d0;border-color:rgba(52,211,153,0.5);background:rgba(16,185,129,0.13)}
.btn-log:disabled,.update-strip button:disabled{opacity:0.72;cursor:wait}

.log-stream{
  flex:1;padding:10px 16px;overflow-y:auto;
  font-family:'Cascadia Code','Consolas',monospace;font-size:12px;line-height:1.62;
  user-select:text;
}
.log-stream::-webkit-scrollbar{width:8px}
.log-stream::-webkit-scrollbar-track{background:rgba(0,0,0,0.2)}
.log-stream::-webkit-scrollbar-thumb{background:rgba(255,255,255,0.16);border-radius:4px}

.log-row{display:flex;align-items:baseline;gap:8px;white-space:nowrap;animation:log-enter 0.2s ease-out both}
.log-stream.clearing .log-row{animation:log-exit 0.16s ease-in both}
.log-ts{color:#cbd5e1}
.log-sep{color:rgba(255,255,255,0.25)}
.log-lvl{display:inline-block;width:42px;font-weight:700}
.log-lvl.info{color:#38bdf8}
.log-lvl.success{color:#4ade80}
.log-lvl.warn{color:#facc15}
.log-lvl.error{color:#f87171}
.log-lvl.muted{color:#94a3b8}
.log-txt{color:#e2e8f0;white-space:normal;word-break:break-word}

/* Primary Action CTA */
.cta-wrap{display:flex;justify-content:center;padding-top:2px;flex-shrink:0}
.btn-cta{
  min-width:250px;padding:13px 32px;border:0;border-radius:12px;
  background:linear-gradient(90deg, #22d3ee 0%, #3b82f6 48%, #9333ea 100%);
  color:#fff;font-size:15px;font-weight:600;letter-spacing:0.2px;
  display:inline-flex;align-items:center;justify-content:center;gap:10px;
  cursor:pointer;
  box-shadow:0 8px 26px rgba(59,130,246,0.34), inset 0 1px 0 rgba(255,255,255,0.28);
  transition:transform 0.18s, box-shadow 0.18s, filter 0.18s;
}
.btn-cta:hover:not(:disabled){
  transform:translateY(-1px);
  box-shadow:0 12px 32px rgba(59,130,246,0.48), inset 0 1px 0 rgba(255,255,255,0.35);
  filter:brightness(1.05);
}
.btn-cta:disabled{opacity:0.65;cursor:not-allowed;transform:none}

@keyframes spin{to{transform:rotate(360deg)}}
@keyframes log-enter{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:translateY(0)}}
@keyframes log-exit{to{opacity:0;transform:translateX(8px)}}
@keyframes toast-in{from{opacity:0;transform:translate(-50%,10px) scale(0.96)}to{opacity:1;transform:translate(-50%,0) scale(1)}}
.app-toast{position:fixed;z-index:20;left:50%;bottom:18px;max-width:min(460px,calc(100vw - 32px));padding:10px 16px;border:1px solid rgba(255,255,255,0.16);border-radius:11px;color:#f8fafc;background:rgba(12,18,30,0.92);box-shadow:0 10px 35px rgba(0,0,0,0.28);font-size:12.5px;opacity:0;pointer-events:none;transform:translate(-50%,10px) scale(0.96)}
.app-toast.show{opacity:1;transform:translate(-50%,0) scale(1);animation:toast-in 0.2s ease-out}
.spin{animation:spin 1s linear infinite}
</style>
</head>
<body>

<!-- Titlebar (native pywebview resize handles the borders) -->
<div class="titlebar" id="titlebar">
  <div class="titlebar-center pywebview-drag-region">
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
      <path d="M19.5 3.5L13.2 9.8" stroke="#60a5fa" stroke-width="2.2" stroke-linecap="round"/>
      <path d="M10.8 8.6L15.4 13.2L13.8 14.8L9.2 10.2L10.8 8.6Z" fill="#38bdf8"/>
      <path d="M9.2 10.2L13.8 14.8L9.5 20.5L3.5 14.5L9.2 10.2Z" fill="url(#broomGold)"/>
      <path d="M6.2 17.2L8.2 15.2M8.1 19.1L10.3 16.9" stroke="#b45309" stroke-width="1.3" stroke-linecap="round"/>
      <defs>
        <linearGradient id="broomGold" x1="4" y1="11" x2="13" y2="20" gradientUnits="userSpaceOnUse">
          <stop stop-color="#fde047"/>
          <stop offset="1" stop-color="#f59e0b"/>
        </linearGradient>
      </defs>
    </svg>
    <span class="titlebar-title">IDM Cleaner</span>
    <span class="titlebar-ver" id="app-ver">v5.3.0</span>
  </div>
  <div class="win-controls">
    <button class="win-btn" title="Minimize" onclick="pywebview.api.minimize()">
      <svg width="12" height="12" viewBox="0 0 12 12" stroke="currentColor" stroke-width="1.4">
        <line x1="2" y1="6" x2="10" y2="6"/>
      </svg>
    </button>
    <button class="win-btn" title="Toggle fullscreen" onclick="pywebview.api.fullscreen()">
      <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.3">
        <rect x="2.2" y="2.2" width="7.6" height="7.6" rx="1"/>
      </svg>
    </button>
    <button class="win-btn close" title="Close" onclick="pywebview.api.close()">
      <svg width="12" height="12" viewBox="0 0 12 12" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
        <line x1="2.5" y1="2.5" x2="9.5" y2="9.5"/>
        <line x1="9.5" y1="2.5" x2="2.5" y2="9.5"/>
      </svg>
    </button>
  </div>
</div>

<div class="update-strip" id="update-strip" role="status" aria-live="polite">
  <span id="update-message">A new IDM Cleaner version is available.</span>
  <button id="update-button" onclick="installUpdate()">Update &amp; restart</button>
</div>

<!-- Main Workspace -->
<div class="workspace">
  <div class="top-grid">
    <!-- Left Column: Cleanup Targets -->
    <div>
      <h2 class="col-header">Cleanup Targets</h2>
      <div class="targets-stack" id="steps-container"></div>
    </div>

    <!-- Right Column: Cleanup Progress & Backup -->
    <div class="right-stack">
      <div class="progress-panel">
        <h2 class="col-header centered">Cleanup Progress</h2>
        <div class="ring-wrap">
          <svg class="ring-svg" width="146" height="146" viewBox="0 0 146 146">
            <defs>
              <linearGradient id="cyanPurpleGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stop-color="#22d3ee"/>
                <stop offset="50%" stop-color="#3b82f6"/>
                <stop offset="100%" stop-color="#a855f7"/>
              </linearGradient>
            </defs>
            <circle class="ring-bg" cx="73" cy="73" r="62"></circle>
            <circle class="ring-fg" id="progress-circle" cx="73" cy="73" r="62"></circle>
          </svg>
          <div class="ring-value" id="progress-text">0%</div>
        </div>
        <div class="progress-status" id="progress-label">Ready to start</div>
        <div class="progress-eta" id="time-remaining">Time Remaining: --</div>
      </div>

      <div class="backup-panel">
        <div class="backup-top">
          <div class="backup-svg-wrap">
            <svg width="38" height="38" viewBox="0 0 40 40" fill="none">
              <rect x="6" y="4" width="24" height="32" rx="4" fill="#cbd5e1"/>
              <rect x="9" y="7" width="18" height="15" rx="2" fill="#94a3b8"/>
              <circle cx="18" cy="14.5" r="4.5" fill="#475569"/>
              <circle cx="18" cy="14.5" r="1.8" fill="#cbd5e1"/>
              <rect x="9" y="26" width="10" height="2.2" rx="1" fill="#64748b"/>
              <circle cx="29" cy="29" r="7.5" fill="#1e293b"/>
              <path d="M29 24.5V26M29 32V33.5M24.5 29H26M32 29H33.5M25.8 25.8L26.9 26.9M31.1 31.1L32.2 32.2M32.2 25.8L31.1 26.9M26.9 31.1L25.8 32.2" stroke="#94a3b8" stroke-width="1.6" stroke-linecap="round"/>
              <circle cx="29" cy="29" r="2.2" stroke="#cbd5e1" stroke-width="1.4"/>
            </svg>
          </div>
          <div class="backup-meta">
            <h3>Backup &amp; Restore</h3>
            <div class="sub">Backup Folder:</div>
            <div class="backup-path" id="backup-path">C:\Users\...</div>
          </div>
        </div>
        <div class="backup-btns">
          <button class="btn-glass" onclick="changeBackupDir()">Change</button>
          <button class="btn-glass" onclick="restorePrevious()">Restore Previous</button>
          <button class="btn-glass danger" onclick="cleanOldBackups()">Prune</button>
        </div>
      </div>
    </div>
  </div>

  <!-- Background Popup Killer Bar -->
  <div class="pk-bar">
    <div class="pk-left">
      <div class="pk-icon">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
          <path d="M9 12l2 2 4-4"/>
        </svg>
      </div>
      <div>
        <div class="pk-title-row">
          <h3>IDM Popup Killer</h3>
          <span class="pk-tag">Win32 · 13 Languages</span>
        </div>
        <div class="pk-sub">Automatically intercepts and dismisses trial and registration dialogs in the background.</div>
      </div>
    </div>

    <div class="pk-right">
      <div class="pk-counters">
        <div class="pk-pill">Register <strong id="stat-reg">0</strong></div>
        <div class="pk-pill">Nag <strong id="stat-nag">0</strong></div>
        <div class="pk-pill">Expired <strong id="stat-exp">0</strong></div>
        <div class="pk-pill">Closed <strong id="stat-total" style="color:var(--cyan)">0</strong></div>
      </div>
      <label class="switch" title="Enable or disable background Popup Killer">
        <input type="checkbox" id="pk-toggle" onchange="togglePopupKiller(this)">
        <span class="slider"></span>
      </label>
    </div>
  </div>

  <!-- Diagnostic Log -->
  <div class="log-panel">
    <div class="log-header">
      <div class="log-title">Diagnostic Log <span>| Live View</span></div>
      <div class="log-tools">
        <button class="btn-log" id="copy-btn" onclick="copyLog()">Copy Log</button>
        <button class="btn-log" onclick="clearLog()">Clear</button>
      </div>
    </div>
    <div class="log-stream" id="log-body"></div>
  </div>

  <!-- Bottom Primary Button -->
  <div class="cta-wrap">
    <button class="btn-cta" id="run-btn">
      <svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor">
        <path d="M13 2L4 14h7l-1 8 9-12h-7l1-8z"/>
      </svg>
      <span>Start Cleanup</span>
    </button>
  </div>
</div>

<div class="app-toast" id="app-toast" role="status" aria-live="polite"></div>

<script>
const $ = s => document.querySelector(s);
const state = { running: false };
const CIRCUMFERENCE = 389.56; // 2 * PI * 62

/* pywebview's native drag-region handler starts the OS move loop directly,
 * without waiting for an asynchronous Python bridge call. */
$('.titlebar-center').addEventListener('dblclick', () => pywebview.api.maximize());

/* Custom SVG Icons matching mockup (Zero Emojis) */
const STEP_ICONS = {
  config: `
    <svg width="28" height="28" viewBox="0 0 32 32" fill="none">
      <circle cx="15" cy="15" r="10" stroke="#38bdf8" stroke-width="1.8" fill="rgba(56,189,248,0.12)"/>
      <ellipse cx="15" cy="15" rx="4.5" ry="10" stroke="#38bdf8" stroke-width="1.5"/>
      <line x1="5" y1="15" x2="25" y2="15" stroke="#38bdf8" stroke-width="1.5"/>
      <circle cx="23.5" cy="23.5" r="5" fill="#fbbf24" stroke="#161c28" stroke-width="1.5"/>
      <path d="M21.5 23.5L23 25L25.8 22" stroke="#161c28" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>`,
  license: `
    <svg width="28" height="28" viewBox="0 0 32 32" fill="none">
      <path d="M25 6L17.5 13.5" stroke="#60a5fa" stroke-width="2.4" stroke-linecap="round"/>
      <path d="M14.5 12L20 17.5L18 19.5L12.5 14L14.5 12Z" fill="#38bdf8"/>
      <path d="M12.5 14L18 19.5L13 26L6 19L12.5 14Z" fill="#fbbf24"/>
      <path d="M9 22L11.5 19.5M11.5 24.5L14 22" stroke="#b45309" stroke-width="1.5" stroke-linecap="round"/>
    </svg>`,
  appdata: `
    <svg width="28" height="28" viewBox="0 0 32 32" fill="none">
      <path d="M8 5H19L24 10V25C24 26.1 23.1 27 22 27H8C6.9 27 6 26.1 6 25V7C6 5.9 6.9 5 8 5Z" fill="#cbd5e1"/>
      <path d="M19 5V10H24" fill="#94a3b8"/>
      <line x1="10" y1="14" x2="20" y2="14" stroke="#475569" stroke-width="1.8" stroke-linecap="round"/>
      <line x1="10" y1="18" x2="20" y2="18" stroke="#475569" stroke-width="1.8" stroke-linecap="round"/>
      <line x1="10" y1="22" x2="16" y2="22" stroke="#475569" stroke-width="1.8" stroke-linecap="round"/>
      <circle cx="23.5" cy="23.5" r="5" fill="#34d399" stroke="#161c28" stroke-width="1.5"/>
      <path d="M21.5 23.5L23 25L25.8 22" stroke="#064e3b" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>`
};

const CHECK_SVG = `<svg width="10" height="10" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="2.5 6.2 5 8.7 9.5 3.5"/></svg>`;
const BOLT_SVG = `<svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor"><path d="M13 2L4 14h7l-1 8 9-12h-7l1-8z"/></svg>`;
const SPINNER_SVG = `<svg class="spin" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M21 12a9 9 0 1 1-6.219-8.56"/></svg>`;
const DONE_SVG = `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>`;

function updateProgress(percent) {
  const p = Math.max(0, Math.min(100, percent));
  $('#progress-circle').style.strokeDashoffset = CIRCUMFERENCE - (p / 100) * CIRCUMFERENCE;
  $('#progress-text').textContent = p + '%';
}

function logMessage(msg, level='info') {
  const time = new Date().toLocaleTimeString('en-GB', { hour12: false });
  const levelMap = { info: 'INFO', success: 'OK', warn: 'WARN', error: 'ERR', muted: 'RUN' };
  const label = levelMap[level] || level.toUpperCase();
  const row = document.createElement('div');
  row.className = 'log-row';
  row.innerHTML = `<span class="log-ts">[${time}]</span><span class="log-sep">|</span><span class="log-lvl ${level}">${label}</span><span class="log-sep">|</span><span class="log-txt">${msg}</span>`;
  const body = $('#log-body');
  body.appendChild(row);
  body.scrollTop = body.scrollHeight;
}

window.handleEvent = (event, data) => {
  if (event === 'log') logMessage(data.msg, data.level);
  if (event === 'progress') updateProgress(data.value);
  if (event === 'stage') $('#progress-label').textContent = data.name;
  if (event === 'time_remaining') $('#time-remaining').textContent = `Time Remaining: ${data.text}`;
  if (event === 'popup_stats') {
    $('#stat-reg').textContent = data.register || 0;
    $('#stat-nag').textContent = data.nag || 0;
    $('#stat-exp').textContent = data.expired_trial || 0;
    $('#stat-total').textContent = (data.register || 0) + (data.nag || 0) + (data.expired_trial || 0);
  }
  if (event === 'step_state') {
    const el = document.querySelector(`.target-card[data-id="${data.id}"]`);
    if (!el) return;
    const pill = el.querySelector('.status-pill');
    el.classList.remove('running', 'ok', 'fail');
    pill.classList.remove('pending', 'running', 'ok', 'fail');
    if (data.state === 'running') {
      el.classList.add('running');
      pill.classList.add('running');
      pill.textContent = 'Scanning...';
    } else if (data.state === 'ok') {
      el.classList.add('ok');
      pill.classList.add('ok');
      pill.textContent = 'Cleaned';
    } else if (data.state === 'fail') {
      el.classList.add('fail');
      pill.classList.add('fail');
      pill.textContent = 'Failed';
    }
  }
  if (event === 'done') {
    state.running = false;
    const btn = $('#run-btn');
    btn.disabled = false;
    btn.innerHTML = data.ok ? `${DONE_SVG}<span>Cleanup Complete</span>` : `${BOLT_SVG}<span>Retry Cleanup</span>`;
    if (data.ok) $('#progress-label').textContent = 'Finished';
  }
};

async function init() {
  try {
    const info = await pywebview.api.get_info();
    $('#app-ver').textContent = `v${info.version}`;
    $('#backup-path').textContent = info.backup_root;

    const container = $('#steps-container');
    container.innerHTML = '';
    info.steps.forEach(s => {
      const card = document.createElement('div');
      card.className = 'target-card';
      card.dataset.id = s.id;
      card.innerHTML = `
        <div class="corner-check">${CHECK_SVG}</div>
        <div class="target-icon-box">${STEP_ICONS[s.icon] || STEP_ICONS.appdata}</div>
        <div class="target-body">
          <div class="target-title">${s.name}</div>
          <div class="target-desc">${s.desc}</div>
        </div>
        <div class="status-pill">Ready</div>
      `;
      container.appendChild(card);
    });

    logMessage('System ready. Waiting for user action...', 'info');
    pywebview.api.check_for_updates().then(update => {
      if (update.ok && update.available) {
        $('#update-message').textContent = `Version ${update.latest} is available from ${update.repository}.`;
        $('#update-strip').classList.add('visible');
        logMessage(`Update ${update.latest} is available.`, 'success');
      }
    }).catch(() => {});
  } catch (err) {
    logMessage('Failed to initialize: ' + err, 'error');
  }
}

$('#run-btn').addEventListener('click', async () => {
  if (state.running) return;
  state.running = true;
  const btn = $('#run-btn');
  btn.disabled = true;
  btn.innerHTML = `${SPINNER_SVG}<span>Cleaning...</span>`;
  $('#log-body').innerHTML = '';
  updateProgress(0);

  document.querySelectorAll('.target-card').forEach(el => {
    el.classList.remove('running', 'ok', 'fail');
    const pill = el.querySelector('.status-pill');
    pill.className = 'status-pill pending';
    pill.textContent = 'Pending';
  });

  await pywebview.api.start_clean();
});

async function togglePopupKiller(el) {
  if (el.checked) {
    await pywebview.api.start_popup_killer();
    logMessage('Popup Killer active — monitoring dialogs in background.', 'success');
  } else {
    await pywebview.api.stop_popup_killer();
    logMessage('Popup Killer paused.', 'warn');
  }
}

async function changeBackupDir() {
  const res = await pywebview.api.change_backup_dir();
  if (res.ok) $('#backup-path').textContent = res.path;
}

async function restorePrevious() {
  if (state.running) return;
  state.running = true;
  $('#run-btn').disabled = true;
  $('#log-body').innerHTML = '';
  updateProgress(0);
  logMessage('Initializing restore sequence...', 'info');
  await pywebview.api.restore_previous();
}

async function cleanOldBackups() {
  const res = await pywebview.api.clean_old_backups();
  logMessage(res.msg, res.ok ? 'success' : 'error');
}

async function installUpdate() {
  const button = $('#update-button');
  button.disabled = true;
  button.textContent = 'Verifying update…';
  try {
    const result = await pywebview.api.install_update();
    if (!result.ok) throw new Error(result.error || 'Update failed');
    button.textContent = 'Restarting…';
    showToast(`Installing v${result.version}`);
  } catch (err) {
    button.disabled = false;
    button.textContent = 'Retry update';
    showToast(err.message || 'Update failed');
  }
}

let toastTimer = null;
function showToast(message) {
  const toast = $('#app-toast');
  toast.textContent = message;
  toast.classList.remove('show');
  void toast.offsetWidth;
  toast.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove('show'), 1900);
}

async function copyLog() {
  const text = Array.from(document.querySelectorAll('.log-row')).map(el => el.innerText).join('\n');
  const btn = $('#copy-btn');
  const previous = btn.textContent;
  btn.disabled = true;
  try {
    let result = await pywebview.api.copy_text(text);
    if (!result.ok) {
      await navigator.clipboard.writeText(text);
    }
    btn.textContent = 'Copied ✓';
    btn.classList.add('copied');
    showToast(text ? 'Log copied to clipboard' : 'Empty log copied to clipboard');
  } catch (err) {
    btn.textContent = 'Copy failed';
    showToast('Could not copy the log. Check clipboard access.');
  } finally {
    setTimeout(() => {
      btn.textContent = previous;
      btn.classList.remove('copied');
      btn.disabled = false;
    }, 1450);
  }
}

function clearLog() {
  const body = $('#log-body');
  const button = document.querySelector('.log-tools button:last-child');
  body.classList.add('clearing');
  button.disabled = true;
  setTimeout(() => {
    body.innerHTML = '';
    body.classList.remove('clearing');
    logMessage('Diagnostic log cleared.', 'info');
    button.disabled = false;
    showToast('Diagnostic log cleared');
  }, 170);
}

/* Boot gate: pywebview injects window.pywebview.api asynchronously.
 * 'pywebviewready' fires exactly when it's available. */
if (window.pywebview && window.pywebview.api) {
  init();
} else {
  window.addEventListener('pywebviewready', init);
}
</script>
</body>
</html>
"""


# ── Startup Menu & Main Entry ───────────────────────────────────────────
def parse_args():
    parser = argparse.ArgumentParser(description="IDM Cleaner & Popup Killer")
    parser.add_argument("--inspect-popups", action="store_true", help="Print a read-only snapshot of visible IDM windows")
    parser.add_argument("--watch-popups", action="store_true", help="Continuously print visible IDM window details (read-only)")
    parser.add_argument("--check-updates", action="store_true", help="Check the configured GitHub main branch for an update")
    parser.add_argument("--update", action="store_true", help="Download, verify, and install the latest GitHub version")
    parser.add_argument("--no-update", action="store_true", help="Skip the automatic update check when opening the GUI")
    parser.add_argument("--self-test", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--ui", action="store_true", help="Launch the graphical UI directly"
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Run cleanup + popup killer headless",
    )
    parser.add_argument(
        "--clean", action="store_true", help="Run cleanup only headless"
    )
    parser.add_argument(
        "--killer", action="store_true", help="Run popup killer only headless"
    )
    return parser.parse_args()


def startup_menu():
    print("\033[96m" + "=" * 55 + "\033[0m")
    print("\033[1m  IDM Cleaner & Popup Killer\033[0m")
    print("\033[96m" + "=" * 55 + "\033[0m")
    print("  [1] Launch Graphical UI (Glassmorphic)")
    print("  [2] Headless: Run Cleanup + Popup Killer (Combined)")
    print("  [3] Headless: Run Cleanup Only")
    print("  [4] Headless: Run Popup Killer Only (Background)")
    print("  [5] Exit")
    print("\033[96m" + "=" * 55 + "\033[0m")
    while True:
        try:
            choice = input("  Select an option [1-5]: ").strip()
            if choice in ("1", "2", "3", "4", "5"):
                return choice
        except KeyboardInterrupt:
            return "5"


def main() -> None:
    global _WINDOW

    if not is_windows():
        print(f"[!] {APP_NAME} is Windows-only.")
        sys.exit(1)

    args = parse_args()

    if args.self_test:
        print(f"idm-cleaner-self-test-ok {APP_VERSION}")
        return

    if args.inspect_popups or args.watch_popups:
        inspect_windows(watch=args.watch_popups)
        return

    if args.check_updates or args.update:
        api = CleanerApi()
        if args.update:
            result = api.install_update()
            if result["ok"]:
                print(f"Installed IDM Cleaner v{result['version']}; restart the app to use it.")
            else:
                print(f"Update failed: {result.get('error', 'unknown error')}")
                sys.exit(1)
        else:
            result = api.check_for_updates()
            if result["ok"]:
                if result.get("available"):
                    print(f"IDM Cleaner v{result['latest']} is available from {GITHUB_REPOSITORY}.")
                else:
                    print(f"IDM Cleaner v{APP_VERSION} is up to date.")
            else:
                print(f"Update check failed: {result['error']}")
                sys.exit(1)
        return

    if not is_admin():
        print("[*] Requesting administrator privileges...")
        relaunch_as_admin()
        return

    choice = None

    if args.ui:
        choice = "1"
    elif args.all:
        choice = "2"
    elif args.clean:
        choice = "3"
    elif args.killer:
        choice = "4"
    elif sys.stdin is None:
        choice = "1"
    else:
        choice = startup_menu()

    if choice == "5":
        sys.exit(0)

    api = CleanerApi()
    api._auto_update_enabled = not args.no_update

    if choice == "2":
        print(
            "\n\033[1mStarting Headless: Combined Cleanup + Popup Killer\033[0m"
        )
        api._do_clean()
        print("\n\033[92mCleanup Complete. Starting Popup Killer...\033[0m")
        print("\033[90mPress Ctrl+C to stop.\033[0m")
        try:
            api._popup_monitor_loop()
        except KeyboardInterrupt:
            print("\n\033[93mStopping...\033[0m")
        finally:
            api._popup_stop.set()
        return

    elif choice == "3":
        print("\n\033[1mStarting Headless: Cleanup Only\033[0m")
        api._do_clean()
        if sys.stdin is not None:
            input("\nPress Enter to exit...")
        return

    elif choice == "4":
        print("\n\033[1mStarting Headless: Popup Killer Only\033[0m")
        print("\033[90mPress Ctrl+C to stop.\033[0m")
        try:
            api._popup_monitor_loop()
        except KeyboardInterrupt:
            print("\n\033[93mStopping...\033[0m")
        finally:
            api._popup_stop.set()
        return

    # UI Mode
    print("[*] Loading UI components...")
    _bootstrap_pywebview()
    import webview

    window = webview.create_window(
        title=f"{APP_NAME}  ·  v{APP_VERSION}",
        html=HTML,
        js_api=api,
        width=980,
        height=760,
        min_size=(760, 620),
        background_color="#0d111a",
        text_select=True,
        frameless=True,
        easy_drag=False,
        resizable=True,
    )
    _WINDOW = window

    def on_loaded():
        hwnd = _resolve_app_hwnd()
        if hwnd:
            try:
                _apply_glass_effect(hwnd)
            except Exception as exc:
                print(f"[!] Native glass effect unavailable: {exc}")
            try:
                dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
                set_attribute = dwmapi.DwmSetWindowAttribute
                set_attribute.argtypes = [
                    HWND,
                    DWORD,
                    ctypes.c_void_p,
                    DWORD,
                ]
                set_attribute.restype = ctypes.c_long
                value = ctypes.c_int(2)  # DWMSBT_MAINWINDOW on Windows 11
                set_attribute(
                    hwnd,
                    38,
                    ctypes.cast(ctypes.byref(value), ctypes.c_void_p),
                    ctypes.sizeof(value),
                )
            except Exception:
                pass

    try:
        webview.start(on_loaded, debug=False)
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print(f"[!] UI failed to start: {e}")
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()

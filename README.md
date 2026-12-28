<div align="center">

> **SORRY WE MISSED THE HUGE TRIAL EXPIRED POPUP AT FIRST. WAS ON ME FOR RUSHING; I WAS WORKING ON 2 OTHER PROJECTS AT THE SAME TIME! BUT IT IS FIXED NOW! ENJOY!**

<img src="assets/hero-banner.svg" alt="IDM Cleaner & Popup Killer banner" width="100%" />

<br />

[![Platform: Windows](https://img.shields.io/badge/Platform-Windows-0078D6?style=for-the-badge&logo=windows&logoColor=white)](#requirements)
[![Python: 3.8+](https://img.shields.io/badge/Python-3.8%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](#requirements)
[![GUI: pywebview](https://img.shields.io/badge/GUI-pywebview-38bdf8?style=for-the-badge)](#requirements)
[![Version: 5.3.0](https://img.shields.io/badge/Version-5.3.0-9333ea?style=for-the-badge)](#changelog)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge)](LICENSE)

**A Windows utility with acrylic translucency, animated interactions, GitHub update checks, a headless command-line mode, local cleanup tools, backups, and background dialog handling.**

*Single Python entry point · Win32 integration · 13-language registration-label matching · Live diagnostic log*

</div>

---

## Overview

**IDM Cleaner & Popup Killer** is a Windows-only Python utility distributed as a single script: `idm_cleaner.py`.

It provides two main workflows:

- **Cleanup:** stops detected IDM processes, edits two IDM-related registry locations, and removes the `%APPDATA%\IDM` data directory.
- **Popup monitoring:** scans visible IDM windows and dismisses registration prompts plus the custom-drawn expired-trial offer; ordinary IDM windows and unrelated dialogs are ignored.

The application can run in a frameless `pywebview` interface or from a terminal. The GUI includes progress reporting, status cards, diagnostic logs, a popup-monitor toggle, and backup controls.

> [!WARNING]
> **The cleanup workflow force-terminates detected IDM processes using `taskkill /F /T`.** This can interrupt active downloads or other IDM work. Close IDM and finish or pause downloads before running cleanup. The popup-monitor feature is separate from the cleanup workflow.

---

## Key features

- **Acrylic glass UI:** native Windows blur and translucent rendering, a draggable custom title bar, minimize/fullscreen/close buttons, progress ring, and status cards.
- **Headless operation:** run cleanup, popup monitoring, or both without opening the GUI.
- **Cleanup status:** per-step states, progress updates, estimated time remaining, and success/failure logging.
- **Backup controls:** choose a backup folder, restore available backup files, and prune older files.
- **Background popup monitor:** start or stop monitoring from the GUI; the monitor checks every 250 ms and recognizes the custom-drawn, blank-title IDM expired-trial window.
- **GitHub updates:** checks `ynwglobal/idm-popup-killer` on `main` at GUI startup, verifies the Git blob hash, compiles and self-tests updates, keeps a `.bak`, and offers one-click install and restart.
- **Animated log actions:** Copy Log uses the native Windows Unicode clipboard and confirms success; Clear animates log rows out and reports completion.
- **Responsive UI:** short-lived PID caching reduces repeated process queries during the 250 ms popup scan; CSS blur filters are avoided in favor of the native Windows backdrop.
- **13-language label matching:** registration hints and dismiss-button labels cover English, Spanish, Portuguese, Russian, French, German, Arabic, Vietnamese, Simplified Chinese, Traditional Chinese, Turkish, Indonesian, and Persian.
- **Unicode-aware matching:** normalization handles compatibility characters, case folding, Latin diacritics, accelerator markers, bidi controls, and Arabic tatweel.
- **Diagnostic log:** color-coded messages with Copy Log and Clear controls. Log text can be selected.
- **Automatic elevation:** the program requests administrator privileges when it is not already elevated.

---

## Requirements

| Requirement | Details |
|:--|:--|
| Operating system | Windows 10 or Windows 11 |
| Python | Python 3.8 or newer |
| Permissions | Administrator privileges; the script attempts UAC elevation automatically |
| GUI | `pywebview`, installed automatically on first GUI launch if missing |
| Headless modes | Python standard library and Windows system tools |
| Update checks | Internet access to the GitHub API; failure to connect does not block normal launch |

`pywebview` is an additional dependency for the GUI. The project is not completely standard-library-only when launched with the graphical interface.

## Updates

The GUI checks the `main` branch of [ynwglobal/idm-popup-killer](https://github.com/ynwglobal/idm-popup-killer) at startup. When it finds a higher `APP_VERSION`, the UI shows an **Update & restart** action. The update is fetched through GitHub's Contents API, checked against the Git blob SHA, compiled, and run with the built-in `--self-test` before the current script is backed up to `idm_cleaner.py.bak` and replaced. The GUI then restarts on the updated file. A failed check leaves the current app usable.

Command-line update controls:

```powershell
python idm_cleaner.py --check-updates
python idm_cleaner.py --update
python idm_cleaner.py --ui --no-update
```

Publish a new script to the repository's `main` branch and increase `APP_VERSION` to make it available. The updater will not install the same or an older version.

---

## Quick start

Open PowerShell in the folder containing `idm_cleaner.py` and run:

```powershell
python idm_cleaner.py
```

The interactive startup menu offers these choices:

```text
=======================================================
  IDM Cleaner & Popup Killer
=======================================================
  [1] Launch Graphical UI (Glassmorphic)
  [2] Headless: Run Cleanup + Popup Killer (Combined)
  [3] Headless: Run Cleanup Only
  [4] Headless: Run Popup Killer Only (Background)
  [5] Exit
=======================================================
  Select an option [1-5]:
```

### Launch directly with a command-line option

```powershell
python idm_cleaner.py --ui       # Launch the GUI
python idm_cleaner.py --all      # Cleanup, then monitor dialogs
python idm_cleaner.py --clean    # Run cleanup only
python idm_cleaner.py --killer   # Monitor dialogs only
```

To launch the GUI without showing a console, use:

```powershell
pythonw idm_cleaner.py
```

When standard input is unavailable, the script selects the GUI automatically.

---

## Command-line reference

```text
usage: idm_cleaner.py [-h] [--ui] [--all] [--clean] [--killer]
                      [--inspect-popups] [--watch-popups] [--check-updates]
                      [--update] [--no-update]
```

| Option | Behavior |
|:--|:--|
| No option | Show the startup menu; select the GUI automatically when standard input is unavailable |
| `--ui` | Launch the graphical interface directly |
| `--all` | Run cleanup, then keep the popup monitor running until interrupted |
| `--clean` | Run cleanup only |
| `--killer` | Run the popup monitor only until interrupted |
| `--inspect-popups` | Print a read-only snapshot of visible IDM windows and their accessible control text |
| `--watch-popups` | Continuously print visible IDM window details for popup debugging |
| `--check-updates` | Check GitHub for a higher version without installing it |
| `--update` | Fetch, verify, self-test, and install a higher version; restart the GUI manually afterward |
| `--no-update` | Skip the GUI startup update check |
| `-h`, `--help` | Show command-line help and exit |

Cleanup and popup-monitor modes request administrator privileges. Read-only popup inspection does not. In headless monitoring modes, press **Ctrl+C** to stop the monitor.

---

## Cleanup workflow

The cleanup routine performs these operations:

1. Checks for a set of known IDM processes and force-terminates detected processes before proceeding.
2. Processes two IDM-related registry locations.
3. Creates a ZIP archive attempt for `%APPDATA%\IDM`, then removes that directory. If normal removal receives a permission error, it attempts a `rmdir` fallback.
4. Reports each step's result in the GUI or terminal log.

The process names checked by the current script are:

```text
IDMan.exe
IDMIntegrator64.exe
IDMIntegrator.exe
IDMGrHlp.exe
IEMonitor.exe
IDMShellExt.exe
IDMHelper.exe
```

> [!IMPORTANT]
> Cleanup is destructive. It changes registry values and removes the local IDM AppData directory. It also force-stops the listed IDM processes. Review the script and make sure you have any needed backups before running it.

---

## Popup monitor

The popup monitor runs independently from the cleanup routine. In the GUI, use the Popup Killer switch to start or stop it. In headless mode, `--killer` runs the monitor until Ctrl+C.

### Detection and classification

The monitor scans visible, non-minimized top-level windows from the exact IDM process allowlist. It reads native titles and child-control text when available. The trial-expired offer is custom drawn and exposes neither, so the monitor also recognizes the observed large, blank `IDMan.exe` `#32770` window shape.

| Category | General behavior |
|:--|:--|
| `register` | Registration-related text is detected; the window can receive the more forceful close sequence |
| `nag` | Reserved classification for older IDM builds; ordinary owned dialogs are left alone |
| `expired_trial` | Expired-trial wording or the specific blank custom-drawn IDM dialog; the close sequence is used |
| `main` | The main IDM window is excluded from popup classification |

Only exact IDM process names are eligible. The blank-window exception also requires `IDMan.exe`, class `#32770`, no accessible text, and a large window size. Ordinary IDM main and download windows with titles or controls are not matched by that exception. The read-only inspector prints the process, class, title, owner, bounds, and child text. Use `python idm_cleaner.py --watch-popups` to watch for a popup as it appears. The popup monitor checks every 250 ms and logs each candidate before closing it.

### Dismissal behavior

The monitor first attempts to interact with visible close controls and matching buttons. For categories marked for aggressive handling, it may continue through additional Win32 close messages and keyboard-close events. Some operations use asynchronous `PostMessageW`; others use synchronous, time-limited `SendMessageTimeoutW` calls.

Button matching uses normalized whole-label comparisons rather than arbitrary substring matches. This helps avoid treating a short label such as `No` as a match for `Not now`.

### Language coverage

The built-in registration hints and primary dismiss labels cover these 13 language variants:

| Code | Registration examples | Dismiss-label examples |
|:--|:--|:--|
| `en` | register, unregistered, trial, serial | Remind me later, Not now, No thanks |
| `es` | registrar, no registrada, licencia | Recordar más tarde, Ahora no, Cancelar |
| `pt` | registrar, não registrada, licença | Lembrar mais tarde, Agora não, Fechar |
| `ru` | регистрац, незарегистрир, лиценз | Напомнить позже, Отмена, Нет |
| `fr` | enregistrer, non enregistré, licence | Rappeler plus tard, Annuler, Fermer |
| `de` | registrier, unregistriert, Testversion | Später erinnern, Abbrechen, Schließen |
| `ar` | تسجيل, غير مسجل, ترخيص | ذكرني لاحقا, إلغاء, إغلاق |
| `vi` | đăng ký, chưa đăng ký, giấy phép | Nhắc tôi sau, Hủy, Đóng |
| `zh-Hans` | 注册, 未注册, 试用 | 稍后提醒, 取消, 关闭 |
| `zh-Hant` | 註冊, 未註冊, 試用 | 稍後提醒, 取消, 關閉 |
| `tr` | kayıt ol, lisanssız, deneme | Daha sonra hatırlat, İptal, Kapat |
| `id` | belum terdaftar, beli sekarang | Ingatkan saya nanti, Batal, Tutup |
| `fa` | ثبت نام, خرید, مجوز | بعدا یادآوری کن, لغو, بستن |

The expired-trial phrase list is a separate list in the source and should not be confused with the 13-language registration/dismiss-label tables.

---

## Backup and restore

The default backup directory is:

```text
%USERPROFILE%\IDM_Cleaner_Backups
```

The current implementation uses:

| File type | Purpose |
|:--|:--|
| `.reg` | Export attempts for the registry locations handled by cleanup |
| `.zip` | Archive attempt for the `%APPDATA%\IDM` directory |

The GUI provides these backup actions:

| Control | Behavior |
|:--|:--|
| **Change** | Opens a folder picker and changes the backup directory for the current run |
| **Restore Previous** | Imports available `.reg` files and extracts the most recently named `.zip` archive |
| **Prune** | Keeps the three newest backup files by modification time and attempts to delete older files |

> [!CAUTION]
> Backup creation is **best-effort** in the current code. The cleanup routine does not verify that a registry export succeeded before continuing, and it logs an AppData archive error but still proceeds with directory removal. Retention is three individual files, not three complete point-in-time snapshots. The restore routine also does not validate every `reg import` return code before reporting completion. Check the backup directory and verify restored data rather than treating the success message as proof that every operation succeeded.

---

## GUI at a glance

- **Draggable title bar:** uses pywebview's native drag-region support, leaving the window buttons clickable.
- **Glass appearance:** uses Windows acrylic blur and layered translucency behind the UI.
- **Cleanup target cards:** per-step Ready, Running, Success, and Failed states.
- **Progress display:** progress ring, current stage, and estimated time remaining.
- **Popup monitor strip:** enable/disable switch and live category counters.
- **Backup panel:** displays the active backup folder and provides Change, Restore Previous, and Prune actions.
- **Diagnostic log:** color-coded live messages with Copy Log and Clear actions.
- **Vector artwork:** the interface uses inline SVG icons rather than emoji glyphs.

---

## Troubleshooting

| Symptom | What to check |
|:--|:--|
| The app requests administrator privileges and then exits | Check whether the UAC prompt was declined. Re-run and approve elevation if appropriate. |
| The GUI does not open | Confirm that `pywebview` installed successfully. You can install it manually with `python -m pip install --user pywebview`. |
| The popup monitor does not react | Confirm the popup is owned by a listed IDM process. For the custom-drawn expired-trial offer, run `python idm_cleaner.py --watch-popups` and check the process, class, and bounds in its output. |
| The glass effect is unavailable | Windows may reject acrylic composition on some display drivers or remote sessions; the UI keeps its translucent styling. |
| AppData removal reports access denied | Close IDM and related helper applications, then retry. Another process may still have a file open. |
| A restore appears incomplete | Inspect the `.reg` import results and ZIP extraction manually; the current restore routine does not validate every subprocess result. |

---

## Changelog

### v5.3.0

- Added startup GitHub update checks, one-click GUI updates, SHA-verified downloads, candidate self-tests, and a local backup.
- Added animated Copy Log and Clear Log feedback with native Unicode clipboard support.
- Reduced popup-scan process lookup work with a short-lived PID cache and immediate close attempt.
- Applied native Windows acrylic translucency and pywebview's native draggable title region.

### v5.2.0

- Recognized IDM's large custom-drawn expired-trial popup when its native title and child text are blank.
- Limited popup actions to trial/registration matches and that specific blank IDM window shape; unrelated IDM dialogs are left alone.
- Added read-only popup inspection and watch commands.
- Replaced delayed Python-bridge dragging with pywebview's native draggable title region.
- Added Windows acrylic blur and layered translucency.

### v5.1.1

- Fixed initialization so the frontend waits for `pywebviewready` before calling `pywebview.api`.
- Removed conflicting manual resize handlers; native frameless-window resizing is used.
- Restored double-click-to-maximize behavior.
- Tightened main-window handle resolution to skip console hosts, owned windows, and undersized windows.
- Ensured headless Ctrl+C cleanup signals the popup worker in a `finally` block.
- Enabled text selection in the diagnostic log so messages can be selected and copied.

---

## Disclaimer and license

This project is a Windows automation utility. It does not patch IDM binaries or inject DLLs. It does modify IDM-related registry data, remove the local IDM AppData directory, and force-stop IDM processes during cleanup. Review those effects before use. This utility does not provide an IDM license or authorize use of paid features; use IDM in accordance with its license terms.

Released under the [MIT License](LICENSE).

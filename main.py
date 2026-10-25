import os
import sys

# 1. FORÇA O PYTHON INTEIRO A USAR UTF-8 (Antes de qualquer outro import)
os.environ["PYTHONIOENCODING"] = "utf-8"

import subprocess
import platform

# 2. FORÇA O TERMINAL DO WINDOWS
if sys.platform.startswith('win'):
    os.system('chcp 65001 > nul')
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.SetConsoleOutputCP(65001)
        kernel32.SetConsoleCP(65001)
    except Exception:
        pass
    
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8')


APP_NAME = "FastFile"
APP_VERSION = "1.1.0"

if sys.version_info < (3, 8):
    print(f"[{APP_NAME}] ERROR: Python 3.8+ required. Current: {sys.version}")
    sys.exit(1)

REQUIRED = {
    "cryptography": "cryptography>=41.0",
    "colorama": "colorama>=0.4",
    "zeroconf": "zeroconf>=0.60",
    "stem": "stem>=1.8",
    "socks": "PySocks>=1.7",
    "pyzipper": "pyzipper>=0.3",
    "qrcode": "qrcode>=7.4",
}

OPTIONAL = {
    "netifaces": "netifaces>=0.11",
    "ifaddr": "ifaddr>=0.1",
}

_W = 54


def _box(lines, color="\033[96m", rst="\033[0m"):
    print(color + "╔" + "═" * _W + "╗" + rst)
    for line in lines:
        pad = _W - len(line)
        print(color + "║ " + rst + line + " " * max(0, pad - 1) + color + "║" + rst)
    print(color + "╚" + "═" * _W + "╝" + rst)


def _try_import(module):
    try:
        __import__(module)
        return True
    except ImportError:
        return False


def _pip_install(package):
    base_cmd = [
        sys.executable,
        "-m",
        "pip",
        "install",
        package,
        "--disable-pip-version-check",
    ]

    # Attempt 1: normal
    r = subprocess.run(base_cmd, capture_output=False)
    if r.returncode == 0:
        return True

    # Attempt 2: --user
    r = subprocess.run(base_cmd + ["--user"], capture_output=False)
    if r.returncode == 0:
        return True

    # Attempt 3: --break-system-packages (Debian/Ubuntu with PEP 668)
    r = subprocess.run(base_cmd + ["--break-system-packages"], capture_output=False)
    if r.returncode == 0:
        return True

    # Attempt 4: --user + --break-system-packages
    r = subprocess.run(
        base_cmd + ["--user", "--break-system-packages"], capture_output=False
    )
    return r.returncode == 0


def _install_optional_deps():
    for mod, pkg in OPTIONAL.items():
        if not _try_import(mod):
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pip",
                    "install",
                    pkg,
                    "--quiet",
                    "--disable-pip-version-check",
                ],
                capture_output=True,
            )


def _print_dependency_banner():
    os.system("cls" if platform.system() == "Windows" else "clear")
    _box(
        [
            f"{APP_NAME} v{APP_VERSION}  —  Installing dependencies",
            "",
            "This only runs on the FIRST launch.",
            "Next startups will be instant.",
            "",
            f"Platform : {platform.system()} {platform.release()}",
            f"Python   : {sys.version.split()[0]}",
        ]
    )
    print()


def _install_missing_packages(missing: dict) -> list:
    failed = []
    for i, package in enumerate(missing.values(), 1):
        print(f"  [{i}/{len(missing)}]  Installing  \033[93m{package}\033[0m ...")
        print("  " + "─" * 50)
        success = _pip_install(package)
        print("  " + "─" * 50)
        if success:
            print(f"  \033[92m✔  {package} installed!\033[0m\n")
        else:
            print(f"  \033[91m✘  Failed to install {package}\033[0m")
            print(f"     Install manually:  pip install {package}\n")
            failed.append(package)
    return failed


def _finish_dependency_install(failed: list):
    if failed:
        print("\033[91m" + "─" * 56 + "\033[0m")
        print("\033[91mSOME DEPENDENCIES FAILED:\033[0m")
        for package in failed:
            print(f"  pip install {package}")
        print("\033[91m" + "─" * 56 + "\033[0m")
        input("\nPress Enter to try starting anyway...")
        return

    _box(
        [
            "✔  All dependencies installed!",
            "",
            "Press Enter to start FastFile...",
        ],
        color="\033[92m",
    )
    input()


def ensure_dependencies():
    if getattr(sys, 'frozen', False):
        return

    missing = {mod: pkg for mod, pkg in REQUIRED.items() if not _try_import(mod)}
    if not missing:
        print(f"\033[92m[{APP_NAME}] All dependencies OK — starting...\033[0m\n")
        _install_optional_deps()
        return

    _print_dependency_banner()
    _finish_dependency_install(_install_missing_packages(missing))
    _install_optional_deps()


def _choose_language_if_needed():
    from core.settings import get_setting, set_setting

    lang = get_setting("language", None)
    if lang:
        return

    os.system("cls" if platform.system() == "Windows" else "clear")
    print("\n  Select your language / Escolha seu idioma / Elige tu idioma / Выберите язык")
    print("  [1] English")
    print("  [2] Português (Brasil)")
    print("  [3] Español")
    print("  [4] Русский\n")
    try:
        ch = input("  Option: ").strip()
    except Exception:
        ch = "1"

    languages = {"2": "pt", "3": "es", "4": "ru"}
    set_setting("language", languages.get(ch, "en"))


def main():
    ensure_dependencies()

    _choose_language_if_needed()
    from core.i18n import init_i18n, t
    init_i18n()

    from core.node import P2PNode
    from ui.menu import (
        main_menu,
        cls,
        screen_start,
        screen_peers,
        screen_add_peer,
        screen_send,
        screen_profile,
        screen_destruct,
        screen_security,
        err,
        warn,
        C,
    )
    node = P2PNode()
    actions = {
        "1": lambda: screen_start(node),
        "2": lambda: screen_peers(node),
        "3": lambda: screen_add_peer(node),
        "4": lambda: screen_send(node),
        "5": _start_mobile_web,
        "6": lambda: screen_profile(node),
        "7": lambda: screen_security(node),
        "8": lambda: _shutdown_and_exit(node, cls, C, t),
        "9": lambda: screen_destruct(node),
    }

    _run_main_loop(node, actions, main_menu, cls, C, t, warn, err)

def _run_main_loop(node, actions, main_menu, cls, colors, t, warn, err):
    while True:
        try:
            if _handle_menu_choice(node, actions, main_menu, t, warn):
                break
        except KeyboardInterrupt:
            _handle_interrupt(node, cls, colors, t)
            break
        except Exception as e:
            _handle_error(e, t, err)

def _handle_menu_choice(node, actions, main_menu, t, warn):
    peer_count = node.registry.count() if node.registry else 0
    alias = node.alias if node._started else "-"
    tor_active = node.is_tor_active()
    choice = main_menu(node._started, peer_count, alias, tor_active)

    action = actions.get(choice)
    if action:
        action()
    else:
        warn(t('invalid_option'))
        import time as _t
        _t.sleep(1)

    return choice == "8"

def _handle_interrupt(node, cls, colors, t):
    cls()
    print(f"\n  {colors['Y']}{t('interrupted')}{colors['RST']}")
    from core.local_web import stop_web_server, is_running
    if is_running(): stop_web_server()
    node.shutdown()

def _handle_error(e, t, err):
    err(f"{t('unexpected_error')}: {e}")
    import traceback
    traceback.print_exc()
    input(f"  {t('press_enter')}")


def _start_mobile_web():
    from ui.menu import _start_web_server_screen
    _start_web_server_screen()


def _shutdown_and_exit(node, cls, colors, translate):
    cls()
    print(f"\n  {colors['G']}{translate('shutting_down')}{colors['RST']}")
    from core.local_web import stop_web_server, is_running
    if is_running():
        stop_web_server()
    node.shutdown()
    print(f"  {colors['G']}{translate('goodbye')}{colors['RST']}\n")


if __name__ == "__main__":
    main()

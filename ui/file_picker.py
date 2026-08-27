import os
import sys
import platform
from pathlib import Path
from typing import List, Optional
from core.i18n import t


def _tkinter_available() -> bool:
    try:
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        root.destroy()
        return True
    except Exception:
        return False



def _pick_single_gui(initial_dir: str = None) -> Optional[str]:
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)   

    path = filedialog.askopenfilename(
        title=f"FastFile — {t('select_file_send')}",
        initialdir=initial_dir or str(Path.home()),
        filetypes=[
            (t('all_files'), "*.*"),
            (t('images'), "*.jpg *.jpeg *.png *.gif *.webp *.bmp *.svg"),
            (t('documents'), "*.pdf *.docx *.xlsx *.pptx *.txt *.odt"),
            (t('code'), "*.py *.js *.ts *.html *.css *.c *.cpp *.rs *.go"),
            (t('archives'), "*.zip *.tar.gz *.7z *.rar"),
            (t('audio'), "*.mp3 *.wav *.flac *.ogg *.aac"),
        ],
    )
    root.destroy()
    return path if path else None


def _pick_multiple_gui(initial_dir: str = None) -> List[str]:
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)

    paths = filedialog.askopenfilenames(
        title=f"FastFile — {t('select_files_multi')}",
        initialdir=initial_dir or str(Path.home()),
        filetypes=[
            (t('all_files'), "*.*"),
            (t('images'), "*.jpg *.jpeg *.png *.gif *.webp *.bmp *.svg"),
            (t('documents'), "*.pdf *.docx *.xlsx *.pptx *.txt *.odt"),
            (t('code'), "*.py *.js *.ts *.html *.css *.c *.cpp *.rs *.go"),
            (t('archives'), "*.zip *.tar.gz *.7z *.rar"),
            (t('audio'), "*.mp3 *.wav *.flac *.ogg *.aac"),
        ],
    )
    root.destroy()
    return list(paths) if paths else []


try:
    from colorama import Fore, Style
    _C = {
        'DIR':  Fore.CYAN  + Style.BRIGHT,
        'FILE': Fore.WHITE,
        'SEL':  Fore.GREEN + Style.BRIGHT,
        'NUM':  Fore.BLUE  + Style.BRIGHT,
        'WARN': Fore.YELLOW,
        'ERR':  Fore.RED,
        'DIM':  Style.DIM,
        'RST':  Style.RESET_ALL,
    }
except ImportError:
    _C = dict.fromkeys(('DIR', 'FILE', 'SEL', 'NUM', 'WARN', 'ERR', 'DIM', 'RST'), '')


def _list_dir(path: Path) -> tuple:
    """
    Lista o conteúdo de um diretório.
    Retorna (dirs, files) ordenados alfabeticamente.
    """
    dirs, files = [], []
    try:
        for item in sorted(path.iterdir(), key=lambda x: (x.is_file(), x.name.lower())):
            if item.name.startswith('.'):
                continue   # ocultar arquivos ocultos por padrão
            if item.is_dir():
                dirs.append(item)
            elif item.is_file():
                files.append(item)
    except PermissionError:
        pass
    return dirs, files


def _fmt_size(n: int) -> str:
    if n >= 1024**3:
        return f"{n/1024**3:.1f}G"
    if n >= 1024**2:
        return f"{n/1024**2:.1f}M"
    if n >= 1024:
        return f"{n/1024:.1f}K"
    return f"{n}B"


def _format_selected_names(sel_names: List[str]) -> str:
    if not sel_names:
        return ""
    suffix = "..." if len(sel_names) > 3 else ""
    return f"  {_C['DIM']}{', '.join(sel_names[:3])}{suffix}{_C['RST']}"

def _render_browser(current: Path, selected: List[Path], multi: bool) -> List[tuple]:
    os.system('cls' if platform.system() == 'Windows' else 'clear')
    dirs, files = _list_dir(current)

    print(f"\n{_C['DIR']}  ??  {current}{_C['RST']}")
    print(_C['DIM'] + "  " + "-" * 56 + _C['RST'])

    items = []  

    if current.parent != current:
        print(f"  {_C['NUM']}  0{_C['RST']}  {_C['DIR']}..  {t('folder_up')}{_C['RST']}")

    for d in dirs:
        idx = len(items)
        items.append(('dir', d))
        print(f"  {_C['NUM']}{idx+1:>3}{_C['RST']}  {_C['DIR']}?? {d.name}/{_C['RST']}")

    for f in files:
        idx = len(items)
        items.append(('file', f))
        size_s = _fmt_size(f.stat().st_size)
        mark = f"  {_C['SEL']}?{_C['RST']}" if f in selected else "   "
        print(f"  {_C['NUM']}{idx+1:>3}{_C['RST']}{mark}  {f.name}  "
              f"{_C['DIM']}({size_s}){_C['RST']}")

    print(_C['DIM'] + "  " + "-" * 56 + _C['RST'])

    if multi:
        sel_names = [f.name for f in selected]
        print(f"\n  {t('selected_count')}: {_C['SEL']}{len(selected)}{_C['RST']}" + _format_selected_names(sel_names))
        print(f"\n  {_C['DIM']}{t('nav_multi_help')}{_C['RST']}")
    else:
        print(f"\n  {_C['DIM']}{t('nav_single_help')}{_C['RST']}")

    return items

def _handle_direct_path(choice: str, current: Path, selected: List[Path], multi: bool) -> tuple:
    direct = Path(choice.strip('\"').strip("'"))
    if direct.is_file():
        if multi:
            if direct not in selected:
                selected.append(direct)
            return 'continue', current
        else:
            return 'return', [str(direct)]
    elif direct.is_dir():
        return 'continue', direct
    else:
        print(f"  {_C['ERR']}{t('path_not_found')}{_C['RST']}")
        input(f"  {t('enter_to_continue')}")
        return 'continue', current

def _handle_index_choice(choice: str, items: List[tuple], current: Path, selected: List[Path], multi: bool) -> tuple:
    try:
        idx = int(choice) - 1
    except ValueError:
        return 'continue', current

    if idx < 0 or idx >= len(items):
        return 'continue', current

    kind, item = items[idx]

    if kind == 'dir':
        return 'continue', item
    if kind == 'file':
        if multi:
            if item in selected:
                selected.remove(item)
            else:
                selected.append(item)
            return 'continue', current
        return 'return', [str(item)]
    return 'continue', current

def _process_browser_choice(choice: str, current: Path, selected: List[Path], items: List[tuple], multi: bool) -> tuple:
    if choice == 'q':
        return 'return', []

    if choice == '':
        if multi and selected:
            return 'return', [str(p) for p in selected]
        return 'continue', current

    if choice == '0':
        if current.parent != current:
            return 'continue', current.parent
        return 'continue', current

    if os.sep in choice or (platform.system() == 'Windows' and ':' in choice):
        return _handle_direct_path(choice, current, selected, multi)

    return _handle_index_choice(choice, items, current, selected, multi)

def _browse_terminal(start_dir: Path = None,
                     multi: bool = False) -> List[str]:
    current = start_dir or Path.home()
    selected: List[Path] = []

    while True:
        items = _render_browser(current, selected, multi)
        try:
            choice = input(f"\n  {t('choose')}: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return []

        action, result = _process_browser_choice(choice, current, selected, items, multi)
        if action == 'return':
            return result
        elif action == 'continue':
            current = result

_gui_available: Optional[bool] = None


def _check_gui() -> bool:
    global _gui_available
    if _gui_available is None:
        _gui_available = _tkinter_available()
    return _gui_available


def pick_file(start_dir: str = None) -> Optional[str]:
    if _check_gui():
        return _pick_single_gui(start_dir)
    else:
        results = _browse_terminal(
            Path(start_dir) if start_dir else None,
            multi=False
        )
        return results[0] if results else None


def pick_files(start_dir: str = None) -> List[str]:
    if _check_gui():
        return _pick_multiple_gui(start_dir)
    else:
        return _browse_terminal(
            Path(start_dir) if start_dir else None,
            multi=True
        )


def gui_mode_label() -> str:
    if _check_gui():
        return t('gui_native_window')
    else:
        return t('gui_terminal_browser')

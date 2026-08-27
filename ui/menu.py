import os, sys, time, platform
from pathlib import Path
from core.i18n import t

try:
    from colorama import init as _ci, Fore, Style
    _ci(autoreset=True)
    C = {'H': Fore.CYAN+Style.BRIGHT, 'G': Fore.GREEN+Style.BRIGHT,
         'Y': Fore.YELLOW, 'R': Fore.RED+Style.BRIGHT,
         'B': Fore.BLUE+Style.BRIGHT, 'M': Fore.MAGENTA,
         'W': Style.BRIGHT, 'DIM': Style.DIM, 'RST': Style.RESET_ALL}
except ImportError:
    C = dict.fromkeys(('H','G','Y','R','B','M','W','DIM','RST'), '')

FASTFILE_MOBILE_TITLE = "FastFile Mobile"
NO_ZEROTIER_NETWORK_MSG = "Nenhuma rede ZeroTier foi configurada pelo FastFile."

# ── Helpers ───────────────────────────────────────────────────────────────────

def cls():
    os.system('cls' if platform.system() == 'Windows' else 'clear')

def pause(msg=None):
    if msg is None:
        msg = f"  {t('press_enter')}"
    input(f"\n{C['Y']}{msg}{C['RST']}")

def prompt(msg, default=""):
    suffix = f" [{default}]" if default else ""
    try:
        v = input(f"{C['Y']}  {msg}{suffix}: {C['RST']}").strip()
    except (EOFError, KeyboardInterrupt):
        return default
    return v if v else default

def confirm(msg):
    return prompt(f"{msg} (y/N)").lower() in ('y','yes')

def hr(ch="─", w=60):    return C['DIM'] + ch*w + C['RST']
def ok(t):    print(f"  {C['G']}✔  {t}{C['RST']}")
def warn(t):  print(f"  {C['Y']}⚠  {t}{C['RST']}")
def err(t):   print(f"  {C['R']}✘  {t}{C['RST']}")
def info(t):  print(f"  {C['M']}•  {t}{C['RST']}")
def bullet(t):print(f"       {C['DIM']}{t}{C['RST']}")

def title(text):
    pad  = max(0,(58-len(text))//2)
    rpad = 58-pad-len(text)
    return (f"\n{C['H']}╔{'═'*58}╗\n"
            f"║{' '*pad}{text}{' '*rpad}║\n"
            f"╚{'═'*58}╝{C['RST']}\n")

def section(t):
    print(f"\n{C['B']}  ┌─ {t} {C['RST']}")

# ── Banner ────────────────────────────────────────────────────────────────────

VERSION = "1.0.5"
BANNER = r"""
  ███████╗ █████╗ ███████╗████████╗███████╗██╗██╗     ███████╗
  ██╔════╝██╔══██╗██╔════╝╚══██╔══╝██╔════╝██║██║     ██╔════╝
  █████╗  ███████║███████╗   ██║   █████╗  ██║██║     █████╗
  ██╔══╝  ██╔══██║╚════██║   ██║   ██╔══╝  ██║██║     ██╔══╝
  ██║     ██║  ██║███████║   ██║   ██║     ██║███████╗███████╗
  ╚═╝     ╚═╝  ╚═╝╚══════╝   ╚═╝   ╚═╝     ╚═╝╚══════╝╚══════╝
"""

def show_banner(tor_active=False):
    cls()
    print(C['H'] + BANNER + C['RST'])
    print(f"  {C['DIM']}FastFile v{VERSION}  •  TLS 1.3 + AES-256-GCM + zlib  •  Secure P2P{C['RST']}")
    if tor_active:
        print(f"  {C['G']}● TOR ACTIVE{C['RST']}  "
              f"{C['DIM']}— real IP hidden via onion routing{C['RST']}")
    else:
        print(f"  {C['Y']}⚠ TOR OFF{C['RST']}  "
              f"{C['DIM']}— your IP is visible to peers "
              f"(encrypted by TLS, but not fully hidden){C['RST']}")
    print()

# ── Main menu ─────────────────────────────────────────────────────────────────

def main_menu(node_started, peer_count, alias, tor_active=False):
    show_banner(tor_active)
    status_text = t('status_online') if node_started else t('status_offline')
    status_color = C['G'] if node_started else C['Y']
    status = (
        f"{status_color}{status_text}{C['RST']}  {t('alias')}={C['W']}{alias}{C['RST']}  {t('peers')}={C['W']}{peer_count}{C['RST']}"
        if node_started else f"{status_color}{status_text}{C['RST']}"
    )
    print(f"  {t('status')}: {status}\n")
    print(hr())
    print(f"  {C['B']}[1]{C['RST']}  🚀  {t('menu_start')}")
    print(f"  {C['B']}[2]{C['RST']}  👥  {t('menu_peers')}")
    print(f"  {C['B']}[3]{C['RST']}  🔗  {t('menu_pair')}")
    print(f"  {C['B']}[4]{C['RST']}  📤  {t('menu_transfer')}")
    print(f"  {C['M']}[5]{C['RST']}  📱  {t('menu_mobile')}")
    print(f"  {C['B']}[6]{C['RST']}  ⚙️   {t('menu_settings')}")
    print(f"  {C['B']}[7]{C['RST']}  🔒  {t('menu_security')}")
    print(f"  {C['DIM']}[8]{C['RST']}  🚪  {t('menu_exit')}")
    print(f"  {C['R']}[9]{C['RST']} 💣  {t('menu_destruct')}")
    print(hr())
    return prompt(t('option'))

# ── [1] Start + Tor ───────────────────────────────────────────────────────────

def screen_start(node):
    cls()
    print(title(t("start_title")))

    if node._started:
        if node.is_tor_active():
            section(t("start_tor_active_hdr"))
            info(t("start_tor_active_info"))
            print()
            if confirm(t("start_tor_deactivate_q")):
                node.stop_tor()
                ok(t("start_tor_deactivated"))
                warn(t("start_tor_ip_visible_now"))
            else:
                ok(t("start_tor_stays_active"))
        else:
            section(t("start_tor_off_hdr"))
            print(f"  {C['Y']}⚠  {t('start_ip_visible')}{C['RST']}")
            print(f"  {C['Y']}⚠  {t('start_tls_not_anon')}{C['RST']}")
            print(f"  {C['DIM']}   {t('start_ip_risk')}{C['RST']}")
            print()
            warn(t("start_tor_latency"))
            warn(t("start_tor_slower"))
            print()
            if confirm(t("start_tor_enable_now_q")):
                _run_tor_activation(node)
            else:
                info(t("start_tor_stays_off"))
        pause()
        return True

    section(t("start_tor_intro_hdr"))
    print(f"  {C['DIM']}{t('start_tor_intro_1')}{C['RST']}")
    print(f"  {C['DIM']}{t('start_tor_intro_2')}{C['RST']}")
    print()
    print(f"  {C['Y']}⚠  {t('start_tor_warn_hdr')}{C['RST']}")
    print(f"  {C['Y']}   → {t('start_tor_warn_1')}{C['RST']}")
    print(f"  {C['Y']}   → {t('start_tor_warn_2')}{C['RST']}")
    print()
    warn(t("start_tor_latency"))
    warn(t("start_tor_slower_rec"))
    print()

    enable_tor = confirm(t("start_tor_enable_strong_q"))
    print()
    print(f"  {C['M']}{t('start_starting_services')}{C['RST']}\n")

    result = node.start(enable_tor=False)
    if result['status'] == 'error':
        err(result['msg']); pause(); return False

    print()
    ok(t("start_node_started"))
    print()
    section(t("start_identity_hdr"))
    info(f"{t('start_label_node_id')} : {C['W']}{result['node_id']}{C['RST']}")
    info(f"{t('start_label_alias')} : {C['W']}{result['alias']}{C['RST']}")
    info(f"{t('start_label_fingerprint')} : {C['W']}{result['fingerprint']}{C['RST']}")
    section(t("start_network_hdr"))
    info(f"{t('start_label_port')} : {result['port']}")
    info(f"{t('start_label_discovery')} : {result['disc_mode']}")
    info(f"{t('start_label_downloads')} : {result['downloads']}")
    print()

    if enable_tor:
        _run_tor_activation(node)
    else:
        warn(t("start_tor_off_summary"))
        info(t("start_tor_press_again"))

    print()
    info(t("start_autodiscovery"))
    pause()
    return True


def _run_tor_activation(node):
    def _prog(msg):
        print(f"  {C['M']}→  {msg}{C['RST']}")
    print(f"  {C['M']}{t('start_tor_connecting')}{C['RST']}")
    result = node.start_tor(progress_cb=_prog)
    print()
    if result['ok']:
        ok(f"{t('start_tor_active_bang')}  {result['msg']}")
    else:
        err(f"{t('start_tor_failed')}: {result['msg']}")
        warn(t("start_tor_manual_install"))
        bullet("Windows : https://www.torproject.org/download/tor/")
        bullet("Linux   : sudo apt install tor")
        bullet("macOS   : brew install tor")

# ── [2] View peers ─────────────────────────────────────────────────────────────

def screen_peers(node):
    cls()
    print(title(t("peers_title")))
    if not node._started:
        warn(t("err_node_not_started")); pause(); return
    peers = node.list_peers()
    node.registry.prune()
    if not peers:
        warn(t("peers_none_found"))
        info(t("peers_same_network"))
        info(t("peers_diff_network"))
        pause(); return
    print(f"  {C['G']}{len(peers)} {t('peers_online_count')}{C['RST']}\n")
    print(f"  {'#':<3}  {t('peers_col_alias'):<22}  {t('peers_col_nodeid'):<16}  {t('peers_col_lastseen')}")
    print(hr())
    for i, p in enumerate(peers, 1):
        elapsed = int(time.time() - p.last_seen)
        print(f"  {C['B']}{i:<3}{C['RST']}  {C['W']}{p.alias:<22}{C['RST']}  "
              f"{C['DIM']}{p.node_id:<16}{C['RST']}  {elapsed}{t('peers_seconds_ago')}")
    print()
    info(t("peers_no_ip_shown"))
    pause()

# ── [3] Connect to peer ────────────────────────────────────────────────────────

def screen_add_peer(node):
    cls()
    print(title(t("pair_title")))
    if not node._started:
        warn(t("err_node_not_started")); pause(); return

    section(t("pair_hdr_samewifi"))
    print(f"  {C['G']}{t('pair_samewifi_lbl')}:{C['RST']}  {t('pair_samewifi_desc')}")
    print()
    print(f"  {C['Y']}{t('pair_diffnet_lbl')}{C['RST']}  {C['DIM']}{t('pair_diffnet_sub')}{C['RST']}")
    print(f"  {C['DIM']}  {t('pair_code_not_enough_1')}{C['RST']}")
    print(f"  {C['DIM']}  {t('pair_code_not_enough_2')}{C['RST']}")
    print()

    section(t("pair_hdr_howto"))
    print(f"  {C['B']}{t('pair_opt_a')}{C['RST']}")
    bullet(t("pair_opt_a_1"))
    bullet(t("pair_opt_a_2"))
    bullet(t("pair_opt_a_3"))
    print()
    print(f"  {C['B']}{t('pair_opt_b')}{C['RST']}")
    bullet(t("pair_opt_b_1"))
    bullet(t("pair_opt_b_2"))
    print()
    print(f"  {C['B']}{t('pair_opt_c')}{C['RST']}")
    bullet(t("pair_opt_c_1"))
    bullet(t("pair_opt_c_2"))
    bullet(t("pair_opt_c_3"))
    print()

    info(t("pair_code_location"))
    info(t("pair_share_both"))
    print()

    _print_pairing_details(node)
    
    ip_input = prompt(t("pair_enter_ip")).strip()
    if not ip_input:
        warn(t("cancelled")); pause(); return

    from core.network import SERVICE_PORT
    try:
        port = int(prompt(t("pair_enter_port"), str(SERVICE_PORT)))
    except ValueError:
        err(t("pair_invalid_port")); pause(); return

    fingerprint = prompt(t("security_peer_fingerprint")).strip()
    if not fingerprint:
        warn(t("cancelled")); pause(); return

    if node.add_peer_by_node_id(ip_input, port, fingerprint):
        ok(f"{t('pair_saved')}: {ip_input}:{port}")
        info(t("pair_check_peers"))
        print()
        warn(t("pair_if_fails"))
        bullet(t("pair_check_1"))
        bullet(t("pair_check_2"))
        bullet(t("pair_check_3"))
        bullet(t("pair_check_4"))
    else:
        err(t("pair_could_not_add"))
    pause()


def _print_pairing_details(node):
    from core.network import get_preferred_local_ips

    section(t("start_identity_hdr"))
    info(f"{t('start_label_fingerprint')} : {C['W']}{node._fingerprint}{C['RST']}")
    ips = get_preferred_local_ips(limit=3)
    if ips:
        info(f"{t('start_label_port')} : {node.port}")
        for ip in ips:
            bullet(f"{ip}:{node.port} {_network_hint(ip)}")
    else:
        warn(t("mobile_no_ip"))


def _network_hint(ip: str) -> str:
    if ip.startswith("192.168."):
        return f"({t('mobile_hint_home')})"
    if ip.startswith("10."):
        return "(LAN)"
    if ip.startswith("172."):
        return "(LAN)"
    if ip.startswith("100."):
        return "(Tailscale/CGNAT)"
    if ip.startswith("25."):
        return "(Hamachi)"
    if ip.startswith("26."):
        return "(VPN)"
    return ""

# ── [4] Send file(s) ──────────────────────────────────────────────────────────

def screen_send(node):
    cls()
    print(title(t("send_title")))

    if not node._started:
        warn(t("err_node_not_started")); pause(); return

    main_choice = _prompt_transfer_action()
    if main_choice == "2":
        _view_receive_queue(node)
        return
    if main_choice != "1":
        err(t("err_invalid_option")); pause(); return

    peer = _select_send_peer(node)
    if not peer:
        return

    ok(f"{t('send_sending_to')}: {peer.alias}")
    print()
    _dispatch_send_mode(node, peer)


def _prompt_transfer_action() -> str:
    section(t("send_options_hdr"))
    print(f"  {C['B']}[1]{C['RST']}  📤  {t('send_opt_send')}")
    print(f"  {C['M']}[2]{C['RST']}  📥  {t('send_opt_queue')}")
    print()
    return prompt(t("option_label"), "1")


def _select_send_peer(node):
    peers = node.list_peers()
    if not peers:
        warn(t("peers_none_found"))
        info(t("send_make_sure_open"))
        info(t("send_diff_network_hint"))
        pause()
        return None

    _print_peer_choices(peers)
    peer_choice = prompt(t("send_peer_number"))
    peer = _peer_from_choice(node, peers, peer_choice)
    if not peer:
        err(t("send_peer_not_found"))
        pause()
    return peer


def _print_peer_choices(peers):
    print()
    section(t("send_select_recipient"))
    print(f"  {'#':<3}  {t('peers_col_alias'):<22}  {t('send_col_code')}")
    print(hr())
    for i, p in enumerate(peers, 1):
        print(f"  {C['B']}{i:<3}{C['RST']}  {C['W']}{p.alias:<22}{C['RST']}  {C['DIM']}{p.node_id}{C['RST']}")
    print()


def _peer_from_choice(node, peers, peer_choice):
    if peer_choice.isdigit():
        idx = int(peer_choice) - 1
        return peers[idx] if 0 <= idx < len(peers) else None
    return node._resolve_peer(peer_choice)


def _dispatch_send_mode(node, peer):
    section(t("send_how_many_hdr"))
    from ui.file_picker import gui_mode_label
    info(f"{t('send_file_selector')}: {gui_mode_label()}")
    print()
    print(f"  {C['B']}[1]{C['RST']}  {t('send_mode_1')}")
    print(f"  {C['B']}[2]{C['RST']}  {t('send_mode_2')}")
    print(f"  {C['M']}[3]{C['RST']}  {t('send_mode_3')}  {C['DIM']}{t('send_mode_3_extra')}{C['RST']}")
    print(f"  {C['B']}[4]{C['RST']}  {t('send_mode_4')}")
    print()
    mode = prompt(t("send_mode_label"), "1")
    if mode == "1":   _send_single(node, peer)
    elif mode == "2": _send_batch(node, peer)
    elif mode == "3": _send_zip_password(node, peer)
    elif mode == "4": _send_folder(node, peer)
    else: err(t("err_invalid_option")); pause()


def _view_receive_queue(node):
    cls()
    print(title(t("queue_title")))
    if not node.receiver or not node.receiver.pending_offers:
        info(t("queue_empty"))
        pause()
        return

    with node.receiver._lock:
        offers = list(node.receiver.pending_offers)
    
    print(f"  {C['G']}{t('queue_pending')}:{C['RST']}\n")
    for i, offer_dict in enumerate(offers, 1):
        msg = offer_dict['msg']
        print(f"  {C['B']}[{i}]{C['RST']} {t('queue_from')}: {msg.get('sender_alias', 'unknown')} | {t('queue_file')}: {msg.get('filename')} | {t('queue_size')}: {int(msg.get('size', 0))/1024/1024:.2f} MB")
    
    print()
    ch = prompt(t("queue_prompt")).strip()
    if not ch:
        return
    
    deny = ch.lower().startswith('d')
    idx_str = ch[1:] if deny else ch
    if idx_str.isdigit():
        idx = int(idx_str) - 1
        if 0 <= idx < len(offers):
            offer_dict = offers[idx]
            offer_dict['response']['accept'] = not deny
            offer_dict['event'].set()
            with node.receiver._lock:
                node.receiver.pending_offers.remove(offer_dict)
            if not deny:
                ok(t("queue_accepted"))
                pause()
            else:
                warn(t("queue_denied"))
                pause()
            return
    err(t("err_invalid_option"))
    pause()


def _send_single(node, peer):
    section(t("send1_select_hdr"))
    from ui.file_picker import pick_file, gui_mode_label
    from core.transfer import check_file_allowed
    info(f"{t('send_opening_selector')} ({gui_mode_label()})...")
    print()
    filepath = pick_file()
    if not filepath:
        warn(t("send1_no_file")); pause(); return
    p = Path(filepath)
    if not p.exists():
        err(f"{t('send1_file_not_found')}: {filepath}"); pause(); return
    allowed, msg = check_file_allowed(p)
    if not allowed:
        err(msg); pause(); return
    if msg:
        print(); warn(msg)
        if not confirm(t("send1_continue_anyway")): warn(t("cancelled")); pause(); return
    size_mb = p.stat().st_size / 1024 / 1024
    print()
    info(f"{t('send1_lbl_file')} : {C['W']}{p.name}{C['RST']}")
    info(f"{t('send1_lbl_size')} : {size_mb:.2f} MB")
    info(f"{t('send1_lbl_compression')} : {t('send1_compression_val')}")
    if node.is_tor_active():
        info(f"{t('send1_lbl_routing')} : {C['G']}{t('send1_routing_tor')}{C['RST']}")
    else:
        warn(f"{t('send1_lbl_routing')} : {t('send1_routing_direct')}")
    print()
    if not confirm(t("send1_confirm_send")): warn(t("cancelled")); pause(); return
    print()
    success = node.send_file(peer.node_id, filepath)
    print()
    ok(t("send1_done")) if success else err(t("send1_failed"))
    pause()


def _send_batch(node, peer):
    section(t("batch_select_hdr"))
    from ui.file_picker import pick_files, gui_mode_label
    from core.transfer import check_file_allowed

    info(f"{t('send_opening_selector')} ({gui_mode_label()})...")
    if "native" in gui_mode_label() or "graphic" in gui_mode_label():
        info(t("batch_ctrl_click"))
    else:
        info(t("batch_navigate"))
    print()
    raw_paths = pick_files()
    if not raw_paths:
        warn(t("batch_no_files")); pause(); return

    filepaths, batch_bytes = _collect_batch_files(raw_paths, check_file_allowed)
    if not filepaths:
        warn(t("batch_no_valid")); pause(); return

    print()
    info(f"{t('batch_total')}: {len(filepaths)} {t('batch_files_word')}  —  {batch_bytes/1024/1024:.1f} MB")
    if node.is_tor_active():
        info(f"{t('send1_lbl_routing')}: {C['G']}{t('batch_routing_tor')}{C['RST']}")
    else:
        warn(f"{t('send1_lbl_routing')}: {t('send1_routing_direct')}")
    print()
    if not confirm(t("send1_confirm_send")): warn(t("cancelled")); pause(); return
    print()
    records = node.send_files(peer.node_id, filepaths)
    print()
    ok_n  = sum(1 for r in records if r.success)
    err_n = len(records) - ok_n
    print(hr())
    info(f"{t('batch_result')}: {C['G']}{ok_n} {t('batch_ok')}{C['RST']}  |  {C['R']}{err_n} {t('batch_failed')}{C['RST']}")
    for r in records:
        mark = f"{C['G']}✔{C['RST']}" if r.success else f"{C['R']}✘{C['RST']}"
        print(f"  {mark}  {r.filename}")
    pause()


def _collect_batch_files(raw_paths, check_file_allowed):
    filepaths = []
    batch_bytes = 0
    print()
    for raw in raw_paths:
        p = Path(raw)
        if not p.exists() or not p.is_file():
            warn(f"{t('batch_skipped')}: {Path(raw).name}")
            continue
        allowed, msg = check_file_allowed(p)
        if not allowed:
            err(f"{p.name} — {t('batch_blocked')}")
            continue
        if msg:
            warn(f"{p.name} — {msg}")
        sz = p.stat().st_size
        batch_bytes += sz
        filepaths.append(raw)
        ok(f"  {p.name}  ({sz/1024:.1f} KB)")
    return filepaths, batch_bytes


def _send_folder(node, peer):
    import zipfile
    import tempfile
    import shutil
    
    section(t("folder_hdr"))
    from ui.file_picker import prompt
    print()
    info(t("folder_enter_path"))
    folder_path = prompt(t("folder_path_label")).strip()
    if not folder_path:
        warn(t("cancelled")); pause(); return
    p = Path(folder_path)
    if not p.exists() or not p.is_dir():
        err(f"{t('folder_not_found')}: {folder_path}"); pause(); return
        
    print()
    info(t("folder_compressing"))
    tmp_dir = Path(tempfile.mkdtemp())
    zip_path = tmp_dir / f"{p.name}.zip"
    
    try:
        shutil.make_archive(str(tmp_dir / p.name), 'zip', str(p))
        sz = zip_path.stat().st_size
        ok(f"{t('folder_compressed')} {zip_path.name} ({sz/1024/1024:.2f} MB)")
        print()
        if not confirm(t("send1_confirm_send")): warn(t("cancelled")); return
        
        success = node.send_file(peer.node_id, str(zip_path))
        print()
        ok(t("folder_sent_ok")) if success else err(t("send1_failed"))
    except Exception as e:
        err(f"{t('folder_zip_error')}: {e}")
    finally:
        try:
            zip_path.unlink(missing_ok=True)
            tmp_dir.rmdir()
        except Exception:
            pass
    pause()


def _send_zip_password(node, peer):
    import tempfile
    import secrets
    import string

    section(t("zip_hdr"))
    from ui.file_picker import pick_files, gui_mode_label
    from core.transfer import check_file_allowed

    info(f"{t('send_opening_selector')} ({gui_mode_label()})...")
    info(t("zip_select_files"))
    print()
    raw_paths = pick_files()
    if not raw_paths:
        warn(t("batch_no_files")); pause(); return

    filepaths, batch_bytes = _collect_zip_inputs(raw_paths, check_file_allowed)
    if not filepaths:
        warn(t("batch_no_valid")); pause(); return

    alphabet  = string.ascii_letters + string.digits + "!@#$%&*"
    password  = ''.join(secrets.choice(alphabet) for _ in range(16))

    print()
    info(f"{t('zip_files_selected')} : {len(filepaths)}")
    info(f"{t('zip_total_size')} : {batch_bytes/1024/1024:.1f} MB")
    print()
    print(f"  {C['W']}{t('zip_password_generated')}{C['RST']}")
    print()
    print(f"  {C['G']}  ┌─────────────────────┐{C['RST']}")
    print(f"  {C['G']}  │  {C['W']}{password}{C['G']}  │{C['RST']}")
    print(f"  {C['G']}  └─────────────────────┘{C['RST']}")
    print()
    warn(t("zip_write_down"))
    warn(t("zip_not_shown_again"))
    print()
    if not confirm(t("zip_confirm_saved")): warn(t("cancelled")); pause(); return

    print()
    info(t("zip_creating"))
    tmp_dir = Path(tempfile.mkdtemp())
    zip_path = tmp_dir / "protected_files.zip"

    try:
        enc_method = _create_password_zip(zip_path, filepaths, password)

        ok(f"{t('zip_created')}: {enc_method}")
        info(f"{t('zip_size')}: {zip_path.stat().st_size/1024:.1f} KB")
        print()

        _send_created_zip(node, peer, zip_path, password)

    except Exception as e:
        err(f"{t('zip_create_error')}: {e}")
    finally:
        try:
            zip_path.unlink(missing_ok=True)
            tmp_dir.rmdir()
        except Exception:
            pass

    pause()


def _collect_zip_inputs(raw_paths, check_file_allowed):
    filepaths = []
    batch_bytes = 0
    print()
    for raw in raw_paths:
        p = Path(raw)
        if not p.exists() or not p.is_file():
            warn(f"{t('batch_skipped')}: {Path(raw).name}")
            continue
        allowed, _reason = check_file_allowed(p)
        if not allowed:
            err(f"{p.name} — {t('batch_blocked')}")
            continue
        sz = p.stat().st_size
        batch_bytes += sz
        filepaths.append(p)
        ok(f"  {p.name}  ({sz/1024:.1f} KB)")
    return filepaths, batch_bytes


def _create_password_zip(zip_path: Path, filepaths: list, password: str) -> str:
    try:
        import pyzipper
        with pyzipper.AESZipFile(str(zip_path), 'w',
                                 compression=pyzipper.ZIP_DEFLATED,
                                 encryption=pyzipper.WZ_AES) as zf:
            zf.setpassword(password.encode('utf-8'))
            for fp in filepaths:
                zf.write(str(fp), fp.name)
        return "AES-256"
    except ImportError:
        return _create_fallback_zip(zip_path, filepaths, password)


def _create_fallback_zip(zip_path: Path, filepaths: list, password: str) -> str:
    import zipfile

    try:
        import pyminizip
        pyminizip.compress_multiple(
            [str(fp) for fp in filepaths],
            [fp.name for fp in filepaths],
            str(zip_path), password, 5
        )
        return "ZipCrypto"
    except ImportError:
        with zipfile.ZipFile(str(zip_path), 'w', zipfile.ZIP_DEFLATED) as zf:
            for fp in filepaths:
                zf.write(str(fp), fp.name)
        return "none (install pyzipper for encryption: pip install pyzipper)"


def _send_created_zip(node, peer, zip_path: Path, password: str):
    info(t("zip_sending"))
    success = node.send_file(peer.node_id, str(zip_path))
    print()
    if not success:
        err(t("send1_failed"))
        return
    ok(t("zip_sent_ok"))
    print()
    print(f"  {C['W']}{t('zip_remind_password')}{C['RST']}")
    print(f"  {C['G']}  {password}{C['RST']}")
    print()
    info(t("zip_separate_channel"))
    info(t("zip_never_same_msg"))


# ── [5] Profile / Settings ───

def screen_profile(node):
    cls()
    print(title(t("profile_title")))
    si = node.system_info()

    section(t("start_identity_hdr"))
    info(f"{t('start_label_node_id')} : {C['W']}{si['node_id']}{C['RST']}")
    info(f"{t('start_label_alias')} : {C['W']}{si['alias']}{C['RST']}")
    info(f"{t('start_label_fingerprint')} : {C['W']}{si['fingerprint'] or t('profile_start_node_first')}{C['RST']}")
    print(f"\n  {C['DIM']}{t('profile_id_random')}{C['RST']}")

    section(t("profile_network_hdr"))
    status_s = f"{C['G']}{t('status_online')}{C['RST']}" if si['running'] else f"{C['Y']}{t('status_offline')}{C['RST']}"
    info(f"{t('profile_lbl_status')} : {status_s}")
    info(f"{t('start_label_port')} : {si['port']}")
    info(f"{t('profile_lbl_tls')} : 1.3  |  AES-256-GCM + ChaCha20")
    info(f"{t('profile_lbl_integrity')} : HMAC-SHA256 {t('profile_per_file')}")
    info(f"{t('send1_lbl_compression')} : {t('send1_compression_val')}")
    info(f"{t('profile_lbl_ip_exposure')} : {C['G']}{t('profile_ip_hidden')}{C['RST']}")
    tor_s = (f"{C['G']}{t('profile_tor_active')}{C['RST']}"
             if si.get('tor_active') else
             f"{C['Y']}{t('profile_tor_off')}{C['RST']}")
    info(f"{t('profile_lbl_tor')} : {tor_s}")
    info(f"{t('profile_lbl_cryptolib')} : {'✔ cryptography' if si['crypto'] else '✘ ' + t('profile_missing')}")

    section(t("profile_language_hdr"))
    from core.settings import get_setting, set_setting
    from core.i18n import set_language
    lang = get_setting("language", "en")
    print(f"  {t('profile_current_language')}: {C['G']}{lang}{C['RST']}")
    if confirm(t("profile_change_language_q")):
        print("  [1] English  [2] Português  [3] Español  [4] Русский")
        ch = prompt(t("option_label"))
        if ch == "2": new_lang = "pt"
        elif ch == "3": new_lang = "es"
        elif ch == "4": new_lang = "ru"
        else: new_lang = "en"
        set_setting("language", new_lang)
        set_language(new_lang)
        ok(t("profile_language_changed"))
        
    section(t("profile_storage_hdr"))
    info(f"{t('start_label_downloads')} : {si['downloads']}")
    info(f"{t('profile_lbl_workdir')} : {si['work_dir']}")
    info(f"{t('profile_lbl_platform')} : {si['platform']}")

    section(t("profile_privacy_hdr"))
    print(f"  {C['G']}  {t('profile_transfer_history')}  : {t('profile_disabled')}{C['RST']}")
    print(f"  {C['G']}  {t('profile_disk_logging')}      : {t('profile_none')}{C['RST']}")
    print(f"  {C['DIM']}  {t('profile_nothing_stored')}{C['RST']}")

    section(t("profile_formats_hdr"))
    print(f"  {C['G']}{t('profile_supported')}:{C['RST']}  {t('profile_supported_desc')}")
    print(f"  {C['R']}{t('profile_blocked')}  :{C['RST']}  {t('profile_blocked_desc_1')}")
    print(f"            {t('profile_blocked_desc_2')}")
    print()
    warn(t("profile_blocked_hint"))

    # ── Share FastFile ──
    section(t("profile_share_hdr"))
    print(f"  {C['DIM']}{t('profile_share_desc_1')}{C['RST']}")
    print(f"  {C['DIM']}{t('profile_share_desc_2')}{C['RST']}")
    print(f"  {C['DIM']}{t('profile_share_desc_3')}{C['RST']}")
    print()
    if confirm(t("profile_share_confirm")):
        _save_zip_only()

    pause()


def _save_zip_only():
    """Compress FastFile project to ZIP and save to Downloads."""
    import zipfile as _zf
    import sys as _sys
    from pathlib import Path as _P

    project_dir = _P(_sys.argv[0]).resolve().parent
    downloads   = _P.home() / "Downloads"
    downloads.mkdir(exist_ok=True)
    zip_path = downloads / "FastFile.zip"

    SKIP_DIRS = {'__pycache__', '.git', 'tor_data', 'tor_bin', 'downloads'}
    SKIP_EXTS = {'.pyc', '.pyo', '.log', '.tmp'}

    print()
    info(f"Saving to: {zip_path}")

    try:
        with _zf.ZipFile(str(zip_path), 'w', _zf.ZIP_DEFLATED) as zf:
            count = 0
            for item in sorted(project_dir.rglob('*')):
                if any(part in SKIP_DIRS for part in item.parts): continue
                if item.suffix in SKIP_EXTS: continue
                if '.fastfile' in str(item): continue
                if item.is_file():
                    zf.write(str(item), str(item.relative_to(project_dir.parent)))
                    count += 1
        size_mb = zip_path.stat().st_size / 1024 / 1024
        print()
        ok(f"{t('sharezip_saved')}  ({count} {t('sharezip_files_word')} · {size_mb:.2f} MB)")
        print()
        print(f"  {C['W']}{t('sharezip_share_msg')}{C['RST']}")
        print()
        print(f"  {C['G']}  ┌{'─'*58}┐{C['RST']}")
        print(f"  {C['G']}  │{C['RST']}  {t('sharezip_box_1'):<53} {C['G']}│{C['RST']}")
        print(f"  {C['G']}  │{C['RST']}  {t('sharezip_box_2'):<53} {C['G']}│{C['RST']}")
        print(f"  {C['G']}  │{C['RST']}  {t('sharezip_box_3'):<53} {C['G']}│{C['RST']}")
        print(f"  {C['G']}  │{C['RST']}  {t('sharezip_box_4'):<53} {C['G']}│{C['RST']}")
        print(f"  {C['G']}  │{C['RST']}  {t('sharezip_box_5'):<53} {C['G']}│{C['RST']}")
        print(f"  {C['G']}  └{'─'*58}┘{C['RST']}")
        print()
        info(t("sharezip_send_via"))
    except Exception as e:
        err(f"{t('sharezip_failed')}: {e}")


def _start_web_server_screen():
    """Mobile web transfer with Local Network and ZeroTier Remote modes."""
    from core.local_web import stop_web_server, is_running

    cls()
    print(title(FASTFILE_MOBILE_TITLE))

    if is_running():
        section(t("mobile_running_hdr"))
        warn(t("mobile_phone_can_connect"))
        print()
        if confirm(t("mobile_stop_q")):
            stop_web_server()
            ok(t("mobile_stopped"))
        else:
            ok(t("mobile_still_running"))
        pause()
        return

    print(f"  {C['B']}[1]{C['RST']}  Local Network")
    print(f"       {C['DIM']}Celular conectado à mesma rede do PC{C['RST']}")
    print()
    print(f"  {C['B']}[2]{C['RST']}  ZeroTier Remote")
    print(f"       {C['DIM']}Celular em outra rede / 4G / 5G{C['RST']}")
    print()
    print(f"  {C['DIM']}[3]{C['RST']}  Back")
    print()

    choice = prompt(t("option_label"), "1")
    if choice == "1":
        _start_local_mobile_web()
    elif choice == "2":
        _start_zerotier_mobile_web()
    elif choice == "3":
        return
    else:
        err(t("err_invalid_option"))
        pause()


def _start_local_mobile_web():
    from core.mobile_access import detect_local_interfaces

    cls()
    print(title(FASTFILE_MOBILE_TITLE))
    section(t("mobile_howworks_hdr"))
    print(f"  {C['DIM']}{t('mobile_howworks_1')}{C['RST']}")
    print(f"  {C['DIM']}{t('mobile_howworks_2')}{C['RST']}")
    print(f"  {C['DIM']}{t('mobile_howworks_3')}{C['RST']}")
    print(f"  {C['DIM']}{t('mobile_howworks_4')}{C['RST']}")
    print()

    interfaces = detect_local_interfaces(limit=3)
    if not interfaces:
        err(t("mobile_no_ip")); pause(); return

    selected = _choose_mobile_interface(interfaces)
    if not selected:
        warn(t("cancelled")); pause(); return

    print()
    if not confirm(t("mobile_start_q")):
        warn(t("cancelled"))
        pause()
        return

    print(f"  {t('mobile_starting')}")
    _start_and_show_mobile_server(selected["ip"], "Servidor iniciado:")


def _choose_mobile_interface(interfaces: list):
    if len(interfaces) == 1:
        item = interfaces[0]
        info(f"{item['ip']}  {C['DIM']}{item['name']}{C['RST']}")
        return item

    info(t("mobile_multi_iface"))
    for i, item in enumerate(interfaces, 1):
        print(f"  {C['B']}[{i}]{C['RST']} {item['ip']}  {C['DIM']}{item['name']}{C['RST']}")
    print()
    ch = prompt(t("mobile_select_ip"), "1")
    try:
        return interfaces[int(ch) - 1]
    except (ValueError, IndexError):
        return interfaces[0]


def _start_zerotier_mobile_web():
    from core.mobile_access import detect_zerotier
    from core.settings import get_setting

    while True:
        cls()
        print(title("ZeroTier Remote"))

        saved_network = get_setting("zerotier_network_id", "")
        zt = detect_zerotier(saved_network or None)
        _print_zerotier_remote_status(saved_network, zt)
        if not zt["available"]:
            _print_zerotier_missing()
            pause()
            return

        print(f"  {C['B']}[1]{C['RST']}  Usar rede atual")
        print(f"  {C['B']}[2]{C['RST']}  Entrar em outra rede")
        print(f"  {C['B']}[3]{C['RST']}  Sair da rede atual")
        print(f"  {C['DIM']}[4]{C['RST']}  Voltar")
        print()

        choice = prompt(t("option_label"), "1")
        if choice == "1":
            _use_current_zerotier_network(saved_network, zt)
        elif choice == "2":
            _join_other_zerotier_network(saved_network)
        elif choice == "3":
            _leave_current_zerotier_network(saved_network)
        elif choice == "4":
            return
        else:
            err(t("err_invalid_option"))
            pause()


def _print_zerotier_remote_status(network_id: str, zt: dict):
    print("  Rede atual:")
    print(f"  {C['W']}{network_id or '-'}{C['RST']}")
    print(f"  Status: {C['W']}{_zerotier_status_label(zt.get('status'))}{C['RST']}")
    print()


def _print_zerotier_missing():
    err("ZeroTier não foi detectado.")
    print()
    print("  Instale e configure o ZeroTier antes de utilizar")
    print("  o Mobile Remote.")


def _use_current_zerotier_network(network_id: str, zt: dict):
    if not network_id:
        warn(NO_ZEROTIER_NETWORK_MSG)
        pause()
        return
    if not zt["connected"]:
        _explain_unusable_zerotier_network(network_id, zt)
        pause()
        return

    _print_zerotier_instructions(network_id)
    print()
    print(f"  ZeroTier: {C['G']}Connected{C['RST']}")
    print(f"  Network : {C['W']}{network_id}{C['RST']}")
    print(f"  FastFile IP: {C['G']}{zt['ip']}{C['RST']}")
    print()
    if not confirm(t("mobile_start_q")):
        warn(t("cancelled")); pause(); return

    _start_and_show_mobile_server(zt["ip"], f"{FASTFILE_MOBILE_TITLE} Remote")


def _join_other_zerotier_network(current_network: str):
    from core.mobile_access import (
        detect_zerotier,
        join_zerotier_network,
        leave_zerotier_network,
        validate_zerotier_network_id,
    )
    from core.settings import set_setting

    print()
    network_id = prompt("Nova ZeroTier Network ID").strip().lower()
    if not validate_zerotier_network_id(network_id):
        err("Network ID inválida. Use 16 caracteres hexadecimais.")
        pause()
        return
    if current_network and not validate_zerotier_network_id(current_network):
        warn("A Network ID anterior salva no FastFile era inválida e foi removida.")
        set_setting("zerotier_network_id", "")
        current_network = ""

    if _should_leave_current_zerotier(current_network, network_id):
        leave_result = leave_zerotier_network(current_network)
        if leave_result["ok"]:
            set_setting("zerotier_network_id", "")
            ok("Rede anterior removida da configuração do FastFile.")
        else:
            err(leave_result["msg"])
            pause()
            return

    join_result = join_zerotier_network(network_id)
    if not join_result["ok"]:
        err(join_result["msg"])
        pause()
        return

    set_setting("zerotier_network_id", network_id)
    ok(join_result["msg"])
    _print_zerotier_instructions(network_id)
    _print_zerotier_after_join_status(detect_zerotier(network_id))
    pause()


def _should_leave_current_zerotier(current_network: str, new_network: str) -> bool:
    if not current_network or current_network == new_network:
        return False
    warn(f"Rede atual configurada pelo FastFile: {current_network}")
    print(f"  Network ID a remover antes da troca: {C['W']}{current_network}{C['RST']}")
    return confirm("Deseja sair da rede atual antes de entrar na nova")


def _leave_current_zerotier_network(network_id: str):
    from core.mobile_access import leave_zerotier_network, validate_zerotier_network_id
    from core.settings import set_setting

    if not network_id:
        warn(NO_ZEROTIER_NETWORK_MSG)
        pause()
        return
    if not validate_zerotier_network_id(network_id):
        err("A Network ID salva no FastFile é inválida.")
        if confirm("Remover apenas essa configuração local"):
            set_setting("zerotier_network_id", "")
            ok("Configuração ZeroTier removida do FastFile.")
        pause()
        return

    print()
    print(f"  Network ID que será removida: {C['W']}{network_id}{C['RST']}")
    if not confirm("Sair desta rede ZeroTier"):
        warn(t("cancelled"))
        pause()
        return

    result = leave_zerotier_network(network_id)
    if result["ok"]:
        set_setting("zerotier_network_id", "")
        ok("Rede removida do ZeroTier e da configuração do FastFile.")
    else:
        err(result["msg"])
    pause()


def _print_zerotier_after_join_status(zt: dict):
    print()
    info(f"Status atual: {_zerotier_status_label(zt.get('status'))}")
    if zt["connected"]:
        ok(f"FastFile IP: {zt['ip']}")
    elif zt.get("status") == "awaiting_authorization":
        warn("A rede está aguardando autorização no ZeroTier.")
    elif zt.get("status") == "connected_no_ip":
        warn("A rede conectou, mas ainda não recebeu IP.")


def _explain_unusable_zerotier_network(network_id: str, zt: dict):
    status = zt.get("status")
    messages = {
        "service_stopped": "ZeroTier instalado, mas o serviço está parado.",
        "invalid_network_id": "A Network ID salva no FastFile é inválida.",
        "not_joined": "Esta rede ainda não foi adicionada ao ZeroTier deste PC.",
        "awaiting_authorization": "Rede aguardando autorização no ZeroTier.",
        "connected_no_ip": "Rede conectada, mas ainda sem IP ZeroTier.",
        "disconnected": "Sem IP / não conectada.",
        "no_network_configured": NO_ZEROTIER_NETWORK_MSG,
    }
    warn(messages.get(status, "ZeroTier ainda não está pronto para iniciar o Mobile Remote."))
    if network_id and status in {"awaiting_authorization", "connected_no_ip", "not_joined"}:
        _print_zerotier_instructions(network_id)


def _zerotier_status_label(status: str) -> str:
    labels = {
        "not_detected": "ZeroTier não instalado",
        "service_stopped": "Serviço ZeroTier parado",
        "no_network_configured": "Nenhuma rede configurada",
        "invalid_network_id": "Network ID inválida",
        "not_joined": "Rede não adicionada",
        "awaiting_authorization": "Aguardando autorização",
        "connected_no_ip": "Conectada, sem IP",
        "disconnected": "Sem IP / não conectada",
        "connected": "Conectada",
    }
    return labels.get(status, status or "-")


def _print_zerotier_instructions(network_id: str):
    section("ZeroTier")
    bullet("Instale o app ZeroTier One no celular.")
    if network_id:
        bullet(f"Entre na rede ZeroTier: {network_id}")
    else:
        bullet("Entre na mesma rede ZeroTier configurada no PC.")
    bullet("Autorize o celular no painel/app ZeroTier, se necessário.")
    bullet("Depois abra a URL do FastFile no navegador do celular.")


def _start_and_show_mobile_server(ip: str, heading: str):
    from core.mobile_access import (
        generate_mobile_qr,
        generate_session_token,
        start_mobile_server,
    )

    token = generate_session_token()
    result = start_mobile_server(ip, token)
    if not result['ok']:
        err(f"{t('mobile_could_not_start')}: {result['msg']}")
        pause()
        return

    url = result['url']
    pin = result['pin']

    cls()
    print(title(FASTFILE_MOBILE_TITLE))
    section(heading)
    print()
    _print_url_box(url)
    if not generate_mobile_qr(url):
        warn("QR Code indisponível. Instale: pip install qrcode")
    print()

    print(f"  {C['W']}{t('mobile_step3')}{C['RST']} — {t('mobile_step3_desc')}")
    print()
    spaced_pin = "  ".join(list(pin))
    print(f"  {C['G']}  ┌──────────────┐{C['RST']}")
    print(f"  {C['G']}  │  {C['W']}{spaced_pin}{C['G']}  │{C['RST']}")
    print(f"  {C['G']}  └──────────────┘{C['RST']}")
    print()

    info(t("mobile_files_saved_note"))
    info(t("mobile_files_appear_note"))
    print()
    info(t("mobile_bg_note"))
    pause()

def screen_security(node):
    cls()
    print(title(t("security_title")))
    
    tor_s = f"{C['G']}{t('profile_tor_active')}{C['RST']}" if node.is_tor_active() else f"{C['Y']}{t('status_offline')}{C['RST']}"
    info(f"{t('security_tor_status')}: {tor_s}")
    info(f"{t('security_your_fingerprint')}: {C['W']}{node._fingerprint if node._started else t('profile_start_node_first')}{C['RST']}")
    
    section(t("security_trusted_peers_hdr"))
    from core.settings import get_setting, set_setting
    trusted = get_setting('trusted_peers', {})
    if not trusted:
        info(t("security_no_trusted"))
    else:
        for alias, fp in trusted.items():
            print(f"  {C['W']}{alias}{C['RST']} -> {C['DIM']}{fp}{C['RST']}")
    
    print()
    if confirm(t("security_trust_new_q")):
        alias = prompt(t("security_peer_alias"))
        fp = prompt(t("security_peer_fingerprint"))
        if alias and fp:
            trusted[alias] = fp
            set_setting('trusted_peers', trusted)
            ok(f"{t('security_saved_trusted')} {alias}.")
    pause()


def _print_url_box(url: str):
    """Prints the URL in a highlighted box for easy reading on phone."""
    pad = 2
    line = " " * pad + url + " " * pad
    border = "─" * len(line)
    print(f"  {C['B']}┌{border}┐{C['RST']}")
    print(f"  {C['B']}│{C['RST']}{C['W']}{line}{C['RST']}{C['B']}│{C['RST']}")
    print(f"  {C['B']}└{border}┘{C['RST']}")
    print()

# ── [7] Self-destruct ─────

def screen_destruct(node):
    cls()
    print(f"\n{C['R']}{'█'*60}{C['RST']}")
    print(f"{C['R']}  ⚠   {t('destruct_hdr')}   ⚠{C['RST']}")
    print(f"{C['R']}{'█'*60}{C['RST']}\n")
    print(f"  {t('destruct_irreversible_1')} {C['R']}{t('destruct_irreversible_2')}{C['RST']} {t('destruct_irreversible_3')}\n")
    bullet(t("destruct_step1"))
    bullet(t("destruct_step2"))
    bullet(t("destruct_step3"))
    bullet(t("destruct_step4"))
    bullet(t("destruct_step5"))
    print()
    warn(t("destruct_personal_safe"))
    print()
    if prompt(f"  {C['R']}{t('destruct_type_destroy')}{C['RST']}") != "DESTROY":
        ok(t("cancelled")); pause(); return
    if prompt(f"  {C['R']}{t('destruct_are_you_sure')}{C['RST']}") != "YES":
        ok(t("cancelled")); pause(); return
    print(f"\n  {C['R']}{t('destruct_running')}{C['RST']}")
    time.sleep(0.5)
    node.self_destruct()
    print(f"\n  {C['R']}{t('destruct_done')}{C['RST']}")
    time.sleep(2)
    sys.exit(0)

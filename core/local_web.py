#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core/local_web.py - Local HTTP server for PC <-> Phone transfers.
Plain HTTP (not HTTPS) — correct for LAN use. PIN protects access.
Blocks all connections from outside the local network.
"""

import re
import html
import ssl
import secrets
import threading
import ipaddress
import mimetypes
from pathlib import Path
from typing import Optional
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs, unquote

from core.i18n import t

# Web transfers use their own folder, separate from the P2P downloads
# folder. This way, clearing the web session never touches files
# received through the normal peer-to-peer transfer feature.
WEB_DIR = Path.home() / ".fastfile" / "web_transfer"

WEB_PORT      = 8765
SESSION_PIN   = ""
SESSION_TOKEN = ""
TEXT_PLAIN    = "text/plain"
_server_ref: Optional[HTTPServer] = None
_sessions: set = set()
_token_sessions: set = set()

# ─────────────────────────────────────────────
#  Network helpers
# ─────────────────────────────────────────────

def _is_local(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if addr.is_private:
        return True
    # Python's ipaddress.is_private does NOT count 100.64.0.0/10
    # (RFC 6598 "shared address space"), which many routers/ISPs
    # (mobile hotspots, CGNAT) hand out as the LAN-facing IP.
    if addr in ipaddress.ip_network("100.64.0.0/10"):
        return True
    if addr in ipaddress.ip_network("25.0.0.0/8"):
        return True
    if addr in ipaddress.ip_network("26.0.0.0/8"):
        return True
    return False

def get_local_ip() -> str:
    ips = get_all_local_ips()
    return ips[0] if ips else "127.0.0.1"

def get_all_local_ips() -> list:
    """Returns all non-loopback local IPs."""
    from core.network import get_preferred_local_ips
    return get_preferred_local_ips(limit=3)

# ─────────────────────────────────────────────
#  HTML — hacker 90s theme (compact)
# ─────────────────────────────────────────────

_CSS = """
*{box-sizing:border-box;margin:0;padding:0}
body{background:#050505;color:#00ff41;font-family:'Courier New',monospace;font-size:14px;
     background-image:repeating-linear-gradient(0deg,transparent,transparent 2px,rgba(0,0,0,.1) 2px,rgba(0,0,0,.1) 4px)}
.bar{background:#0a0a0a;border-bottom:1px solid #00ff41;padding:6px 14px;display:flex;
     justify-content:space-between;font-size:11px;color:#00b32c;letter-spacing:2px}
.logo{color:#00ff41;font-size:14px;font-weight:bold;letter-spacing:4px;text-shadow:0 0 8px #00ff41}
.blink{animation:blink 1s step-end infinite}
@keyframes blink{50%{opacity:0}}
.wrap{max-width:500px;margin:0 auto;padding:18px 14px}
h2{color:#00ff41;text-transform:uppercase;letter-spacing:3px;font-size:12px;
   margin:20px 0 8px;border-left:3px solid #00ff41;padding-left:10px;text-shadow:0 0 6px #00ff41}
.card{background:#0d0d0d;border:1px solid #00ff4133;border-left:2px solid #00ff41;padding:14px;margin:8px 0}
p{margin:5px 0;line-height:1.6;color:#99ffbb;font-size:13px}
.dim{color:#2a5a2a;font-size:12px}.ok{color:#00ff41}.err{color:#ff2222}.warn{color:#ffee00}
input[type=file]{width:100%;padding:10px;background:#000;border:1px dashed #00b32c;
   color:#00ff41;font-family:inherit;font-size:13px;margin:8px 0;cursor:pointer}
input[type=password]{width:100%;padding:10px;background:#000;border:1px solid #00b32c;
   color:#00ff41;font-family:inherit;font-size:20px;letter-spacing:8px;margin:8px 0;outline:none}
input[type=password]:focus{border-color:#00ff41;box-shadow:0 0 8px #00ff41}
button,input[type=submit]{width:100%;padding:12px;margin-top:10px;background:transparent;
   border:1px solid #00ff41;color:#00ff41;font-family:inherit;font-size:12px;
   letter-spacing:3px;text-transform:uppercase;cursor:pointer;transition:all .15s}
button:hover,input[type=submit]:hover{background:#00ff41;color:#000;box-shadow:0 0 12px #00ff41}
button.stop{border-color:#ff2222;color:#ff2222}
button.stop:hover{background:#ff2222;color:#000}
ul{list-style:none;padding:0}
li{border-bottom:1px solid #111;padding:8px 0;display:flex;justify-content:space-between;align-items:center;gap:6px}
li a{color:#00ff41;text-decoration:none;font-size:13px}
li a:hover{text-shadow:0 0 6px #00ff41;text-decoration:underline}
.badge{font-size:10px;color:#00b32c;border:1px solid #00ff4133;padding:2px 6px}
.trash{color:#ff2222;text-decoration:none;font-size:13px;border:1px solid #ff222244;
   padding:2px 7px;flex-shrink:0}
.trash:hover{background:#ff2222;color:#000}
#pw{display:none;margin-top:8px}
#pb{height:5px;background:#00ff41;width:0%;transition:width .3s;box-shadow:0 0 6px #00ff41}
#pl{font-size:11px;color:#00b32c;margin-top:4px}
footer{text-align:center;color:#1a3a1a;font-size:10px;letter-spacing:2px;margin-top:30px;padding-bottom:16px}
"""

def _page(title: str, body: str) -> bytes:
    return (
        '<!DOCTYPE html><html lang="en"><head>'
        '<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>FASTFILE // {html.escape(title)}</title>'
        f'<style>{_CSS}</style></head><body>'
        '<div class="bar"><span class="logo">[ FASTFILE ]</span>'
        '<span>LAN_ONLY <span class="blink">|</span></span>'
        '<span>SECURE::CHANNEL</span></div>'
        f'<div class="wrap">{body}</div>'
        '<footer>FASTFILE // HTTP-LAN // PIN-PROTECTED // NO_LOGS</footer>'
        '</body></html>'
    ).encode('utf-8')

def _pin_page(error: bool = False) -> bytes:
    err = f'<p class="err">&#x26A0; {t("web_wrong_pin")}</p>' if error else ''
    body = (
        f'<h2>// {t("web_auth_required")}</h2>'
        '<div class="card">'
        f'<p>{t("web_enter_pin")}</p>{err}'
        '<form method="POST" action="/auth">'
        '<input type="password" name="pin" placeholder="______" maxlength="6" '
        'autocomplete="off" autofocus inputmode="numeric">'
        f'<input type="submit" value="[ {t("web_btn_authenticate")} ]">'
        '</form></div>'
        '<p class="dim" style="margin-top:12px;text-align:center">'
        f'>> {t("web_one_session")}</p>'
    )
    return _page("AUTH", body)

def _home_page(files: list) -> bytes:
    max_mb = "∞"
    items = ''.join(
        f'<li><a href="/dl/{html.escape(f.name)}">&gt; {html.escape(f.name)}</a>'
        f'<span class="badge">{_fmt(f.stat().st_size)}</span>'
        f'<a href="/del/{html.escape(f.name)}" class="trash" '
        f'onclick="return confirm(\'{t("web_confirm_delete")}\')" '
        f'title="{t("web_btn_delete")}">🗑</a></li>'
        for f in files
    )
    dl = (
        f'<h2>// {t("web_dl_title")}</h2>'
        f'<div class="card"><ul>{items}</ul></div>'
        if files else
        f'<h2>// {t("web_dl_title")}</h2>'
        f'<div class="card"><p class="dim">>> {t("web_no_files")}</p></div>'
    )
    body = (
        f'<h2>// {t("web_up_title")}</h2>'
        '<div class="card">'
        f'<p>{t("web_select_file", max_mb=max_mb)}</p>'
        '<form method="POST" action="/up" enctype="multipart/form-data" id="uf">'
        '<input type="file" name="file" accept="*/*" id="fi">'
        '<div id="btn-wrap">'
        f'<input type="submit" id="sub" value="[ {t("web_btn_select_file")} ]" disabled>'
        '</div>'
        '<div id="pw" style="display:none;margin-top:10px">'
        '<div id="pb" style="height:5px;background:#00ff41;width:100%;'
        'animation:pulse 1s ease-in-out infinite;box-shadow:0 0 6px #00ff41"></div>'
        '<div id="pl" style="font-size:11px;color:#00b32c;margin-top:4px">'
        f'>> {t("web_uploading")}</div>'
        '</div>'
        '</form>'
        '<style>@keyframes pulse{0%,100%{opacity:.4}50%{opacity:1}}</style>'
        '</div>'
        + dl +
        '<div class="card" style="margin-top:14px">'
        f'<p class="dim">>> {t("web_lan_only")}</p>'
        '<form method="GET" action="/out" style="margin-top:8px">'
        f'<button class="stop" type="submit">[ {t("web_btn_disconnect")} ]</button>'
        '</form></div>'
        '<script>'
        'var fi=document.getElementById("fi");'
        'var sub=document.getElementById("sub");'
        'var pw=document.getElementById("pw");'
        'fi.addEventListener("change",function(){'
        '  if(fi.files.length>0){'
        '    sub.value="[ ' + t("web_btn_transmit") + ': "+fi.files[0].name+" ]";'
        '    sub.disabled=false;'
        '  }'
        '});'
        'document.getElementById("uf").addEventListener("submit",function(){'
        '  sub.disabled=true;'
        '  sub.value="[ ' + t("web_btn_transmitting") + ' ]";'
        '  pw.style.display="block";'
        '});'
        '</script>'
    )
    return _page("HOME", body)

def _fmt(n: int) -> str:
    if n >= 1<<20: return f"{n/(1<<20):.1f}MB"
    if n >= 1<<10: return f"{n/(1<<10):.1f}KB"
    return f"{n}B"

# ─────────────────────────────────────────────
#  Request handler
# ─────────────────────────────────────────────

class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        # Intentionally empty: Mobile Web must not log URLs or session tokens.
        return None

    def handle(self):
        """Override to suppress ConnectionResetError on Windows."""
        try:
            super().handle()
        except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
            pass

    def _ok(self, body: bytes, ct="text/html; charset=utf-8"):
        self.send_response(200)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _redirect(self, to="/"):
        self.send_response(302)
        self.send_header("Location", to)
        self.end_headers()

    def _local_only(self) -> bool:
        if not _is_local(self.client_address[0]):
            self._ok(t("web_err_access_denied").encode('utf-8'), TEXT_PLAIN)
            return False
        return True

    def _authed(self) -> bool:
        return self.client_address[0] in _sessions

    def _token_authed(self) -> bool:
        if not SESSION_TOKEN:
            return True
        return self.client_address[0] in _token_sessions

    def _accept_token(self) -> bool:
        if not SESSION_TOKEN:
            return True
        query = parse_qs(urlparse(self.path).query)
        token = query.get('token', [''])[0]
        if token and secrets.compare_digest(token, SESSION_TOKEN):
            _token_sessions.add(self.client_address[0])
            return True
        return self._token_authed()

    def _require_token(self) -> bool:
        if self._accept_token():
            return True
        self._ok(b"Access denied: invalid or missing session token.", TEXT_PLAIN)
        return False

    def do_GET(self):
        if not self._local_only(): return
        if not self._require_token(): return
        p = urlparse(self.path).path.rstrip('/') or '/'

        if p == '/':
            self._ok(_pin_page() if not self._authed() else _home_page(self._files()))
        elif p.startswith('/dl/'):
            if not self._authed(): self._redirect(); return
            self._serve(unquote(p[4:]))
        elif p == '/out':
            _sessions.discard(self.client_address[0])
            self._redirect()
        elif p.startswith('/del/'):
            if not self._authed(): self._redirect(); return
            self._delete(unquote(p[5:]))
        else:
            self._ok(_page("404", f'<div class="card err"><p>{t("web_err_not_found")}</p>'
                           f'<a href="/"><button>[ {t("web_btn_home")} ]</button></a></div>'))

    def do_POST(self):
        if not self._local_only(): return
        if not self._require_token(): return
        p = urlparse(self.path).path
        if p == '/auth':   self._auth()
        elif p == '/up':
            if not self._authed():
                self._redirect(); return
            self._upload()
        else:
            self._ok(t("web_err_not_found").encode('utf-8'), TEXT_PLAIN)

    def _files(self):
        if not WEB_DIR.exists(): return []
        return sorted(
            [f for f in WEB_DIR.iterdir() if f.is_file()],
            key=lambda x: x.stat().st_mtime, reverse=True
        )

    def _auth(self):
        n = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(n).decode('utf-8', errors='ignore')
        pin = parse_qs(body).get('pin', [''])[0].strip()
        if pin == SESSION_PIN:
            _sessions.add(self.client_address[0])
            self._redirect()
        else:
            self._ok(_pin_page(error=True))

    def _serve(self, filename: str):
        filename = Path(filename).name
        fpath = WEB_DIR / filename
        if not fpath.exists() or not fpath.is_file():
            self._ok(_page("404", f'<div class="card err"><p>{t("web_err_file_not_found")}</p>'
                           f'<a href="/"><button>[ {t("web_btn_back")} ]</button></a></div>'))
            return
        mime = mimetypes.guess_type(str(fpath))[0] or "application/octet-stream"
        data = fpath.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def _delete(self, filename: str):
        filename = Path(filename).name
        fpath = WEB_DIR / filename
        try:
            if fpath.exists() and fpath.is_file():
                fpath.unlink()
        except Exception:
            pass
        self._redirect()

    def _upload(self):
        ct = self.headers.get('Content-Type', '')
        m  = re.search(r'boundary=([^\s;]+)', ct)
        if not m:
            self._ok(_page("ERR", f'<div class="card err"><p>{t("web_err_bad_request")}</p>'
                           f'<a href="/"><button>[ {t("web_btn_back")} ]</button></a></div>')); return
        boundary = ('--' + m.group(1)).encode()
        n = int(self.headers.get('Content-Length', 0))
        data = self.rfile.read(n)
        filename, fdata = _parse_mp(data, boundary)
        if not filename or fdata is None:
            self._ok(_page("ERR", f'<div class="card err"><p>{t("web_err_no_file")}</p>'
                           f'<a href="/"><button>[ {t("web_btn_back")} ]</button></a></div>')); return
        filename = Path(filename).name
        from core.transfer import check_file_allowed
        allowed, _reason = check_file_allowed(Path(filename))
        if not allowed:
            self._ok(_page("BLOCKED",
                f'<div class="card err"><p>{t("web_err_file_blocked")}</p>'
                f'<a href="/"><button>[ {t("web_btn_back")} ]</button></a></div>')); return
        WEB_DIR.mkdir(parents=True, exist_ok=True)
        sp = _unique(WEB_DIR / filename)
        sp.write_bytes(fdata)
        sz = _fmt(len(fdata))
        print(t("web_print_received", name=sp.name, size=sz))
        body = (
            f'<h2>// {t("web_transmit_complete")}</h2>'
            '<div class="card">'
            f'<p class="ok">&#x2714; {t("web_file_received")}</p>'
            f'<p>&gt; {html.escape(sp.name)}</p>'
            f'<p>&gt; {sz}</p>'
            f'<a href="/"><button>[ {t("web_btn_back")} ]</button></a>'
            '</div>'
        )
        self._ok(_page("OK", body))

# ─────────────────────────────────────────────
#  Multipart parser
# ─────────────────────────────────────────────

def _parse_mp(data: bytes, boundary: bytes):
    for part in data.split(boundary):
        if b'filename=' not in part: continue
        m = re.search(rb'filename="([^"]+)"', part) or re.search(rb'filename=([^\r\n;]+)', part)
        if not m: continue
        fname = m.group(1).decode('utf-8', errors='replace').strip()
        sep = part.find(b'\r\n\r\n')
        if sep == -1:
            sep = part.find(b'\n\n')
            if sep == -1: continue
            fdata = part[sep+2:]
        else:
            fdata = part[sep+4:]
        fdata = fdata.rstrip(b'\r\n--')
        return fname, fdata
    return None, None

def _unique(p: Path) -> Path:
    if not p.exists(): return p
    i = 1
    while True:
        c = p.parent / f"{p.stem}_{i}{p.suffix}"
        if not c.exists(): return c
        i += 1

# ─────────────────────────────────────────────
#  Start / stop
# ─────────────────────────────────────────────

def _clear_web_dir():
    """Deletes every file in the web-transfer folder (not the P2P downloads)."""
    try:
        if WEB_DIR.exists():
            for f in WEB_DIR.iterdir():
                if f.is_file():
                    try:
                        f.unlink()
                    except Exception:
                        pass
    except Exception:
        pass

def start_web_server(chosen_ip: str = None, port: int = WEB_PORT,
                     session_token: str = None,
                     display_ips: list = None,
                     ssl_context: ssl.SSLContext = None,
                     scheme: str = "http") -> dict:
    global SESSION_PIN, SESSION_TOKEN, _server_ref, _sessions, _token_sessions
    display_ips = display_ips or get_all_local_ips()
    _sessions = set()
    _token_sessions = set()
    WEB_DIR.mkdir(parents=True, exist_ok=True)
    _clear_web_dir()  # start every session with a clean folder
    local_ip = _select_web_ip(chosen_ip, display_ips)
    if not local_ip:
        requested_ip = chosen_ip or get_local_ip()
        return {'ok': False, 'msg': t("web_err_not_local_ip", ip=requested_ip)}
    SESSION_PIN = ''.join(str(secrets.randbelow(10)) for _ in range(6))
    SESSION_TOKEN = session_token or secrets.token_urlsafe(32)
    for p in [port, port+1, port+2]:
        try:
            _server_ref = _start_http_server(local_ip, p, ssl_context)
            urls = _web_urls(display_ips, local_ip, p, scheme)
            return _web_start_result(urls, local_ip, p)
        except OSError:
            continue
    return {'ok': False, 'msg': t("web_err_bind_port", port=port)}


def _select_web_ip(chosen_ip: str, display_ips: list) -> Optional[str]:
    local_ip = chosen_ip or (display_ips[0] if display_ips else get_local_ip())
    if _is_local(local_ip):
        return local_ip
    return next((candidate for candidate in display_ips if _is_local(candidate)), None)


def _start_http_server(local_ip: str, port: int,
                       ssl_context: ssl.SSLContext = None) -> HTTPServer:
    srv = HTTPServer((local_ip, port), _Handler)
    if ssl_context:
        srv.socket = ssl_context.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True,
                     name="WebServer").start()
    return srv


def _web_urls(display_ips: list, local_ip: str, port: int, scheme: str) -> list:
    urls = [f"{scheme}://{ip}:{port}/?token={SESSION_TOKEN}"
            for ip in display_ips if _is_local(ip)]
    return urls or [f"{scheme}://{local_ip}:{port}/?token={SESSION_TOKEN}"]


def _web_start_result(urls: list, local_ip: str, port: int) -> dict:
    return {'ok': True, 'url': urls[0], 'urls': urls,
            'pin': SESSION_PIN, 'ip': local_ip, 'port': port}

def stop_web_server():
    global SESSION_PIN, SESSION_TOKEN, _server_ref, _sessions, _token_sessions
    if _server_ref:
        _server_ref.shutdown()
        _server_ref.server_close()
        _server_ref = None
    SESSION_PIN = ""
    SESSION_TOKEN = ""
    _sessions = set()
    _token_sessions = set()
    _clear_web_dir()  # wipe the web-transfer folder when the session ends

def is_running() -> bool:
    return _server_ref is not None

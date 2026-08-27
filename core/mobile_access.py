#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Helpers for FastFile Mobile Web access modes."""

import json
import ipaddress
import re
import secrets
import shutil
import ssl
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import urlencode


VIRTUAL_INTERFACE_MARKERS = (
    "radmin",
    "virtualbox",
    "vmware",
    "host-only",
    "loopback",
    "docker",
    "hyper-v",
    "vethernet",
    "tailscale",
    "zerotier",
)

ZEROTIER_NETWORK_ID_RE = re.compile(r"^[0-9a-fA-F]{16}$")
MOBILE_CERT_DIR = Path.home() / ".fastfile" / "mobile_certs"
MOBILE_CERT_NAME = "mobile_web"


def generate_session_token() -> str:
    """Generate a strong temporary Mobile Web bearer token."""
    return secrets.token_urlsafe(32)


def mobile_url(ip: str, port: int, token: str) -> str:
    return f"https://{ip}:{port}/?{urlencode({'token': token})}"


def generate_mobile_qr(url: str) -> bool:
    """Print a terminal QR code for the URL when qrcode is installed."""
    try:
        import qrcode
    except ImportError:
        return False

    qr = qrcode.QRCode(border=1)
    qr.add_data(url)
    qr.make(fit=True)
    qr.print_ascii(invert=True)
    return True


def detect_local_interfaces(limit: int = 3) -> list:
    """Return useful LAN interfaces for phones on the same local network."""
    interfaces = [
        item for item in _interface_ipv4s()
        if _is_local_lan_ip(item["ip"]) and not _is_virtual_interface(item["name"])
        and not _is_known_host_only_ip(item["ip"])
    ]
    return _dedupe_and_sort(interfaces)[:limit]


def detect_zerotier(network_id: Optional[str] = None) -> dict:
    """Detect ZeroTier CLI/network/IP without attempting installation."""
    network_id = _normalize_zerotier_network_id(network_id or "")
    cli = _zerotier_cli()
    if not cli:
        return _zt_result(False, False, network_id, "", "not_detected")

    info = _zerotier_info(cli)
    if not info["active"]:
        return _zt_result(True, False, network_id, "", "service_stopped")

    if not network_id:
        return _zt_result(True, False, "", "", "no_network_configured")

    if not validate_zerotier_network_id(network_id):
        return _zt_result(True, False, network_id, "", "invalid_network_id")

    networks = _zerotier_networks(cli)
    selected = _find_zerotier_network(networks, network_id)
    if selected:
        status = _zerotier_network_status(selected)
        return _zt_result(True, status == "connected", selected.get("id", network_id),
                          selected.get("ip", ""), status)

    return _zt_result(True, False, network_id, "", "not_joined")


def get_zerotier_ip(network_id: Optional[str] = None) -> str:
    return detect_zerotier(network_id).get("ip", "")


def validate_zerotier_network_id(network_id: str) -> bool:
    return bool(ZEROTIER_NETWORK_ID_RE.fullmatch((network_id or "").strip()))


def join_zerotier_network(network_id: str) -> dict:
    network_id = _normalize_zerotier_network_id(network_id)
    if not validate_zerotier_network_id(network_id):
        return _zt_command_result(False, "invalid_network_id", "Network ID invalida.")
    cli = _zerotier_cli()
    if not cli:
        return _zt_command_result(False, "not_detected", "ZeroTier nao foi detectado.")
    if not _zerotier_info(cli)["active"]:
        return _zt_command_result(False, "service_stopped", "Servico ZeroTier parado.")

    result = _run_zerotier_command(cli, ["join", network_id])
    if result["returncode"] != 0:
        return _zt_command_result(False, "command_failed", _zt_error_message(result))
    return _zt_command_result(True, "joined", "Rede ZeroTier adicionada.")


def leave_zerotier_network(network_id: str) -> dict:
    network_id = _normalize_zerotier_network_id(network_id)
    if not validate_zerotier_network_id(network_id):
        return _zt_command_result(False, "invalid_network_id", "Network ID invalida.")
    cli = _zerotier_cli()
    if not cli:
        return _zt_command_result(False, "not_detected", "ZeroTier nao foi detectado.")
    if not _zerotier_info(cli)["active"]:
        return _zt_command_result(False, "service_stopped", "Servico ZeroTier parado.")

    result = _run_zerotier_command(cli, ["leave", network_id])
    if result["returncode"] != 0:
        return _zt_command_result(False, "command_failed", _zt_error_message(result))
    return _zt_command_result(True, "left", "Rede ZeroTier removida.")


def start_mobile_server(ip: str, token: str, port: Optional[int] = None) -> dict:
    from core.local_web import start_web_server, WEB_PORT

    return start_web_server(
        chosen_ip=ip,
        port=port or WEB_PORT,
        session_token=token,
        display_ips=[ip],
        ssl_context=_mobile_ssl_context(),
        scheme="https",
    )


def _mobile_ssl_context() -> ssl.SSLContext:
    cert_path, key_path = _ensure_mobile_cert()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(str(cert_path), str(key_path))
    return ctx


def _ensure_mobile_cert() -> tuple:
    from cryptography import x509
    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509 import NameOID

    MOBILE_CERT_DIR.mkdir(parents=True, exist_ok=True)
    cert_path = MOBILE_CERT_DIR / f"{MOBILE_CERT_NAME}.crt"
    key_path = MOBILE_CERT_DIR / f"{MOBILE_CERT_NAME}.key"
    if cert_path.exists() and key_path.exists():
        return cert_path, key_path

    key = ec.generate_private_key(ec.SECP384R1(), default_backend())
    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, "FastFile Mobile Web"),
    ])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(secrets.randbits(159) or 1)
        .not_valid_before(now)
        .not_valid_after(now + timedelta(days=365))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
        .sign(key, hashes.SHA384(), default_backend())
    )
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption()
        )
    )
    try:
        key_path.chmod(0o600)
    except OSError:
        pass
    return cert_path, key_path


def _interface_ipv4s() -> list:
    items = _netifaces_ipv4s()
    if items:
        return items
    items = _ifaddr_ipv4s()
    if items:
        return items
    items = _system_ipv4s()
    if items:
        return items
    return _hostname_ipv4s()


def _netifaces_ipv4s() -> list:
    try:
        import netifaces
    except ImportError:
        return []

    items = []
    for iface in netifaces.interfaces():
        addrs = netifaces.ifaddresses(iface)
        for addr in addrs.get(netifaces.AF_INET, []):
            ip = addr.get("addr", "")
            if _is_usable_ipv4(ip):
                items.append({"name": iface, "ip": ip})
    return items


def _ifaddr_ipv4s() -> list:
    try:
        import ifaddr
    except ImportError:
        return []

    items = []
    for adapter in ifaddr.get_adapters():
        for adapter_ip in adapter.ips:
            if adapter_ip.is_IPv4 and _is_usable_ipv4(str(adapter_ip.ip)):
                items.append({"name": adapter.nice_name, "ip": str(adapter_ip.ip)})
    return items


def _hostname_ipv4s() -> list:
    import socket

    items = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if _is_usable_ipv4(ip):
                items.append({"name": hostname, "ip": ip})
    except Exception:
        pass
    return items


def _system_ipv4s() -> list:
    items = _windows_ipconfig_ipv4s()
    if items:
        return items
    return _linux_ip_ipv4s()


def _windows_ipconfig_ipv4s() -> list:
    try:
        result = subprocess.run(
            ["ipconfig"],
            capture_output=True,
            text=True,
            timeout=4,
        )
    except Exception:
        return []
    if result.returncode != 0:
        return []

    items = []
    current_name = ""
    for line in result.stdout.splitlines():
        stripped = line.strip()
        if stripped.endswith(":") and not line.startswith(" "):
            current_name = stripped[:-1]
        if "IPv4" in stripped and ":" in stripped:
            ip = stripped.split(":", 1)[1].strip().split("(")[0].strip()
            if _is_usable_ipv4(ip):
                items.append({"name": current_name, "ip": ip})
    return items


def _linux_ip_ipv4s() -> list:
    try:
        result = subprocess.run(
            ["ip", "-o", "-4", "addr", "show"],
            capture_output=True,
            text=True,
            timeout=4,
        )
    except Exception:
        return []
    if result.returncode != 0:
        return []

    items = []
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 4:
            name = parts[1]
            ip = parts[3].split("/", 1)[0]
            if _is_usable_ipv4(ip):
                items.append({"name": name, "ip": ip})
    return items


def _is_usable_ipv4(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return (
        addr.version == 4
        and not addr.is_loopback
        and not addr.is_unspecified
        and not addr.is_link_local
        and not addr.is_multicast
    )


def _is_local_lan_ip(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    return (
        ip.startswith("192.168.")
        or ip.startswith("10.")
        or addr in ipaddress.ip_network("172.16.0.0/12")
    )


def _is_virtual_interface(name: str) -> bool:
    lowered = (name or "").lower()
    return any(marker in lowered for marker in VIRTUAL_INTERFACE_MARKERS)


def _is_known_host_only_ip(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    return addr in ipaddress.ip_network("192.168.56.0/24")


def _dedupe_and_sort(items: list) -> list:
    seen = set()
    unique = []
    for item in items:
        if item["ip"] not in seen:
            unique.append(item)
            seen.add(item["ip"])
    return sorted(unique, key=lambda item: _local_priority(item["ip"]))


def _local_priority(ip: str) -> tuple:
    addr = ipaddress.ip_address(ip)
    if ip.startswith("192.168."):
        return (0, ip)
    if ip.startswith("10."):
        return (1, ip)
    if addr in ipaddress.ip_network("172.16.0.0/12"):
        return (2, ip)
    return (3, ip)


def _zerotier_cli() -> Optional[str]:
    for name in ("zerotier-cli", "zerotier-cli.exe", "zerotier-cli.bat"):
        found = shutil.which(name)
        if found:
            return found

    for candidate in _zerotier_common_paths():
        if candidate.exists():
            return str(candidate)
    return None


def _zerotier_common_paths() -> list:
    return [
        Path(r"C:\Program Files (x86)\ZeroTier\One\zerotier-cli.bat"),
        Path(r"C:\Program Files\ZeroTier\One\zerotier-cli.bat"),
        Path("/usr/sbin/zerotier-cli"),
        Path("/usr/bin/zerotier-cli"),
    ]


def _zerotier_networks(cli: str) -> list:
    networks = _zerotier_networks_json(cli)
    if networks:
        return [item for item in networks if item.get("id")]
    return [item for item in _zerotier_networks_text(cli) if item.get("id")]


def _zerotier_info(cli: str) -> dict:
    result = _run_zerotier_command(cli, ["info"])
    output = f"{result['stdout']} {result['stderr']}".upper()
    active = result["returncode"] == 0 and "OFFLINE" not in output
    return {"active": active, "output": output}


def _run_zerotier_command(cli: str, args: list) -> dict:
    command = _zerotier_command(cli, args)
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=8,
        )
        return {
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
    except Exception as exc:
        return {"returncode": 1, "stdout": "", "stderr": str(exc)}


def _zerotier_command(cli: str, args: list) -> list:
    if cli.lower().endswith((".bat", ".cmd")):
        return ["cmd", "/c", cli, *args]
    return [cli, *args]


def _zerotier_networks_json(cli: str) -> list:
    result = _run_zerotier_command(cli, ["-j", "listnetworks"])
    if result["returncode"] != 0:
        return []
    try:
        data = json.loads(result["stdout"])
        if isinstance(data, dict):
            data = data.get("networks", [])
        if not isinstance(data, list):
            return []
        return [_normalize_zt_json_network(item) for item in data]
    except Exception:
        return []


def _normalize_zt_json_network(item: dict) -> dict:
    assigned = item.get("assignedAddresses") or []
    ip = _first_ipv4_from_assigned(assigned)
    return {
        "id": str(item.get("nwid") or item.get("id") or ""),
        "status": str(item.get("status") or "").upper(),
        "ip": ip,
    }


def _zerotier_networks_text(cli: str) -> list:
    result = _run_zerotier_command(cli, ["listnetworks"])
    if result["returncode"] != 0:
        return []
    return [_parse_zt_network_line(line) for line in result["stdout"].splitlines()]


def _parse_zt_network_line(line: str) -> dict:
    parts = line.split()
    if len(parts) < 3 or parts[0] != "200" or parts[1] != "listnetworks":
        return {"id": "", "status": "", "ip": ""}
    return {
        "id": parts[2],
        "status": line.upper(),
        "ip": _first_ipv4_from_assigned(parts),
    }


def _first_ipv4_from_assigned(values: list) -> str:
    for value in values:
        candidate = str(value).split("/")[0]
        try:
            addr = ipaddress.ip_address(candidate)
        except ValueError:
            continue
        if addr.version == 4 and _is_usable_ipv4(candidate):
            return candidate
    return ""


def _find_zerotier_network(networks: list, network_id: str) -> Optional[dict]:
    expected = _normalize_zerotier_network_id(network_id)
    for item in networks:
        if _normalize_zerotier_network_id(item.get("id", "")) == expected:
            return item
    return None


def _zerotier_network_status(network: dict) -> str:
    raw_status = network.get("status", "").upper()
    has_ip = bool(network.get("ip"))
    waiting_markers = ("ACCESS_DENIED", "REQUESTING", "DENIED", "PENDING", "WAITING")
    if any(marker in raw_status for marker in waiting_markers):
        return "awaiting_authorization"
    if "OK" in raw_status or "CONNECTED" in raw_status:
        return "connected" if has_ip else "connected_no_ip"
    return "disconnected"


def _normalize_zerotier_network_id(network_id: str) -> str:
    return (network_id or "").strip().lower()


def _zt_command_result(ok: bool, status: str, message: str) -> dict:
    return {"ok": ok, "status": status, "msg": message}


def _zt_error_message(result: dict) -> str:
    message = (result.get("stderr") or result.get("stdout") or "").strip()
    return message or "Comando ZeroTier falhou."


def _zt_result(available: bool, connected: bool, network_id: str,
               ip: str, status: str) -> dict:
    return {
        "available": available,
        "service_active": available and status != "service_stopped",
        "connected": connected and bool(ip),
        "network_id": network_id,
        "ip": ip,
        "status": status,
    }

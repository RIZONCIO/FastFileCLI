#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core/network.py - Servidor P2P, descoberta de peers e gestão de conexões
Usa TLS 1.3 com validação de fingerprint (mTLS) e proteção DoS.
"""

import json
import socket
import ssl
import hashlib
import ipaddress
import threading
import time
import struct
from typing import Dict, Optional, Callable

# Dependências opcionais
try:
    import netifaces
    NETIFACES_AVAILABLE = True
except ImportError:
    NETIFACES_AVAILABLE = False

try:
    import ifaddr
    IFADDR_AVAILABLE = True
except ImportError:
    IFADDR_AVAILABLE = False

try:
    from zeroconf import Zeroconf, ServiceInfo, ServiceBrowser, ServiceListener
    ZEROCONF_AVAILABLE = True
except ImportError:
    ZEROCONF_AVAILABLE = False
    ServiceListener = object



SERVICE_TYPE        = "_p2psec._tcp.local."
SERVICE_PORT        = 55771             
DISCOVERY_PORT      = SERVICE_PORT + 1337
BUFFER_SIZE         = 65536
PEER_TIMEOUT        = 120               
PING_INTERVAL       = 20                
MAX_MESSAGE_SIZE    = 64 * 1024 * 1024  
MAX_RAW_CHUNK_SIZE  = 10 * 1024 * 1024  




def get_local_ips() -> list:
    """Retorna lista de IPs locais — usa netifaces, ifaddr ou socket como fallback."""
    ips = _netifaces_local_ips()
    if not ips:
        ips = _ifaddr_local_ips()
    if not ips:
        ips = _hostname_ipv4s()
    return list(dict.fromkeys(ips))


def _netifaces_local_ips() -> list:
    if not NETIFACES_AVAILABLE:
        return []
    try:
        return [
            addr.get('addr', '')
            for iface in netifaces.interfaces()
            for addr in netifaces.ifaddresses(iface).get(netifaces.AF_INET, [])
            if _is_usable_ipv4(addr.get('addr', ''))
        ]
    except Exception:
        return []


def _ifaddr_local_ips() -> list:
    if not IFADDR_AVAILABLE:
        return []
    try:
        return [
            str(a.ip)
            for adapter in ifaddr.get_adapters()
            for a in adapter.ips
            if a.is_IPv4 and _is_usable_ipv4(str(a.ip))
        ]
    except Exception:
        return []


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


def _hostname_ipv4s() -> list:
    ips = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if _is_usable_ipv4(ip):
                ips.append(ip)
    except Exception:
        pass
    return ips


SUBNET_CLASS_B = "172.16.0.0/12"
SUBNET_CGNAT = "100.64.0.0/10"
SUBNET_HAMACHI_25 = "25.0.0.0/8"
SUBNET_HAMACHI_26 = "26.0.0.0/8"

def _ip_priority(ip: str) -> tuple:
    addr = ipaddress.ip_address(ip)
    if ip.startswith("192.168."):
        return (0, ip)
    if ip.startswith("10."):
        return (1, ip)
    if addr in ipaddress.ip_network(SUBNET_CLASS_B):
        return (2, ip)
    if addr in ipaddress.ip_network(SUBNET_CGNAT):
        return (3, ip)
    if addr in ipaddress.ip_network(SUBNET_HAMACHI_25):
        return (4, ip)
    if addr in ipaddress.ip_network(SUBNET_HAMACHI_26):
        return (5, ip)
    if addr.is_private:
        return (6, ip)
    return (7, ip)


def get_preferred_local_ips(limit: int = 3) -> list:
    """Retorna IPs reais priorizados para exibição/conexão local."""
    valid = [ip for ip in get_local_ips() if _is_usable_ipv4(ip)]
    return sorted(dict.fromkeys(valid), key=_ip_priority)[:limit]


class Peer:
    __slots__ = ('node_id', 'alias', 'ip', 'port', 'fingerprint', 'last_seen', 'latency_ms')

    def __init__(self, node_id: str, alias: str, ip: str, port: int,
                 fingerprint: str = "", last_seen: float = 0.0):
        self.node_id     = node_id
        self.alias       = alias
        self.ip          = ip
        self.port        = port
        self.fingerprint = fingerprint
        self.last_seen   = last_seen or time.time()
        self.latency_ms  = -1

    def is_alive(self) -> bool:
        return (time.time() - self.last_seen) < PEER_TIMEOUT

    def touch(self):
        self.last_seen = time.time()

    def to_dict(self) -> dict:
        return {
            'node_id':     self.node_id,
            'alias':       self.alias,
            'ip':          self.ip,
            'port':        self.port,
            'fingerprint': self.fingerprint,
        }

    @classmethod
    def from_dict(cls, d: dict) -> 'Peer':
        return cls(
            node_id=d['node_id'],
            alias=d.get('alias', 'unknown'),
            ip=d['ip'],
            port=d.get('port', SERVICE_PORT),
            fingerprint=d.get('fingerprint', ''),
        )




class _ZeroconfListener(ServiceListener):
    def __init__(self, registry: 'PeerRegistry', my_id: str):
        self.registry = registry
        self.my_id    = my_id

    def add_service(self, zc, type_, name):
        try:
            info = zc.get_service_info(type_, name)
            if not info or not info.properties:
                return
            nid = info.properties.get(b'nid', b'').decode()
            if nid and nid != self.my_id:
                alias = info.properties.get(b'alias', b'unknown').decode()
                fp    = info.properties.get(b'fp', b'').decode()
                port  = info.port
                if info.addresses:
                    ip = socket.inet_ntoa(info.addresses[0])
                    self.registry.add_or_update(Peer(nid, alias, ip, port, fp))
        except Exception:
            pass

    def remove_service(self, zc, type_, name):
        # Intentionally empty: stale peers expire through heartbeat timeout.
        return None

    def update_service(self, zc, type_, name):
        self.add_service(zc, type_, name)



class PeerRegistry:
    def __init__(self, on_new_peer: Optional[Callable] = None):
        self._peers: Dict[str, Peer] = {}
        self._lock   = threading.Lock()
        self._on_new = on_new_peer

    def add_or_update(self, peer: Peer):
        with self._lock:
            is_new = peer.node_id not in self._peers
            self._peers[peer.node_id] = peer
        if is_new and self._on_new:
            self._on_new(peer)

    def touch_by_id(self, node_id: str):
        """Atualiza last_seen de um peer existente (keepalive)"""
        with self._lock:
            if node_id in self._peers:
                self._peers[node_id].touch()

    def add_manual(self, ip: str, port: int, fingerprint: str = "") -> 'Peer':
        """
        Adiciona peer manualmente por IP:porta.
        Retorna o Peer criado com node_id temporário até handshake.
        """
        temp_id = f"manual-{ip.replace('.', '-')}-{port}"
        with self._lock:
            if temp_id in self._peers:
                return self._peers[temp_id]
        peer = Peer(temp_id, f"manual@{ip}", ip, port, fingerprint)
        self.add_or_update(peer)
        return peer

    def get(self, node_id: str) -> Optional[Peer]:
        with self._lock:
            return self._peers.get(node_id)

    def all_alive(self) -> list:
        with self._lock:
            return [p for p in self._peers.values() if p.is_alive()]

    def prune(self) -> int:
        with self._lock:
            dead = [k for k, p in self._peers.items() if not p.is_alive()]
            for k in dead:
                del self._peers[k]
        return len(dead)

    def count(self) -> int:
        return len(self.all_alive())



class P2PServer:
    """
    Servidor TCP com TLS 1.3.
    Cada conexão aceita é despachada para um handler em thread separada.
    """

    def __init__(self, node_id: str, ssl_ctx: ssl.SSLContext,
                 connection_handler: Callable, port: int = SERVICE_PORT):
        self.node_id  = node_id
        self.ssl_ctx  = ssl_ctx
        self.handler  = connection_handler
        self.port     = port
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._sock    = None

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._serve, daemon=True, name="P2PServer")
        self._thread.start()

    def stop(self):
        self._running = False
        if self._sock:
            try:
                self._sock.close()
            except Exception:
                pass

    def _serve(self):
        self._sock = self._bind_server_socket()
        if not self._sock:
            return

        while self._running:
            try:
                client_raw, addr = self._sock.accept()
                self._handle_client(client_raw, addr)
            except socket.timeout:
                continue
            except OSError:
                break

    def _bind_server_socket(self):
        for attempt_port in [self.port, self.port + 1, self.port + 2]:
            raw = None
            try:
                raw = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                raw.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                raw.settimeout(1.0)
                raw.bind(('0.0.0.0', attempt_port))
                raw.listen(10)
                self.port = attempt_port
                return raw
            except OSError:
                if raw:
                    raw.close()
        return None

    def _handle_client(self, client_raw, addr):
        client_tls = None
        try:
            client_tls = self.ssl_ctx.wrap_socket(client_raw, server_side=True)
            t = threading.Thread(
                target=self.handler,
                args=(client_tls, addr),
                daemon=True
            )
            t.start()
        except Exception:
            try:
                (client_tls or client_raw).close()
            except Exception:
                pass


# ─────────────────────────────────────────────
#  Gerenciador de Descoberta
# ─────────────────────────────────────────────

class DiscoveryManager:
    """
    Gerencia descoberta de peers via Zeroconf (mDNS) ou broadcast UDP.
    Inclui heartbeat UDP permanente para manter peers vivos.
    """

    def __init__(self, node_id: str, alias: str, fingerprint: str,
                 registry: PeerRegistry, port: int):
        self.node_id     = node_id
        self.alias       = alias
        self.fingerprint = fingerprint
        self.registry    = registry
        self.port        = port
        self._running    = False
        self._zc         = None
        self._sinfo      = None

    def start(self) -> str:
        self._running = True
        threading.Thread(target=self._heartbeat_loop, daemon=True, name="Heartbeat").start()
        
        if ZEROCONF_AVAILABLE:
            return self._start_zeroconf()
        else:
            return self._start_broadcast()

    def stop(self):
        self._running = False
        if self._zc and self._sinfo:
            try:
                self._zc.unregister_service(self._sinfo)
                self._zc.close()
            except Exception:
                pass

    def _heartbeat_loop(self):
        HBEAT_PORT = DISCOVERY_PORT + 1
        threading.Thread(
            target=self._heartbeat_listener,
            args=(HBEAT_PORT,),
            daemon=True,
            name="HbeatListen"
        ).start()
        self._send_heartbeats(HBEAT_PORT)

    def _heartbeat_listener(self, hbeat_port: int):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(('', hbeat_port))
            s.settimeout(1.0)
            try:
                self._heartbeat_receive_loop(s)
            finally:
                s.close()
        except Exception:
            pass

    def _heartbeat_receive_loop(self, sock):
        while self._running:
            try:
                data, addr = sock.recvfrom(512)
                self._handle_heartbeat(data, addr, sock)
            except (socket.timeout, json.JSONDecodeError):
                pass
            except Exception:
                pass

    def _send_heartbeats(self, hbeat_port: int):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                self._heartbeat_send_loop(s, hbeat_port)
            finally:
                s.close()
        except Exception:
            pass

    def _heartbeat_send_loop(self, sock, hbeat_port: int):
        ping_data = self._heartbeat_payload('ping')
        while self._running:
            for peer in self.registry.all_alive():
                try:
                    sock.sendto(ping_data, (peer.ip, hbeat_port))
                except Exception:
                    pass
            time.sleep(PING_INTERVAL)

    def _handle_heartbeat(self, data: bytes, addr, sock):
        msg = json.loads(data.decode())
        nid = msg.get('nid', '')
        if not nid or nid == self.node_id:
            return
        self.registry.touch_by_id(nid)
        if not self.registry.get(nid):
            self.registry.add_or_update(
                Peer(
                    nid,
                    msg.get('alias', 'unknown'),
                    addr[0],
                    msg.get('port', SERVICE_PORT),
                    msg.get('fp', ''),
                )
            )
        sock.sendto(self._heartbeat_payload('pong'), addr)

    def _heartbeat_payload(self, msg_type: str) -> bytes:
        return json.dumps({
            'nid': self.node_id,
            'alias': self.alias,
            'fp': self.fingerprint,
            'port': self.port,
            'type': msg_type,
        }).encode()

    def _start_zeroconf(self) -> str:
        try:
            self._zc = Zeroconf()
            ips = get_local_ips()
            addrs = []
            for ip in ips:
                if ip != '127.0.0.1':
                    try:
                        addrs.append(socket.inet_aton(ip))
                    except Exception:
                        pass
            if not addrs:
                addrs = [socket.inet_aton('127.0.0.1')]

            self._sinfo = ServiceInfo(
                SERVICE_TYPE,
                f"{self.node_id}.{SERVICE_TYPE}",
                addresses=addrs,
                port=self.port,
                properties={
                    b'nid':   self.node_id.encode(),
                    b'alias': self.alias.encode(),
                    b'fp':    self.fingerprint.encode(),
                },
            )
            self._zc.register_service(self._sinfo)
            listener = _ZeroconfListener(self.registry, self.node_id)
            ServiceBrowser(self._zc, SERVICE_TYPE, listener)
            return "zeroconf"
        except Exception:
            return self._start_broadcast()

    def _start_broadcast(self) -> str:
        ips = get_local_ips()
        my_ip = ips[0] if ips else "0.0.0.0"
        announce_data = self._broadcast_payload(my_ip)
        threading.Thread(target=self._broadcast_listener, daemon=True, name="BcastListen").start()
        threading.Thread(
            target=self._broadcast_announcer,
            args=(announce_data,),
            daemon=True,
            name="BcastAnn",
        ).start()
        return "broadcast"

    def _broadcast_payload(self, my_ip: str) -> bytes:
        return json.dumps({
            'type': 'ann',
            'nid': self.node_id,
            'alias': self.alias,
            'fp': self.fingerprint,
            'ip': my_ip,
            'port': self.port,
        }).encode()

    def _broadcast_listener(self):
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.bind(('', DISCOVERY_PORT))
            sock.settimeout(1.0)
            try:
                self._broadcast_receive_loop(sock)
            finally:
                sock.close()
        except Exception:
            pass

    def _broadcast_receive_loop(self, sock):
        while self._running:
            try:
                data, addr = sock.recvfrom(2048)
                self._handle_broadcast_announcement(data, addr)
            except (socket.timeout, json.JSONDecodeError):
                pass
            except Exception:
                pass

    def _handle_broadcast_announcement(self, data: bytes, addr):
        msg = json.loads(data.decode())
        if msg.get('nid') == self.node_id or msg.get('type') != 'ann':
            return
        peer = Peer(
            msg['nid'],
            msg.get('alias', 'unknown'),
            msg.get('ip', addr[0]),
            msg.get('port', SERVICE_PORT),
            msg.get('fp', ''),
        )
        self.registry.add_or_update(peer)

    def _broadcast_announcer(self, announce_data: bytes):
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            try:
                while self._running:
                    try:
                        sock.sendto(announce_data, ('255.255.255.255', DISCOVERY_PORT))
                    except Exception:
                        pass
                    time.sleep(5)
            finally:
                sock.close()
        except Exception:
            pass


# ─────────────────────────────────────────────
#  Utilitários de conexão de saída
# ─────────────────────────────────────────────

def connect_to_peer(peer: Peer, ssl_ctx: ssl.SSLContext,
                    timeout: float = 10.0) -> ssl.SSLSocket:
    """
    Abre conexão TLS 1.3 com o peer e verifica fingerprint com SHA-256 completo.
    Levanta exceção se falhar.
    """
    pinned_ctx, server_hostname = _pinned_client_context(peer, ssl_ctx, timeout)
    raw = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    raw.settimeout(timeout)
    try:
        raw.connect((peer.ip, peer.port))
        tls_sock = pinned_ctx.wrap_socket(raw, server_hostname=server_hostname)

        cert_der = tls_sock.getpeercert(binary_form=True)
        actual_fp = _cert_fingerprint(cert_der)
        expected_fp = _normalize_fingerprint(peer.fingerprint)
        if actual_fp != expected_fp:
            tls_sock.close()
            raise ConnectionError(f"TLS Fingerprint mismatch! Expected {expected_fp}, got {actual_fp}")
                
        return tls_sock
    except Exception:
        raw.close()
        raise


def _normalize_fingerprint(fingerprint: str) -> str:
    return fingerprint.replace(":", "").replace(" ", "").upper()


def _cert_fingerprint(cert_der: bytes) -> str:
    return hashlib.sha256(cert_der).hexdigest().upper()


def _pinned_client_context(peer: Peer, base_ctx: ssl.SSLContext,
                           timeout: float) -> tuple:
    expected_fp = _normalize_fingerprint(peer.fingerprint)
    if not expected_fp:
        raise ConnectionError("Peer fingerprint unavailable; pair again or wait for discovery.")

    cert_pem = ssl.get_server_certificate((peer.ip, peer.port), timeout=timeout)
    cert_der = ssl.PEM_cert_to_DER_cert(cert_pem)
    actual_fp = _cert_fingerprint(cert_der)
    if actual_fp != expected_fp:
        raise ConnectionError(f"TLS Fingerprint mismatch! Expected {expected_fp}, got {actual_fp}")

    ctx = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cadata=cert_pem)
    ctx.check_hostname = True
    ctx.minimum_version = base_ctx.minimum_version
    return ctx, _cert_hostname(cert_pem, peer)


def _cert_hostname(cert_pem: str, peer: Peer) -> str:
    return _cert_common_name(cert_pem) or peer.node_id


def _cert_common_name(cert_pem: str) -> str:
    try:
        from cryptography import x509
        from cryptography.x509.oid import NameOID
        cert = x509.load_pem_x509_certificate(cert_pem.encode())
        attrs = cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
        return attrs[0].value if attrs else ""
    except Exception:
        return ""


def send_message(sock: ssl.SSLSocket, msg: dict):
    """Envia mensagem JSON com prefixo de tamanho (4 bytes big-endian)"""
    data = json.dumps(msg).encode('utf-8')
    sock.sendall(struct.pack(">I", len(data)) + data)


def recv_message(sock: ssl.SSLSocket, timeout: float = 30.0) -> dict:
    """Recebe mensagem JSON com prefixo de tamanho e proteção de buffer"""
    sock.settimeout(timeout)
    header = _recv_exact(sock, 4)
    length = struct.unpack(">I", header)[0]
    if length > MAX_MESSAGE_SIZE:
        raise ValueError(f"Mensagem excedeu o tamanho máximo: {length} bytes")
    data = _recv_exact(sock, length)
    return json.loads(data.decode('utf-8'))


def send_raw_chunk(sock: ssl.SSLSocket, data: bytes):
    """Envia bloco raw com prefixo de tamanho"""
    sock.sendall(struct.pack(">I", len(data)) + data)


def recv_raw_chunk(sock: ssl.SSLSocket) -> bytes:
    header = _recv_exact(sock, 4)
    length = struct.unpack(">I", header)[0]
    if length > MAX_RAW_CHUNK_SIZE:
        raise ValueError(f"Tamanho do chunk excede o limite: {length} bytes")
    return _recv_exact(sock, length)


def _recv_exact(sock, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("Conexão encerrada pelo peer")
        buf.extend(chunk)
    return bytes(buf)

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core/transfer.py - Motor de transferência de arquivos
Suporta envio único e envio em lote (batch).
Protocolo: handshake JSON → chunks encriptados → confirmação HMAC.
Com suporte a retomada (resume) de transferências interrompidas.
Sem limites de tamanho e bloqueio apenas de arquivos sensíveis.
"""

import os
import ssl
import zlib
import threading
import time
import secrets
import struct
import hashlib
from pathlib import Path
from typing import List, Optional, Callable, Tuple

from core.network import (
    Peer, send_message, recv_message,
    send_raw_chunk, recv_raw_chunk,
    connect_to_peer
)
from core.crypto import (
    FileEncryptor, derive_session_key,
    compute_file_hmac, verify_file_hmac
)
from core.settings import get_setting



CHUNK_SIZE = 256 * 1024           # 256 KB de chunk de envio

DOWNLOADS_DIR = Path.home() / ".fastfile" / "downloads"
DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
PARTIAL_DIR = DOWNLOADS_DIR / ".partial"
PARTIAL_DIR.mkdir(exist_ok=True)

# Extensões de arquivos considerados sensíveis (bloqueados)
# Podem conter credenciais, chaves, dados críticos
SENSITIVE_EXTENSIONS = {
    '.env', '.env.local', '.env.production', '.env.development',
    '.pem', '.key', '.crt', '.csr', '.p12', '.pfx', '.p8', '.p7b',
    '.jwt', '.token', '.secret', '.keychain', '.pwd', '.password',
    '.credentials', '.kdbx', '.kdb', '.gpg', '.gnupg', '.asc',
    '.keytab', '.keystore', '.jks', '.truststore',
    '.db', '.sqlite', '.sqlite3', '.db3', '.sdb', '.fdb',
    '.mdb', '.accdb', '.ldb', '.sqlitedb',
    '.conf', '.config', '.cfg', '.ini', '.properties',
    '.yaml', '.yml', '.toml', '.json',
    '.log', '.history', '.bash_history', '.zsh_history',
    '.rdp', '.vnc', '.rdg', '.remmina',
    '.ppk', '.id_rsa', '.id_dsa', '.ssh',
    '.gpgkey', '.kubeconfig', '.k8s', '.helm',
    '.terraform', '.tfstate', '.pkl', '.pickle',
    '.dump', '.backup', '.api_key', '.cert',
}

def check_file_allowed(filepath: Path) -> tuple:
    """
    Verifica se o arquivo pode ser enviado.
    Retorna (allowed, mensagem) onde allowed é booleano.
    Apenas arquivos com extensão sensível são bloqueados.
    """
    ext = filepath.suffix.lower()
    if ext in SENSITIVE_EXTENSIONS:
        return False, (
            f"File extension '{ext}' is considered sensitive and blocked.\n"
            "  This is to protect credentials, keys, or critical data."
        )
    return True, None

# ─────────────────────────────────────────────
#  Funções auxiliares para hash e parcial
# ─────────────────────────────────────────────

def compute_file_sha256(filepath: Path) -> str:
    """Calcula SHA256 de um arquivo."""
    sha = hashlib.sha256()
    with open(filepath, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            sha.update(chunk)
    return sha.hexdigest()

def partial_file_path(filename: str) -> Path:
    """Caminho para o arquivo parcial (dentro de .partial)."""
    return PARTIAL_DIR / f"{filename}.partial"

def clean_old_partials(max_age_seconds: int = 86400):
    """Remove arquivos parciais com mais de X segundos (opcional)."""
    now = time.time()
    for p in PARTIAL_DIR.glob("*.partial"):
        if now - p.stat().st_mtime > max_age_seconds:
            try:
                p.unlink()
            except Exception:
                pass


# ─────────────────────────────────────────────
#  Callbacks de progresso
# ─────────────────────────────────────────────

class TransferProgress:
    """
    Barra de progresso limpa, com suporte a retomada (initial_done).
    """

    def __init__(self, filename: str, total: int, direction: str = "↑",
                 file_index: int = 0, file_count: int = 1,
                 initial_done: int = 0):
        self.filename   = filename
        self.total      = total
        self.direction  = direction
        self.file_index = file_index   # 0-based
        self.file_count = file_count
        self.done       = initial_done
        self._start     = time.time()
        self._lock      = threading.Lock()
        self._printed   = False

        # Print header once before the bar
        counter = f"[{file_index+1}/{file_count}]" if file_count > 1 else ""
        label   = f"{direction} {counter} {filename[:28]}"
        if initial_done > 0:
            label += " (resume)"
        print(f"\n  {label}")

    def update(self, n_bytes: int):
        with self._lock:
            self.done += n_bytes
        self._draw()

    def _draw(self):
        if self.total <= 0:
            return
        pct     = min(100.0, self.done / self.total * 100)
        filled  = int(pct / 3.34)        # 30 chars wide bar
        bar     = "█" * filled + "░" * (30 - filled)
        elapsed = time.time() - self._start + 1e-9
        speed   = self.done / elapsed
        eta     = max(0, (self.total - self.done) / speed) if speed > 0 else 0
        print(
            f"\r  |{bar}| {pct:5.1f}%  {self._fmt(speed)}  ETA {eta:3.0f}s   ",
            end='', flush=True
        )
        self._printed = True

    def finish(self, success: bool = True):
        if success:
            elapsed = time.time() - self._start + 1e-9
            speed   = self.total / elapsed
            print(f"\r  {'█'*30}  100%  {self._fmt(speed)}  ✔ OK          ")
        else:
            print(f"\r  {'░'*30}  FAILED                              ")

    @staticmethod
    def _fmt(bps: float) -> str:
        if bps >= 1024**2: return f"{bps/1024**2:5.1f} MB/s"
        if bps >= 1024:    return f"{bps/1024:5.1f} KB/s"
        return f"{bps:5.0f}  B/s"


# ─────────────────────────────────────────────
#  Resultado de transferência
# ─────────────────────────────────────────────

class TransferResult:
    """
    Resultado imediato de uma transferência.
    Não é armazenado em disco nem em memória persistente.
    """
    __slots__ = ('filename', 'size', 'success', 'peer_alias', 'direction',
                 'resumed')

    def __init__(self, filename: str, size: int, success: bool,
                 peer_alias: str = '', direction: str = 'sent',
                 resumed: bool = False):
        self.filename   = filename
        self.size       = size
        self.success    = success
        self.peer_alias = peer_alias
        self.direction  = direction
        self.resumed    = resumed

    def display(self) -> str:
        mark  = "✔" if self.success else "✘"
        sz    = self._fmt(self.size)
        arrow = "📤" if self.direction == 'sent' else "📥"
        extra = " (resumed)" if self.resumed else ""
        return f"  {mark} {arrow} {self.filename}  ({sz}){extra}"

    @staticmethod
    def _fmt(n: int) -> str:
        if n >= 1024**2:
            return f"{n/1024**2:.1f} MB"
        if n >= 1024:
            return f"{n/1024:.1f} KB"
        return f"{n} B"


# Alias para compatibilidade
TransferRecord = TransferResult


def _encrypt_and_send(sock: ssl.SSLSocket, src_path: Path,
                      encryptor: FileEncryptor,
                      progress: Optional[TransferProgress],
                      offset: int = 0):
    """
    Lê src_path a partir de 'offset', COMPRIME (zlib nível 6), encripta
    com AES-256-GCM e envia.
    """
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    aesgcm = AESGCM(encryptor.key)

    with open(src_path, 'rb') as f:
        if offset > 0:
            f.seek(offset)
        idx = 0
        while True:
            plaintext = f.read(CHUNK_SIZE)
            if not plaintext:
                break
            compressed = zlib.compress(plaintext, level=6)
            payload = struct.pack(">I", len(plaintext)) + compressed
            nonce = secrets.token_bytes(4) + idx.to_bytes(8, 'big')
            ct    = aesgcm.encrypt(nonce, payload, None)
            chunk = nonce + struct.pack(">I", len(ct)) + ct
            send_raw_chunk(sock, chunk)
            idx += 1
            if progress:
                progress.update(len(plaintext))

    send_raw_chunk(sock, b'')   # fim de stream


def _recv_and_decrypt(sock: ssl.SSLSocket, dst_path: Path,
                      encryptor: FileEncryptor,
                      progress: Optional[TransferProgress],
                      offset: int = 0):
    """
    Recebe chunks encriptados, decripta, DESCOMPRIME e grava no arquivo.
    Se offset > 0, abre em modo append ('ab').
    """
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    aesgcm = AESGCM(encryptor.key)

    mode = 'ab' if offset > 0 else 'wb'
    with open(dst_path, mode) as f:
        while True:
            raw = recv_raw_chunk(sock)
            if raw == b'':
                break
            nonce  = raw[:12]
            ct_len = struct.unpack(">I", raw[12:16])[0]
            ct     = raw[16:16 + ct_len]
            payload = aesgcm.decrypt(nonce, ct, None)
            orig_len   = struct.unpack(">I", payload[:4])[0]
            compressed = payload[4:]
            plain = zlib.decompress(compressed)
            if len(plain) != orig_len:
                raise ValueError("Decompressed chunk length mismatch")
            f.write(plain)
            if progress:
                progress.update(len(plain))



class FileSender:

    def __init__(self, my_id: str, ssl_ctx: ssl.SSLContext, my_alias: str = '',
                 my_fingerprint: str = ''):
        self.my_id          = my_id
        self.my_alias       = my_alias
        self.my_fingerprint = my_fingerprint
        self.ssl_ctx        = ssl_ctx

    def send_clipboard(self, peer: Peer, text: str) -> bool:
        try:
            sock = connect_to_peer(peer, self.ssl_ctx)
        except Exception as e:
            print(f"  ✘ Connection failed: {e}")
            return False

        try:
            send_message(sock, {
                'type': 'clipboard',
                'text': text,
                'sender_id': self.my_id,
                'sender_alias': self.my_alias,
            })
            resp = recv_message(sock, timeout=10.0)
            return resp.get('type') == 'ok'
        except Exception:
            return False
        finally:
            try:
                sock.close()
            except Exception:
                pass

    def send_single(self, peer: Peer, filepath: Path,
                    on_progress: bool = True) -> TransferResult:
        return self._send_batch(peer, [filepath], on_progress)[0]

    def send_batch(self, peer: Peer, filepaths: List[Path],
                   on_progress: bool = True) -> List[TransferResult]:
        return self._send_batch(peer, filepaths, on_progress)

    def _send_batch(self, peer: Peer, filepaths: List[Path],
                    on_progress: bool) -> List[TransferResult]:
        valid, records = self._validate_outgoing_files(peer, filepaths)
        if not valid:
            return records

        try:
            sock = connect_to_peer(peer, self.ssl_ctx)
        except Exception as e:
            print(f"  ✘ Connection failed: {e}")
            records.extend(self._failed_records(peer, valid))
            return records

        try:
            batch_id = secrets.token_hex(8)
            for idx, fp in enumerate(valid):
                records.append(
                    self._send_one_file(sock, peer, fp, batch_id, idx, len(valid), on_progress)
                )

        finally:
            try:
                sock.close()
            except Exception:
                pass

        return records

    def _validate_outgoing_files(self, peer: Peer,
                                 filepaths: List[Path]) -> Tuple[List[Path], List[TransferResult]]:
        valid = []
        records = []
        for raw_path in filepaths:
            fp = Path(raw_path)
            error_msg = self._file_validation_error(fp)
            if error_msg:
                print(f"  ✘ {error_msg}")
                size = fp.stat().st_size if fp.exists() and fp.is_file() else 0
                records.append(TransferResult(fp.name, size, False, peer.alias, 'sent'))
            else:
                valid.append(fp)
        return valid, records

    @staticmethod
    def _file_validation_error(filepath: Path) -> Optional[str]:
        if not filepath.exists():
            return f"File not found: {filepath}"
        if not filepath.is_file():
            return f"Not a file: {filepath}"
        allowed, msg = check_file_allowed(filepath)
        return None if allowed else msg

    @staticmethod
    def _failed_records(peer: Peer, filepaths: List[Path]) -> List[TransferResult]:
        return [
            TransferResult(fp.name, fp.stat().st_size, False, peer.alias, 'sent')
            for fp in filepaths
        ]

    def _build_offer(self, fp: Path, batch_id: str, file_index: int,
                     file_count: int, hmac_key: bytes, salt: bytes) -> dict:
        return {
            'type': 'offer',
            'batch_id': batch_id,
            'file_index': file_index,
            'file_count': file_count,
            'filename': fp.name,
            'size': fp.stat().st_size,
            'hmac_key': hmac_key.hex(),
            'salt': salt.hex(),
            'file_hash': compute_file_sha256(fp),
            'sender_id': self.my_id,
            'sender_alias': self.my_alias,
            'sender_fp': self.my_fingerprint,
            'compressed': True,
        }

    def _send_one_file(self, sock: ssl.SSLSocket, peer: Peer, fp: Path,
                       batch_id: str, file_index: int, file_count: int,
                       on_progress: bool) -> TransferResult:
        filesize = fp.stat().st_size
        salt = secrets.token_bytes(32)
        hmac_key = secrets.token_bytes(32)
        encryptor = FileEncryptor(derive_session_key(hmac_key, salt))

        send_message(sock, self._build_offer(fp, batch_id, file_index, file_count, hmac_key, salt))
        can_send, offset, resumed = self._read_offer_response(sock, filesize)
        if not can_send:
            return TransferResult(fp.name, filesize, False, peer.alias, 'sent')

        prog = self._progress(fp.name, filesize, file_index, file_count, offset, on_progress)
        try:
            _encrypt_and_send(sock, fp, encryptor, prog, offset)
        except Exception:
            if prog:
                prog.finish(False)
            return TransferResult(fp.name, filesize, False, peer.alias, 'sent', resumed)

        file_hmac = compute_file_hmac(fp, hmac_key)
        send_message(sock, {'type': 'done', 'hmac': file_hmac})
        success = recv_message(sock, timeout=30.0).get('type') == 'ok'
        if prog:
            prog.finish(success)
        return TransferResult(fp.name, filesize, success, peer.alias, 'sent', resumed)

    def _read_offer_response(self, sock: ssl.SSLSocket,
                             filesize: int) -> Tuple[bool, int, bool]:
        resp = recv_message(sock, timeout=600.0)
        resp_type = resp.get('type', '')
        if resp_type == 'accept':
            return True, 0, False
        if resp_type != 'resume':
            print(f"  ✘ Rejected by peer: {resp.get('reason', '?')}")
            return False, 0, False

        offset = resp.get('offset', 0)
        if 0 < offset < filesize:
            print(f"  ℹ Resuming from {offset} bytes")
            return True, offset, True

        send_message(sock, {'type': 'reject', 'reason': 'Invalid offset'})
        return False, 0, False

    @staticmethod
    def _progress(filename: str, filesize: int, file_index: int,
                  file_count: int, offset: int,
                  enabled: bool) -> Optional[TransferProgress]:
        if not enabled:
            return None
        return TransferProgress(
            filename,
            filesize,
            "↑",
            file_index=file_index,
            file_count=file_count,
            initial_done=offset,
        )


# ─────────────────────────────────────────────
#  Recebedor (handler do servidor)
# ─────────────────────────────────────────────

class FileReceiver:
    """
    Processa conexões entrantes e recebe arquivos.
    Suporta retomada: verifica arquivos parciais e responde com 'resume'.
    """

    def __init__(self, on_receive: Optional[Callable] = None):
        self._on_receive = on_receive
        self.pending_offers = []
        self.clipboard_texts = []
        self._lock = threading.Lock()

    def handle(self, sock: ssl.SSLSocket, addr):
        """Processa uma conexão entrante."""
        try:
            while True:
                msg = self._next_message(sock)
                if not msg:
                    break

                if msg.get('type') == 'clipboard':
                    self._handle_clipboard(sock, msg)
                    break

                if msg.get('type') != 'offer':
                    break

                if not self._handle_offer(sock, addr, msg):
                    break

        except Exception:
            pass
        finally:
            try:
                sock.close()
            except Exception:
                pass

    @staticmethod
    def _next_message(sock: ssl.SSLSocket) -> Optional[dict]:
        try:
            return recv_message(sock, timeout=60.0)
        except Exception:
            return None

    def _handle_clipboard(self, sock: ssl.SSLSocket, msg: dict):
        text = msg.get('text', '')
        sender_alias = msg.get('sender_alias', 'unknown')
        with self._lock:
            self.clipboard_texts.append({'text': text, 'sender': sender_alias})
        print(f"\n  [!] New clipboard text received from {sender_alias}. Check Clipboard menu.")
        send_message(sock, {'type': 'ok'})

    def _handle_offer(self, sock: ssl.SSLSocket, addr, msg: dict) -> bool:
        sender_alias = msg.get('sender_alias', 'unknown')
        if not self._sender_is_trusted(msg):
            print(f"\n  [!] Blocked transfer from untrusted peer {sender_alias}.")
            send_message(sock, {'type': 'reject', 'reason': 'Untrusted peer'})
            return False

        meta = self._offer_metadata(msg)
        partial_path = partial_file_path(meta['filename'])
        offset = self._resume_offset(partial_path, meta['filesize'])
        if not self._accept_or_resume(sock, msg, sender_alias, meta['filename'], offset):
            return False

        success = self._receive_offer_payload(sock, meta, partial_path, offset)
        if self._on_receive and success:
            self._on_receive(meta['filename'], addr[0], meta['filesize'])
        return meta['file_index'] + 1 < meta['file_count']

    @staticmethod
    def _sender_is_trusted(msg: dict) -> bool:
        trusted = get_setting('trusted_peers', {})
        if not trusted:
            return True
        sender_fp = msg.get('sender_fp', '')
        return any(t_fp == sender_fp for t_fp in trusted.values())

    @staticmethod
    def _offer_metadata(msg: dict) -> dict:
        return {
            'filename': os.path.basename(msg['filename']),
            'filesize': int(msg['size']),
            'hmac_key': bytes.fromhex(msg['hmac_key']),
            'salt': bytes.fromhex(msg['salt']),
            'file_index': msg.get('file_index', 0),
            'file_count': msg.get('file_count', 1),
        }

    @staticmethod
    def _resume_offset(partial_path: Path, filesize: int) -> int:
        if not partial_path.exists():
            return 0
        cur_size = partial_path.stat().st_size
        if 0 < cur_size < filesize:
            print(f"  ℹ Found partial file ({cur_size} bytes), offering resume.")
            return cur_size
        partial_path.unlink(missing_ok=True)
        return 0

    def _accept_or_resume(self, sock: ssl.SSLSocket, msg: dict,
                          sender_alias: str, filename: str, offset: int) -> bool:
        if offset > 0:
            send_message(sock, {'type': 'resume', 'offset': offset})
            return True

        offer = self._queue_offer(msg, sender_alias, filename)
        offer['event'].wait(timeout=600.0)
        self._remove_pending_offer(offer)
        if not offer['response'].get('accept'):
            send_message(sock, {'type': 'reject', 'reason': 'User rejected or timeout'})
            return False
        send_message(sock, {'type': 'accept'})
        return True

    def _queue_offer(self, msg: dict, sender_alias: str, filename: str) -> dict:
        offer = {'msg': msg, 'event': threading.Event(), 'response': {}}
        with self._lock:
            self.pending_offers.append(offer)
        print(f"\n  [!] Incoming transfer from {sender_alias}: {filename}. Go to Transfer menu to accept.")
        return offer

    def _remove_pending_offer(self, offer: dict):
        with self._lock:
            if offer in self.pending_offers:
                self.pending_offers.remove(offer)

    def _receive_offer_payload(self, sock: ssl.SSLSocket, meta: dict,
                               partial_path: Path, offset: int) -> bool:
        final_path = DOWNLOADS_DIR / meta['filename']
        save_path = partial_path
        encryptor = FileEncryptor(derive_session_key(meta['hmac_key'], meta['salt']))
        prog = TransferProgress(
            meta['filename'],
            meta['filesize'],
            "↓",
            file_index=meta['file_index'],
            file_count=meta['file_count'],
            initial_done=offset,
        )
        try:
            return self._receive_and_finalize(
                sock, save_path, final_path, partial_path,
                encryptor, meta['hmac_key'], prog, offset,
            )
        except Exception as e:
            prog.finish(False)
            send_message(sock, {'type': 'error', 'reason': str(e)})
            save_path.unlink(missing_ok=True)
            partial_path.unlink(missing_ok=True)
            return False

    def _receive_and_finalize(self, sock: ssl.SSLSocket, save_path: Path,
                              final_path: Path, partial_path: Path,
                              encryptor: FileEncryptor, hmac_key: bytes,
                              prog: TransferProgress, offset: int) -> bool:
        _recv_and_decrypt(sock, save_path, encryptor, prog, offset)
        done_msg = recv_message(sock, timeout=15.0)
        expected_hmac = done_msg.get('hmac', '')
        success = verify_file_hmac(save_path, hmac_key, expected_hmac)
        send_message(sock, {
            'type': 'ok' if success else 'error',
            'reason': '' if success else 'hmac_mismatch',
        })
        prog.finish(success)
        if success:
            self._commit_received_file(save_path, final_path, partial_path)
        else:
            print("  ✘ Integrity check failed — file removed")
            save_path.unlink(missing_ok=True)
            partial_path.unlink(missing_ok=True)
        return success

    def _commit_received_file(self, save_path: Path, final_path: Path,
                              partial_path: Path):
        final_path = self._unique_path(final_path)
        save_path.rename(final_path)
        print(f"  ✔ Saved: {final_path.name}")
        if partial_path.exists():
            partial_path.unlink(missing_ok=True)

    @staticmethod
    def _unique_path(p: Path) -> Path:
        if not p.exists():
            return p
        stem, suffix = p.stem, p.suffix
        i = 1
        while True:
            candidate = p.parent / f"{stem}_{i}{suffix}"
            if not candidate.exists():
                return candidate
            i += 1

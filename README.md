# FastFile v1.0.5

FastFile is a Python CLI application for Windows and Linux that transfers files directly between devices. It provides secure PC-to-PC transfer, peer discovery, manual pairing, optional Tor routing, and a Mobile Web mode for phones.

## Terms of Use

FastFile was created to provide direct and private file transfers between devices, without requiring external servers to monitor or store transferred files.

By using FastFile, you agree to use the software responsibly and in accordance with applicable laws.

FastFile does not monitor, inspect, or maintain a transfer history database for files transferred through the software. The project developers are not responsible for the content, legality, origin, destination, loss, misuse, or consequences of files or data transferred using FastFile.

For the complete terms, see [TERMS_OF_USE.md](TERMS_OF_USE.md).

## Requirements

- Python 3.8+
- Windows or Linux
- Local network, VPN, ZeroTier, Tor, or reachable IP/port depending on the transfer mode

On startup, FastFile checks and installs required Python packages when missing:

- `cryptography`
- `colorama`
- `zeroconf`
- `stem`
- `PySocks`
- `pyzipper`
- `qrcode`

Optional packages used for better interface detection:

- `netifaces`
- `ifaddr`

## Running

```bash
python main.py
```

On Linux systems where `python` points to Python 2 or is unavailable:

```bash
python3 main.py
```

## Main Menu

```text
[1] Start Node
[2] Peers
[3] Pair Device
[4] Transfer
[5] Mobile
[6] Settings
[7] Security
[8] Exit
[9] Self-destruct
```

## PC-to-PC Transfer

FastFile starts a local P2P node on TCP port `55771` by default. If that port is unavailable, the server tries the next ports.

Supported transfer options:

- Send one file.
- Send multiple files.
- Send files inside a password-protected ZIP.
- Send a folder as an automatic ZIP.
- View and accept or deny pending receive offers.

Transfers use TLS for transport and AES-256-GCM for file chunks. File integrity is checked with HMAC-SHA256.

## Peer Discovery and Pairing

FastFile discovers peers on the local network using Zeroconf/mDNS when available, with UDP broadcast as fallback.

Manual pairing is available for different networks. The user provides the peer IP, port, and SHA-256 certificate fingerprint.

## Mobile Web

The Mobile option has two modes:

```text
[1] Local Network
[2] ZeroTier Remote
[3] Back
```

Local Network starts a Mobile Web server for a phone on the same usable LAN interface. ZeroTier Remote uses a ZeroTier IP selected by the user through the ZeroTier management flow.

Mobile Web uses:

- HTTPS with a local self-signed certificate.
- A temporary cryptographically secure session token in the URL.
- A six-digit PIN shown in the CLI.
- A terminal QR Code containing the full URL.
- A separate web-transfer folder under `~/.fastfile/web_transfer`.

The Mobile Web server is cleared when a session starts and when it stops. Files received from the phone are saved to the FastFile downloads area.

## ZeroTier Remote

ZeroTier support is optional. FastFile does not install or reconfigure ZeroTier automatically.

The ZeroTier Remote menu can:

- Use the current FastFile-configured ZeroTier network.
- Join another ZeroTier Network ID.
- Leave only the ZeroTier network configured through FastFile.
- Show states such as not installed, service stopped, invalid Network ID, waiting authorization, connected without IP, and connected.

FastFile does not leave unrelated ZeroTier networks configured on the computer.

## Tor

Tor can be enabled from the Start/Tor flow. When active, FastFile starts and uses Tor support to improve privacy. Tor is optional and may add latency.

## Security

- TLS 1.3 for P2P transport.
- Peer authentication through SHA-256 TLS certificate fingerprints.
- AES-256-GCM for encrypted file chunks.
- HKDF-SHA384 for deriving per-transfer keys.
- HMAC-SHA256 for integrity verification.
- Sensitive file extensions are blocked by default.
- Mobile Web suppresses request logging to avoid exposing tokens in logs.
- No transfer history database is kept.

## Storage

FastFile stores runtime data under `~/.fastfile`, including downloads, settings, certificates, aliases, and Mobile Web temporary files.

## License

MIT License. See `LICENSE`.

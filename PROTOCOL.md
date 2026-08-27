# FastFile Protocol Specification v1.0.5

## Overview

FastFile v1.0.5 is a decentralized peer-to-peer file transfer application. It has no central tracker, relay, account system, or hosted authentication service.

## Network Transport

PC-to-PC transfers use TCP sockets wrapped in TLS. The default service port is `55771`; if binding fails, FastFile tries adjacent ports.

Discovery uses:

- Zeroconf/mDNS when the `zeroconf` package is available.
- UDP broadcast fallback when Zeroconf is unavailable.
- UDP heartbeat packets to keep discovered peers alive.

Discovery messages advertise node ID, alias, port, and certificate fingerprint. Discovery is not a trust boundary.

## Peer Identity

Each node creates an anonymous node ID for the running process and uses a locally stored anonymous alias. TLS certificates are stored under `~/.fastfile/certs`.

Peer trust is based on SHA-256 fingerprints of TLS certificates. Manual pairing requires the peer address, port, and fingerprint.

## Authentication

FastFile verifies peer identity with certificate fingerprint pinning. A connection is accepted only when the certificate presented by the peer matches the expected SHA-256 fingerprint.

Trusted peers can be stored in settings for later verification.

## File Transfer

A sender creates an offer message that includes file metadata, transfer salt, HMAC key, sender identity, and sender fingerprint. The receiver accepts, denies, or resumes based on the pending offer flow.

File content is:

- Compressed with zlib.
- Encrypted per chunk with AES-256-GCM.
- Framed with length-prefixed messages.
- Verified at completion with HMAC-SHA256.

Large message and raw chunk sizes are bounded in the network layer.

## Supported Payloads

FastFile currently supports:

- Single-file transfer.
- Multi-file transfer.
- Folder transfer through ZIP packaging.
- Password-protected ZIP transfer.
- Clipboard text messages in the transfer layer.

Sensitive file extensions such as keys, certificates, credentials, databases, logs, and configuration files are blocked by default.

## Mobile Web

Mobile Web is separate from the P2P protocol. It starts a local HTTPS web server for phone access and uses a temporary session token plus a PIN.

Modes:

- Local Network: phone on the same local network as the PC.
- ZeroTier Remote: phone and PC connected to the same user-selected ZeroTier network.

The QR Code contains only the FastFile Mobile Web URL with the temporary session token. It does not contain ZeroTier administrative credentials.

## ZeroTier

ZeroTier is optional. FastFile detects `zerotier-cli`, validates Network IDs, can join a user-provided network, and can leave only the network currently saved by FastFile.

FastFile does not install ZeroTier and does not manage unrelated ZeroTier networks already configured on the computer.

## Tor

Tor support is optional. When enabled, Tor is started by FastFile through the Tor integration module. Tor can hide the user's real IP from peers but may reduce transfer speed.

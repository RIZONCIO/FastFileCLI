# FastFile Threat Model v1.0.5

## Assets

- File contents transferred between peers.
- File metadata such as filenames and sizes.
- Peer identity material, including TLS private keys and certificate fingerprints.
- Mobile Web session tokens and PINs.
- IP addresses and network locations of users.

## Threat Actors

- Passive network observers on local networks, ISPs, VPNs, or Wi-Fi hotspots.
- Active network attackers attempting interception or impersonation.
- Malicious peers attempting to send unsafe files or spoof identity.
- Local attackers with access to the user's machine or `~/.fastfile` directory.

## Mitigations

### Passive Network Observation

PC-to-PC transfers use TLS 1.3 and encrypted file chunks. File payloads are encrypted with AES-256-GCM.

### Active Man-in-the-Middle Attacks

FastFile uses SHA-256 certificate fingerprint verification for peer identity. Users must exchange and verify fingerprints through a trusted out-of-band channel when pairing manually.

### Unsafe File Types

FastFile blocks sensitive extensions by default, including credentials, keys, certificates, databases, logs, and configuration files.

### Resource Exhaustion

The network layer enforces maximum message and raw chunk sizes. Partial downloads are stored separately and old partial files can be cleaned.

### Mobile Web Token Leakage

Mobile Web uses temporary session tokens and suppresses request logging. The token is not intended to be stored permanently and is cleared when the Mobile Web server stops.

### Cross-Network Access

FastFile supports direct IP/VPN connections, optional Tor, and optional ZeroTier Remote. ZeroTier Remote only manages the Network ID selected through FastFile and does not alter unrelated ZeroTier networks.

## Out of Scope

- Malware, keyloggers, or compromised operating systems on either endpoint.
- Users sharing fingerprints, PINs, URLs, or tokens through an unsafe channel.
- Router, firewall, Tor, VPN, or ZeroTier compromise outside FastFile's code.
- Physical access to the computer running FastFile.
- Public exposure caused by manual port forwarding or firewall changes made outside FastFile.

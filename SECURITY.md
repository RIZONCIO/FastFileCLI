# Security Policy

## Supported Versions

Only FastFile v1.0.5 is currently supported with security updates.

| Version | Supported |
| ------- | --------- |
| 1.0.5   | Yes       |
| < 1.0.5 | No        |

## Reporting a Vulnerability

Do not disclose security vulnerabilities publicly before maintainers have had time to review them. Report issues through the project's private GitHub security advisory flow when available, or contact the maintainers directly.

## Current Security Features

- P2P transport uses TLS 1.3.
- Peer identity is verified with SHA-256 TLS certificate fingerprints.
- File chunks are encrypted with AES-256-GCM.
- Per-transfer keys are derived with HKDF-SHA384.
- Completed files are verified with HMAC-SHA256.
- Random identifiers, tokens, salts, and keys are generated with cryptographically secure randomness.
- Sensitive extensions are blocked by default before sending.
- Mobile Web requires a temporary session token and a PIN.
- Mobile Web request logging is disabled to avoid leaking URL tokens.
- ZeroTier Remote is optional and uses only a user-selected Network ID.
- Tor support is optional for users who want stronger IP privacy.

## Important Limits

- Mobile Web may use a self-signed certificate, so browsers can show a certificate warning.
- Discovery traffic is not treated as trusted. Peer trust comes from TLS certificate fingerprints.
- Tor and ZeroTier are optional privacy/connectivity tools; they do not replace FastFile's authentication checks.
- FastFile cannot protect data on a compromised endpoint.

## Stored Data

FastFile stores runtime data under `~/.fastfile`, including downloads, settings, aliases, TLS certificates, partial files, and Mobile Web temporary files.

No persistent transfer history database is maintained.

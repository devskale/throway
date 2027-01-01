# Security Policy

## Threat Model

**throway** (Disposable File Sharing, Temp URLs & Agent API) is public by URL, by design:
- **URLs are capabilities, not private accounts.** Anyone holding a URL can read, edit (unless write-protected or retained), or delete that object. Never upload secrets or sensitive personal data.
- **Unlisted by default.** No route enumerates ordinary uploads; only objects explicitly created or flipped with `listed=1` appear in `/browse`, `/d`, or `/pics`.

## Built-in Protections

| Layer | Protection |
|---|---|
| **HTML & Markdown XSS** | All uploaded HTML (single file, bundle, dir; with or without identity) runs in a strict opaque-origin CSP `sandbox` (`form-action 'none'; frame-ancestors 'none'`). Rendered Markdown escapes attributes/tags and enforces a per-request **nonce-based CSP** (`default-src 'none'`). |
| **Identity-Gated HTML** | Anonymous HTML uploads download as attachments (`Content-Disposition: attachment`) rather than opening as pages, neutralizing anonymous phishing/quishing lures. Authenticated sessions or retain tokens unlock inline rendering (`renderable: true`). |
| **Warning Page** | With the render gate off, browsers see a warning before anonymous HTML; anyone can report any link at `/report`. |
| **Own Pages** | Per-request nonce CSP (`default-src 'none'`, no inline handlers, no third-party hosts), `frame-ancestors 'none'` except gallery embeds, HSTS. |
| **Login Brake** | 10 failed logins per address and 50 per account in 15 minutes, then `429`; the admin login is limited per address. |
| **SVG Isolation** | Served with `default-src 'none'; sandbox` — zero script execution. |
| **SSRF Defense** | Server-side `?url=` imports validate every redirect hop against `not ip.is_global` (blocking loopback, RFC 1918, link-local, CGNAT `100.64.0.0/10`, and IPv4-mapped non-global IPv6) and connect directly to the validated IP (preserving `Host` + TLS SNI/certificate verification against DNS rebinding). |
| **Metadata Stripping** | Event gallery uploads (`/pics`) losslessly strip EXIF/GPS/XMP/comment metadata from JPEG, PNG, and WebP images before storing. |
| **Auth & Cookies** | Constant-time token checks (`hmac.compare_digest`), `scrypt` passphrase hashing with dummy-scrypt timing parity, `HttpOnly; SameSite=Lax; Secure` cookies over HTTPS, and proxy-aware `X-Forwarded-For` parsing. |
| **Resource Limits** | Strict non-negative `Content-Length` validation, socket timeouts (`THROWAWAY_SOCKET_TIMEOUT`), daemon threads, big-upload concurrency slots, bounded in-memory rate-limit maps, and Pillow decompression-bomb pixel caps. |
| **Safe Browsing & Moderation** | Background Google Safe Browsing watchdog (`/api` → `safe_browsing`), public spam flagging (`/browse/flag` with auto-hide), and token-gated `/admin` takedown. |

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, report vulnerabilities privately via **GitHub Security Advisories** ("Security" → "Report a vulnerability" on this repository) or email the maintainers via the contact listed on `skale.dev`.

Include:
- Affected endpoint or module
- Minimal reproduction steps (curl command or payload)
- Impact assessment

We aim to acknowledge reports within 48 hours and ship fixes as prompt patch releases.

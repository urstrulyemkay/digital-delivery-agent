"""Digital Delivery Agent

Sends a signed single-use download link for any digital product (PDF, ebook,
template, report) to one or more subscribers via Resend.

Each link is HMAC-SHA256 signed and expires after TOKEN_TTL_HOURS. Your
server verifies the signature before serving the file — the agent never
touches the file itself, only issues the signed access token.

Usage:
  python agent.py --email user@example.com
  python agent.py --list subscribers.txt

Environment variables:
  RESEND_API_KEY        — required (resend.com, free tier: 3K emails/month)
  RESEND_FROM_EMAIL     — required (e.g. "You <hello@yoursite.com>")
  ASSESS_SECRET         — required (HMAC signing key, min 32 random bytes)
  PRODUCT_NAME          — display name (e.g. "Python Crash Course PDF")
  PRODUCT_SLUG          — short ID for token (e.g. "python-course")
  SITE_BASE_URL         — your site (e.g. https://yoursite.com)
  DELIVERY_GATE_PATH    — server endpoint that validates the token (e.g. /api/download)
  TOKEN_TTL_HOURS       — hours before link expires (default: 48)
  DELIVERY_SUBJECT      — email subject line
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

PRODUCT_NAME    = os.getenv("PRODUCT_NAME",     "Your Digital Product")
PRODUCT_SLUG    = os.getenv("PRODUCT_SLUG",     "product")
SITE_BASE       = os.getenv("SITE_BASE_URL",    "https://yoursite.com").rstrip("/")
GATE_PATH       = os.getenv("DELIVERY_GATE_PATH", "/api/download")
SECRET          = os.getenv("ASSESS_SECRET",    "").encode() or b"dev-secret"
TTL_HOURS       = int(os.getenv("TOKEN_TTL_HOURS", "48"))
SUBJECT         = os.getenv("DELIVERY_SUBJECT", f"Your {PRODUCT_NAME} is ready ↓")
FROM_EMAIL      = os.getenv("RESEND_FROM_EMAIL", "")
RESEND_API_KEY  = os.getenv("RESEND_API_KEY",   "")


def sign_token(email: str, ts: int) -> str:
    payload = f"{email}|{ts}|{PRODUCT_SLUG}"
    return hmac.new(SECRET, payload.encode(), hashlib.sha256).hexdigest()


def build_url(email: str) -> str:
    ts  = int(time.time())
    sig = sign_token(email, ts)
    return f"{SITE_BASE}{GATE_PATH}?email={email}&ts={ts}&sig={sig}"


def send_email(to: str, download_url: str) -> tuple[bool, str]:
    html = f"""<!DOCTYPE html>
<html><body style="font-family:sans-serif;max-width:600px;margin:32px auto;padding:16px;">
  <h2 style="color:#111;">{PRODUCT_NAME} is ready 🎁</h2>
  <p>Click the button below to download. This link is personal to you and expires in {TTL_HOURS} hours.</p>
  <p style="margin:24px 0;">
    <a href="{download_url}" style="background:#00bcd4;color:#000;font-weight:700;padding:12px 28px;border-radius:6px;text-decoration:none;">
      ↓ Download Now
    </a>
  </p>
  <p style="color:#888;font-size:12px;">Sent to {to} via {SITE_BASE}</p>
</body></html>"""
    text = f"{PRODUCT_NAME} is ready.\n\nDownload link (expires in {TTL_HOURS}h):\n{download_url}\n\n—\n{SITE_BASE}"

    r = httpx.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {RESEND_API_KEY}", "Content-Type": "application/json"},
        json={"from": FROM_EMAIL, "to": [to], "subject": SUBJECT, "html": html, "text": text},
        timeout=15,
    )
    if r.status_code in (200, 201):
        return True, ""
    return False, r.text[:200]


def run(emails: list[str]) -> str:
    if not RESEND_API_KEY:  sys.exit("RESEND_API_KEY not set")
    if not FROM_EMAIL:      sys.exit("RESEND_FROM_EMAIL not set")
    if SECRET == b"dev-secret":
        print("Warning: ASSESS_SECRET not set — using insecure dev key", file=sys.stderr)

    results = []
    sent = failed = 0
    for email in emails:
        email = email.strip().lower()
        if not email: continue
        url = build_url(email)
        ok, err = send_email(email, url)
        status = "sent" if ok else f"failed: {err}"
        results.append({"email": email, "status": status})
        if ok: sent += 1; print(f"  ✓ {email}", file=sys.stderr)
        else:  failed += 1; print(f"  ✗ {email}: {err}", file=sys.stderr)

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"# {PRODUCT_NAME} — Delivery Report",
        f"**Generated:** {ts}",
        f"**Sent:** {sent}  **Failed:** {failed}  **Total:** {len(results)}",
        "", "| Email | Status |", "|-------|--------|",
        *[f"| {r['email']} | {r['status']} |" for r in results],
    ]
    report = "\n".join(lines)

    out_dir = Path(os.getenv("OUTPUTS_DIR", "./outputs"))
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-delivery.md"
    out_path.write_text(report)
    print(f"\nSaved → {out_path}", file=sys.stderr)
    return report


def main():
    parser = argparse.ArgumentParser(description="Send signed download links for any digital product")
    parser.add_argument("--email", action="append", dest="emails", metavar="EMAIL")
    parser.add_argument("--list",  dest="file", metavar="FILE", help="Newline-separated email list")
    args = parser.parse_args()

    emails = list(args.emails or [])
    if args.file:
        p = Path(args.file)
        if not p.exists(): sys.exit(f"File not found: {p}")
        emails += [e.strip() for e in p.read_text().splitlines() if e.strip()]

    if not emails:
        parser.print_help(); sys.exit(1)

    print(run(emails))


if __name__ == "__main__":
    main()

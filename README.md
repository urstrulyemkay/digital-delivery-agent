# digital-delivery-agent

Send HMAC-signed, expiring download links for any digital product (PDF, ebook, template, course) to subscribers via Resend — no database, no server-side sessions.

## How it works

Each download link contains three query parameters:
- `email` — the recipient's email
- `ts` — Unix timestamp when the link was issued
- `sig` — HMAC-SHA256 signature of `email|ts|product-slug`

Your server verifies the signature and checks that `now - ts < TOKEN_TTL_HOURS * 3600` before serving the file. The agent never touches the file itself — it only generates signed tokens and sends the email.

## Quickstart

```bash
git clone https://github.com/urstrulyemkay/digital-delivery-agent
cd digital-delivery-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in Resend + HMAC config
```

Single send:
```bash
python agent.py --email customer@example.com
```

Batch from file:
```bash
python agent.py --list subscribers.txt
```

`subscribers.txt` is one email per line.

## Server-side verification (example)

```python
import hashlib, hmac, time, os

def verify_download_token(email, ts, sig):
    secret = os.environ["ASSESS_SECRET"].encode()
    slug   = os.environ["PRODUCT_SLUG"]
    ttl    = int(os.environ.get("TOKEN_TTL_HOURS", 48)) * 3600

    if time.time() - int(ts) > ttl:
        return False  # expired

    payload  = f"{email}|{ts}|{slug}"
    expected = hmac.new(secret, payload.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)
```

## Environment variables

| Variable | Required | Description |
|----------|----------|-------------|
| `RESEND_API_KEY` | Yes | resend.com API key (free: 3K emails/month) |
| `RESEND_FROM_EMAIL` | Yes | `"Name <hello@yourdomain.com>"` |
| `ASSESS_SECRET` | Yes | HMAC key — generate: `python -c "import secrets; print(secrets.token_hex(32))"` |
| `PRODUCT_NAME` | No | Display name in email (default: "Your Digital Product") |
| `PRODUCT_SLUG` | No | Token identifier (default: "product") |
| `SITE_BASE_URL` | No | Your domain (default: https://yoursite.com) |
| `DELIVERY_GATE_PATH` | No | Server endpoint (default: /api/download) |
| `TOKEN_TTL_HOURS` | No | Link expiry in hours (default: 48) |
| `DELIVERY_SUBJECT` | No | Email subject line |
| `OUTPUTS_DIR` | No | Where to save the delivery report (default: ./outputs) |

## Output

A markdown delivery report saved to `./outputs/`:

```markdown
# Your Digital Product — Delivery Report
**Generated:** 2024-06-15 09:30 UTC
**Sent:** 12  **Failed:** 0  **Total:** 12

| Email | Status |
|-------|--------|
| alice@example.com | sent |
| bob@example.com | sent |
```

## License

MIT

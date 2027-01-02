# Security

Every row below is checked by a test in `tests/test_security.py`, except where noted.

| Threat | Defence | Where |
|---|---|---|
| SQL injection | Parameterised queries, strict input patterns | `investigation/store.py`, `security/accounts.py` |
| Cross-site scripting | DOM text only, Content-Security-Policy with no inline or third-party script | `frontend/js/ui.js`, `security/guard.py` |
| Cross-site request forgery | SameSite=Strict cookie, per-session token, Origin check, JSON only | `security/guard.py` |
| Password theft | Salted scrypt hashes, constant-time compare | `security/accounts.py` |
| Password guessing | 5 failures lock that visitor and username for 15 minutes; 10 sign-in calls per minute | `security/accounts.py` |
| Session theft | HttpOnly, Secure on HTTPS, hashed at rest, 8 hour expiry, revoked on sign-out | `api/auth.py` |
| Broken access control | Private queue per user; only an admin changes the live model | `security/guard.py` |
| Log tampering | Append-only, each row HMAC-signed and chained | `investigation/store.py` |
| Training data poisoning | Candidate must not be worse on unseen attacks; admin approval | `services.py` |
| Flooding | Rate limits, 16 KB body cap; `X-Forwarded-For` ignored unless `TRUST_PROXY=1` | `security/guard.py` |
| Host header attacks | Allowed-host list | `main.py` |
| Unsafe model files | Models load from XGBoost JSON and NumPy arrays without pickle | `services.py` (no test) |

## Settings
| Variable | Effect |
|---|---|
| `ADMIN_PASSWORD` | Creates the `admin` user (10+ characters) |
| `AUDIT_KEY` | Log signing key. Without it one is generated in `data/audit.key` |
| `TRUST_PROXY=1` | Set only behind a proxy such as Render |
| `ALLOWED_HOSTS` | Extra host names, comma separated |
| `DEBUG=1` | Turns on `/docs` |

## Not covered
- No multi-factor sign-in or password reset.
- Rate limits and lockouts are held in one process's memory.
- Deleting the newest log rows is not detected, and someone holding the database and the key can rewrite it.
- Slow training and stress requests can be queued up by many visitors.
- No outside penetration test has been done.

# Kestrel Security

## Tokens and scopes

Every request carries a bearer token. A token has one role and a list of queues it may touch.

| Role | Can enqueue | Can lease | Can manage queues |
|------|-------------|-----------|-------------------|
| producer | yes | no | no |
| worker | no | yes | no |
| admin | yes | yes | yes |

Tokens do not expire on their own. They stop working when revoked or rotated.

## Rotating a signing key

Signing keys are rotated every 90 days. The old key stays valid during an overlap window so running clients do not fail.

1. Generate a new key with `kestrelctl keys create --name signing-next`.
2. Publish the new public key to the JWKS endpoint.
3. Set the new key as the active signer. Both keys now validate tokens.
4. Wait 48 hours for tokens signed with the old key to age out of caches.
5. Revoke the old key with `kestrelctl keys revoke --name signing-prev`.

If a key leaks, skip the waiting step and revoke it at once. Every token it signed stops working, so expect a burst of 401 responses from clients.

## Audit log

Admin actions are written to an append-only audit log. Each entry holds the actor, the action, the target and the time. Entries are kept for 400 days and cannot be edited or deleted by any role. Export them with `kestrelctl audit export --since 2026-01-01`.

## Network

The API only accepts TLS 1.2 or newer. Plain HTTP requests are refused with a connection reset rather than a redirect, so a misconfigured client fails loudly.

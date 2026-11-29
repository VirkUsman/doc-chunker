# Kestrel API Reference

Kestrel is a hosted job queue. Producers push jobs over HTTP and workers pull them with a lease.

## Endpoints

All endpoints live under `/v2` and take a JSON body. Authentication uses a bearer token in the `Authorization` header.

| Method | Path | Purpose |
|--------|------|---------|
| POST | /v2/jobs | Enqueue a job |
| GET | /v2/jobs/{id} | Read the state of one job |
| POST | /v2/jobs/{id}/cancel | Cancel a job that has not started |
| POST | /v2/queues/{name}/lease | Lease up to 10 jobs for a worker |
| POST | /v2/jobs/{id}/ack | Mark a leased job as finished |
| POST | /v2/jobs/{id}/nack | Return a leased job to the queue |

### Enqueue a job

Send the queue name, a payload of up to 256 KB and an optional delay. The response holds the job id and the state, which starts as `queued`. If you send an idempotency key, a second request with the same key within 24 hours returns the first job instead of creating another.

```bash
curl -X POST https://api.kestrel.example/v2/jobs \
  -H "Authorization: Bearer $KESTREL_TOKEN" \
  -H "Idempotency-Key: order-8841" \
  -d '{"queue": "emails", "payload": {"to": "a@b.co"}, "delay_seconds": 30}'
```

### Leasing

A lease hides the job from other workers for the visibility timeout, 60 seconds by default. A worker that needs more time calls the extend endpoint before the timeout runs out. If the lease expires with no ack, the job goes back to the queue and its attempt counter goes up by one.

## Error codes

Errors come back as JSON with a `code` and a `message`. The status codes are fixed.

| Status | Code | Meaning |
|--------|------|---------|
| 400 | bad_payload | The body is not valid JSON or is over 256 KB |
| 401 | no_token | The Authorization header is missing |
| 403 | wrong_scope | The token cannot write to this queue |
| 404 | no_such_job | The job id does not exist or was purged |
| 409 | already_acked | The job was acked by another lease |
| 429 | rate_limited | Too many requests, see the Retry-After header |

Retry 429 and 5xx responses with exponential backoff. Do not retry 400, 401, 403 or 404.

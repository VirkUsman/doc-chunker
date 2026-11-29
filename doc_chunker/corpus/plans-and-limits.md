# Plans and Limits

## Plan tiers

| Plan | Jobs per month | Queues | Retention | Support |
|------|----------------|--------|-----------|---------|
| Free | 100,000 | 3 | 3 days | Community forum |
| Team | 5,000,000 | 25 | 14 days | Email, one business day |
| Scale | 100,000,000 | unlimited | 30 days | Chat, one hour response |

Usage is counted when a job is accepted, not when it finishes. Cancelled jobs still count. A job retried by the platform counts once.

## Rate limits

Limits apply per token. When a limit is hit the API answers with status 429 and a `Retry-After` header holding the seconds to wait.

- Enqueue: 200 requests per second on Free, 2,000 on Team, 10,000 on Scale
- Lease: 100 requests per second on every plan
- Reads: 500 requests per second on every plan

A request that enqueues a batch counts as one request, but each job in it counts toward the monthly total.

## What happens at the monthly cap

On Free the API starts refusing enqueues with `quota_exceeded` and the counter resets on the first day of the next month. Paid plans are never blocked. Overage on Team is billed at 0.40 USD per extra million jobs, and on Scale at 0.25 USD per extra million jobs.

## Refunds

Annual plans can be refunded in full within 30 days of purchase. Monthly plans are not refunded for partial months, but you can cancel at any time and keep access until the period ends.

# Migrating from v1 to v2

Version 2 changes the lease model and the job states. The v1 API keeps working until 1 March 2027.

## Breaking changes

- The `/v1/pop` endpoint is replaced by leases. A job is no longer removed when read.
- The job state `running` is now `leased`.
- Payloads over 256 KB are rejected. v1 accepted up to 1 MB.
- Timestamps are RFC 3339 strings, not Unix seconds.
- Error bodies use `code` instead of `error`.

## Updating a worker

The old loop popped a job and processed it. The new loop leases, processes, then acks. A worker that crashes between lease and ack no longer loses the job, because the lease expires.

Before:

```python
job = client.pop("emails")
send_email(job.payload)
```

After:

```python
for job in client.lease("emails", max_jobs=5):
    try:
        send_email(job.payload)
        client.ack(job.id)
    except Exception:
        client.nack(job.id)
```

## Moving existing jobs

Jobs already queued in v1 are copied automatically when you switch a queue to v2. The copy keeps ids and run times. Jobs that were `running` at the switch are re-queued with the attempt counter kept.

Run the check before switching:

```bash
kestrelctl migrate check --queue emails
```

The check lists payloads over the new size limit. Those jobs are not copied, so fix or delete them first. Switch with `kestrelctl migrate apply --queue emails` and keep the v1 client running for one hour to drain stragglers.

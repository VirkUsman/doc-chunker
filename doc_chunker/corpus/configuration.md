# Kestrel Configuration

Kestrel reads settings from `kestrel.toml`. Any key can be overridden with an environment variable made of the prefix `KESTREL_` and the upper-cased key.

## Core settings

| Key | Default | Description |
|-----|---------|-------------|
| visibility_timeout | 60 | Seconds a leased job stays hidden |
| max_attempts | 8 | Failures before a job goes to the dead letter queue |
| max_payload_kb | 256 | Largest accepted payload |
| retention_days | 14 | Days finished jobs are kept for lookup |
| lease_batch_size | 10 | Most jobs one lease call can return |
| idempotency_window_hours | 24 | How long an idempotency key is remembered |

## Worker settings

Workers run with a small set of options. The concurrency value is the number of jobs a single worker process handles at once.

- `concurrency`: defaults to the number of CPU cores
- `poll_interval_ms`: how long to wait after an empty lease, default 500
- `shutdown_grace_seconds`: time to finish running jobs on SIGTERM, default 30
- `heartbeat_seconds`: how often a worker extends its lease, default 20

## Example file

```toml
[queue]
visibility_timeout = 120
max_attempts = 5

[worker]
concurrency = 16
poll_interval_ms = 250
```

Environment overrides use the same names, for example `KESTREL_MAX_ATTEMPTS=5` sets the attempt limit without touching the file. Values in the environment always win over the file.

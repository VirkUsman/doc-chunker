# Kestrel Operations Runbook

This runbook is for the on-call engineer. Each incident has a short symptom list and a fixed procedure.

## Queue depth keeps growing

Symptoms: the `queue_depth` graph climbs for more than 15 minutes while `leases_per_second` stays flat.

1. Check the worker fleet in the dashboard. If fewer than the expected count of workers are leasing, restart the stuck ones.
2. Look at the `lease_expired` counter. A rising value means workers are slower than the visibility timeout.
3. Raise the visibility timeout for the queue to twice the p99 job duration.
4. If depth is still growing after 10 minutes, add workers by raising `min_workers` in the autoscaler config.
5. Post the queue name and the start time in the incident channel.

## Poison job loop

A poison job fails every attempt and blocks throughput because it keeps coming back. Kestrel moves a job to the dead letter queue after `max_attempts` failures, which is 8 by default.

To find the job, filter the dead letter queue by the last error text. To replay it, fix the cause first, then use the replay button. Replaying without a fix puts the job straight back in the dead letter queue.

## Failover to the standby region

Failover is manual. Only the incident commander starts it.

1. Freeze enqueues by setting the queue flag `read_only` to true.
2. Wait until replication lag shows under 5 seconds.
3. Promote the standby database with `kestrelctl promote --region eu-west`.
4. Switch the DNS record `api.kestrel.example` to the standby load balancer.
5. Clear the `read_only` flag and watch the error rate for 10 minutes.
6. Write the timeline in the postmortem document the same day.

## Disk alarm on a broker

When a broker disk passes 80 percent, compaction has fallen behind. Do not delete segment files by hand. Run `kestrelctl compact --broker <id>` and wait for it to finish. If the disk passes 92 percent, drain the broker first with `kestrelctl drain --broker <id>`.

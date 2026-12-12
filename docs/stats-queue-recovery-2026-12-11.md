# Statistics queue recovery — December 11, 2026

The operator authorized fixing the processing backlog and recovering saved matches, with Splitgate and SGL closed. The local collector had retained valid game-log and scoreboard observations. Repeated worker timeouts left four older receipts processing; the client's row-order scheduler repeatedly polled those receipts ahead of later unsent matches.

## Changes

- Public projection publication reads player documents in consistent DynamoDB batches of at most 100. Unprocessed keys receive bounded retries; missing documents remain unknown. The service role receives `BatchGetItem` only for the existing state table.
- Historical outcome/relationship calculations are reused across scopes within one publication attempt. Caches do not survive that operation.
- A receipt stores its consolidated match revision after contributions and recent-match records commit. Retries resume outstanding dirty scopes instead of marking completed scopes dirty again. Changed enrichment triggers indexing of the new revision. Receipts finish only after publication; earlier waiting scoreboards are acknowledged afterward.
- Terminal redeliveries are acknowledged without contending for the guild index lease. Budget availability remains checked first.
- The worker uses 1,024 MB for additional CPU. Its 120-second timeout, 180-second fenced lease and 720-second queue visibility remain unchanged. Budget pauses and all existing stack parameters were preserved.
- SGL schedules due observations by `next_attempt`, then FIFO. Polling an old receipt moves its schedule behind other due entries; an unsent match no longer waits indefinitely. This is client commit `01f8945`, also prepared in the local statistics recovery preview.

Backend runtime `72af088` is deployed to the existing us-west-2 stack. Local backend validation passed 177 tests and template lint; SGL statistics, core/history and Hosting checks passed. A production-read/in-memory-write replay established compatibility before deployment. Normal live processing completed an observation in about 13 seconds, compared with the prior repeated 120-second timeouts.

## Recovery and verification

Before recovery, all 46 local journals were backed up using SQLite's backup API, and an available on-demand backup of the existing DynamoDB state table was created. Ignored artifacts are under `artifacts/recent-games-20261211` in this repository and `artifacts/stats-recovery-20261211` in SGL.

The normal SGL uploader delivered the original identities and bodies. It did not create replacement observations, infer missing scores or mark incomplete matches complete. The deployed worker/reconciler finished queued work through normal processing. Twenty retained observations reached terminal receipts: 18 published observations for nine completed matches, plus two incomplete records requiring review.

Read-back verified that all nine completed matches and their scoreboards appear in the public latest-ten history and the operator's player history. Every canonical match equals consolidation of the original saved observations. Local body bytes and cloud archive hashes are unchanged. Player totals equal the unique contribution rows, with no duplicate match contributions. The incomplete records remain outside public standings.

Failed queue copies are backed up before acknowledgement and removed only after checking that the original receipt is already terminal. Unresolved/non-observation messages are retained. Recovery does not purge the queue or delete match records. No game settings, native collector files, identity links or public desktop release were changed.

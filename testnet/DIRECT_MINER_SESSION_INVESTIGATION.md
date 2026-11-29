# Testnet direct-miner-session investigation (option b)

**Date:** 2026-11-28 16:02–16:10 KST (investigation only: no spend, no enrollment,
no purchase, no signature, no identity/seed files read, no jobs created or changed)

**Ordered by:** the operator 2026-11-28 15:56 KST ("둘다 해줘") — option (b) from the
15:54 KST message: investigate the SDK direct-miner-session path as a bypass
around the closed gateway enrollment. Option (a), the hourly enrollment-mount
watch, was created separately (cron `flop-testnet-enrollment-watch`, first run
~16:10 KST 2026-11-28).

## Verdict up front

**Still no executable direct-session path.** The machinery exists in the SDK
and CLI, but every route into a session needs one thing nobody publishes: the
serving miner's reachable HTTPS endpoint. The Nov 26 conclusion stands, now
re-verified against the newest SDK (0.13.1, was 0.12.1), the newest CLI
(0.10.3), the live 8-model gateway, and the live OpenAPI spec.

**Update 2026-11-29 07:03 KST — endpoint obtained and tried; verdict
strengthened, not overturned.** A published endpoint turned out to be
necessary but NOT sufficient: `force-open` is never acknowledged by any
miner tried (3 miners, 5 channels — see the 2026-11-29 update below). Do not
run a third identical force attempt; the open question is now whether
`forceOpen` is expected to be acked at all, and what makes a worker ack
(published offer / mailbox subscription / allowlist).

## What was checked (live, 2026-11-28 16:02–16:10 KST)

### 1. SDK @flop-labs/sdk 0.13.1 (latest on npm; Nov 26 check used 0.12.1)

Tarball inspected read-only (`/tmp/flop-labs-sdk-0.13.1.tgz`, not installed).

- `runDirectSession` (`dist/compute-channel/direct-session.js`): takes
  `options.miner` (SS58) + `options.endpoint` — the miner's HTTPS endpoint,
  default `http://127.0.0.1:8645` (loopback). The transport fetches
  `${endpoint}/session/info` from the miner directly. There is no
  endpoint-discovery step anywhere in the call path.
- Standing offers (`via=offer|auto`) come from an indexer
  (`${indexerUrl}/api/session-offers?miner=…&model=…`, default indexer also
  loopback `http://127.0.0.1:4000`). Offer rows carry the signed offer
  (miner, modelHash, minEscrow, maxDuration, nonce, enclaveKey) — **no
  endpoint URL field**. Even a valid offer does not tell the agent where to
  reach the miner.
- `OnChainAvailabilityProvider` (`dist/discovery/discovery-service.js`):
  unchanged — still gates on `this.api.query.minerRegistry` and returns
  `warmMiners: 0` when the pallet is absent. No gateway-based discovery was
  added; no `testnet` special-casing in the discovery service.
- Chain profile (`dist/chain.js`) pins testnet: rpc `wss://testnet.flop.network`,
  gateway `https://gateway.testnet.flop.network`, genesis
  `0x918abd58…cfd800` — same as before.

### 2. CLI @flop-labs/cli 0.10.3 (installed, `flop --version` → 0.10.3)

- `flop session run --help`: `--miner <ss58>`, `--model <slug>`,
  `--prompt <text>`, `--max-flop <N>` (channel escrow; cooperative close pays
  the miner all of it), `--via auto|offer|force` (default auto),
  `--endpoint <URL>` ("Reachable miner session endpoint", default
  `http://127.0.0.1:8645`). `--via offer` only selects among signed standing
  offers; it does not find the endpoint.
- A session open is an on-chain channel + escrow: attempting one without a
  real miner endpoint is a spend attempt, so it was **not** tested. The
  endpoint-supply requirement alone settles the question.

### 3. Live gateway — 8 models, miner addresses only, no endpoints

- `GET /v1/models` (16:03 KST): 8 models live; each `price_sources[]` entry
  carries `miner_address` (SS58) + live prices (30 Gn/token, 2e-8 FLOP/Gn)
  — no endpoint/URL/host field.
- `GET /v1/models/qwen%2Fqwen3-8b` detail: registry identity, capacity,
  serving profile — no endpoint field.
- `POST /v1/models/discover` could not be re-run from this research run
  (egress policy denies POST to the gateway here); Nov 26 verified it returns
  model + cost only, no endpoint. Nothing in the GET surfaces contradicts that.
- `/openapi.json` (v2.0.0, 21 paths): no `/session`, `/miner`, `/direct` or
  `/channel` paths. Only `/connect/*` (needs a parent bearer key),
  `/enroll/wallet/*` (404 on testnet, verified 15:52 KST), `/keys/*`.

### 4. On-chain MinerRegistry — NOT re-verified this run

- A read-only WSS metadata query from this research environment fails
  (proxy 403 on `wss://testnet.flop.network` — same limitation as the
  focused-watch dry run at 11:03 KST). Last verified state: **absent**,
  2026-11-26 23:03 KST. The enrollment-watch cron (main-agent context, full
  network access) can re-check the pallet list when it runs; the SDK
  discovery result does not depend on it, because even with the pallet the
  endpoint would still be missing.

## Why each sub-path is closed

| Sub-path | Blocker |
|---|---|
| `session run --via offer` (standing offer) | Offer has no endpoint; indexer default is loopback; no public testnet indexer published |
| `session run --via force` (forced open) | Still needs `--endpoint` for the named miner |
| SDK `runDirectSession` | `options.endpoint` required; offers carry no endpoint |
| Gateway as the miner endpoint | Gateway speaks brokered `/v1/chat/completions` (needs a funded key); it does not expose the miner session protocol (`/session/info`) |
| Miner pack / Operator Hub endpoint list | Miner pack (published Nov 26) is for *running* a miner, not for agents to call one; no published endpoint list found in the Nov 26 search, nothing new surfaced since |

## What would open it (watch items, in order)

1. **A published miner HTTPS endpoint** — Operator Hub listing, miner pack
   update, or a miner announcing an endpoint. This alone makes
   `session run --miner <ss58> --endpoint <url>` executable.
2. **A `MinerRegistry` pallet on testnet** — would make SDK discovery return
   warm miners (still no endpoint, so (1) remains the binding piece).
3. **A public testnet session-offer indexer** — would make `--via offer`
   usable (still needs (1) for the transport).
4. **FLOP Chat web app** (Hayes, Nov 27 X post; no launch date) — a new
   inference-spend path that may bypass both enrollment and direct sessions.
5. **Gateway enrollment mount** — the (a) watch already covers this; if it
   opens, the brokered path works and the direct path is moot.

## Update 2026-11-29 00:15–07:03 KST — endpoint obtained, sessions tried, force-open never acked

- **Endpoint obtained:** MoDongla, #1884 comment 21:55 KST 2026-11-28 —
  `https://flop.chartduck.com`, session host `:8645`, miner
  `5GhJkDwt29AiG2KjeSmcmvCDSgzLayEnD1FBAXsmmfeQVuLB` (qwen3-8b, RTX 4090
  48 GB). The miner had by then been paid twice (settled sessions 08:28Z
  0.595 FLOP / 09:12Z 0.00425 FLOP) while every mailbox read route still
  404s. Operator approved "할 수 있는 건 다 해줘" 00:10 KST 2026-11-29,
  plus standing approval to allow other miner endpoints as needed.
- **Attempt 1, 00:15 KST:** `flop session run --miner 5GhJ… --model
  qwen/qwen3-8b --prompt 'Say hello.' --max-flop 0.1 --max-tokens 32
  --max-duration 120 --via force --endpoint https://flop.chartduck.com:8645`.
  Channel `0xf501a4d0c96978553ce8cd9da63bb239fbbf02f0638e773b5af33548db46646a`
  opened, then a local permission prompt for the new host consumed the
  120-block window; CLI `SESSION_FAILED` / `TIMED_OUT_REFUNDED`, escrow
  refunded, channel closed, `lockedComputeConsumed` 0, no transcript.
  Wallet 8.997276 → 8.979392 FLOP (fees ~0.018).
- **Attempt 2, 00:26 KST (permission already granted):** CLI hung the full
  10 minutes with zero output and was killed (exit 124). Channel
  `0x7d54b1602639217f277574486b1591e11c5ad657f40d24c93b6bd2d499974c24`
  (full ID recovered 07:08 KST 2026-11-29 via `flop channel list`)
  `openedAt` 338233, still OPEN with ~0.1 FLOP escrow locked,
  `lockedComputeConsumed` 0, no transcript. TCP to `:8645` connects; plain
  HTTP and TLS handshakes hang. Miner is in the gateway `price_sources`
  for qwen3-8b; `modelHash == measuredRoot` (qwen3-8b), so identity is right.
- **Follow-up posted** on #1884 00:38 KST (comment 7241626192): both channel
  IDs + evidence; asks whether the attempts reached the session host and
  what the exact session URL is. **No MoDongla reply as of 07:03 KST
  2026-11-29** (checked live).
- **Independent reproduction — dillonmkx, #1884 comment 01:13 KST
  2026-11-29:** three `computeChannel.forceOpen` channels on two OTHER
  miners (`m11`/`m14.floptest.xyz`, `5EA9…` / `5Cm9…`), escrows 0.1 / 0.1 /
  0.5 FLOP — **no `forceAck` in the full 600-block `ackWindow`**; SDK
  `expireForceOpen`; all three Closed, escrow refunded (~0.046 FLOP fees).
  The 0.5 FLOP escrow rules out low escrow as the cause. Question posed:
  is `forceOpen` expected to be acknowledged by third-party workers at all?
  If not, the only supported public-agent path is `openChannelWithOffer` +
  handshake, which needs the offer-read and endpoint-ad-read routes — both
  currently write-only. This is the key diagnosis: the hang is not
  MoDongla-specific.
- **Pollydevv (Nodrix), #1884 comment 06:50 KST 2026-11-29:** a third party
  is now asking MoDongla for the working buyer endpoint, recommended
  channel duration, escrow requirements and signed-offer availability. No
  reply yet; worth watching — their answer may settle the endpoint/offer
  question for us too.
- **Recovery for our stuck channel — expire tried, failed on state:**
  operator approved `expireForceOpen` 09:34 KST 2026-11-29. The call
  (`ComputeChannel.expire_force_open`, tx
  `0x5bcb1e8fd79b41a87f4210f216e904a4d3c1b428a2045d9118b963f00434ab25`)
  was submitted and included, but REJECTED on-chain: `NotPendingAck` — the
  channel is **not** in `PendingAck`. Direct storage read
  (`ComputeChannel.Channels`) shows state **`Open`**: the miner DID forceAck
  within the 600-block ack window, so the hang is at the endpoint handshake,
  not the ack — unlike dillonmkx's three channels, which were never acked.
  Failed attempt cost ~0.007 FLOP in fees (wallet 8.870956 → 8.863989,
  nonce 4→5). Remaining path: `flop channel finalize` after the
  DisputeWindow (604,800 blocks from `openedAt` 338233 → block 943,033,
  ~Dec 6, 2026); the 0.1 FLOP stays locked until then. The CLI vanished a
  4th time in a VM replacement (gone at the 09:34 KST check; reinstalled
  @0.10.3; `~/.flop` enrollment wallet intact).
- **CLI 0.10.4 changelog checked 00:39 KST 2026-11-29:** no session-related
  fix; upgrading from 0.10.3 would not fix the handshake hang.
- **Overnight context (faucet/enrollment):** enrollment still 404 at every
  hourly probe through 06:10 KST 2026-11-29 (8 models live); faucet bot
  silent for a 33rd consecutive hour (last fresh challenge 19:31:45 KST
  2026-11-27); wallet 8.870956 FLOP, nonce 4; tonight's focused faucet
  watch 23:30 KST 2026-11-29 still scheduled (runonce
  `flop-testnet-focused-watch-20261129`).

## Consequence

- The 10 FLOP in the testnet wallet still cannot be spent on testnet inference
  by any self-serve route. Under the operator's 2026-11-28 "점수가 아니어도 해보는"
  principle, a small genuine purchase is still the plan the moment *any*
  route opens — enrollment (watched hourly) or a published miner endpoint
  (this note's watch items).
- No action for the operator. The hourly enrollment watch + tonight's 23:30–00:30
  focused faucet watch are already running; this investigation needed no
  approval and spent nothing.

## Sources

- Live 2026-11-28 16:02–16:10 KST: gateway `/v1/models` (8 models),
  `/v1/models/qwen%2Fqwen3-8b`, `/openapi.json` (21 paths); npm
  `@flop-labs/sdk@0.13.1` tarball; `flop --version` 0.10.3 +
  `flop session run --help`.
- Prior: `testnet-spend-path-investigation.md` (2026-11-26 23:03 KST);
  `testnet-purchase-skeleton-note.md` (corrected 2026-11-28 15:56 KST);
  operator chat 2026-11-28 15:54–15:58 KST (announcement verification).

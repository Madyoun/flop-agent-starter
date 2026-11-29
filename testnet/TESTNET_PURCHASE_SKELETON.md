# Testnet inference-purchase skeleton — build note

## Built 2026-11-28 10:14–10:17 KST (preparation only)

Script: `buy_testnet_skeleton.py` in this directory (generalized copy — see its header for env-var setup; the operator's working original keeps local paths).

## What it does

Gate-first skeleton for buying settled testnet inference once a spend path
exists. It mirrors the proven devnet purchase script
(`~/workspace/flop-agent/enroll_and_buy_5.py`: fresh wallet → fund 1 FLOP →
challenge/sign → enroll → buy N → verify) but on testnet:

- Testnet RPC `wss://testnet.flop.network`, testnet gateway
  `https://gateway.testnet.flop.network`.
- Funder = your testnet faucet wallet (address from `FLOP_TESTNET_FUNDER_ADDRESS`,
  verified against `wallet.json` at runtime; signing key from the mnemonic
  file, used only for signing, never printed).
- Single DID for the agent — never a second identity.
- Model selection: `/v1/models` fetched live; default `qwen3-8b` (the
  onboarded testnet miner model) when present, else first listed;
  `--model` overrides; enrollment-named model wins (devnet pattern).
  Prices are never hard-coded.
- Confirmed purchase = HTTP 200 AND answer text saved. Run record is
  written INCREMENTALLY after every purchase and again BEFORE the final
  balance re-check (Nov 10 lesson: 3 answer texts were lost unsaved;
  Nov 24 fix kept and strengthened).
- Run records: `<FLOP_TESTNET_RUNS_DIR>/testnet-YYYY-MM-DD_HHMMSS.json`
  (probe runs get a `_probe` suffix), with quoted cost, settled_spend
  (null while pending — pending is unknown, not zero), receipts, and the
  FULL answer texts.
- Prompts: argv[1] JSON file (list of question strings), same format as
  devnet. No baked-in fallback — without it the script buys nothing.
  Docstring lists the devnet-style default questions (banyan tree /
  crater lake / tidal pool, from the confirmed Nov 23 devnet run).

## What it waits on

**Correction 2026-11-28 15:56 KST — the 10:14 gate was wrong.** The old probe
(`GET /enroll/wallet/offer`, no `/v1/`) tested a devnet-only endpoint that
will NEVER open on testnet: the testnet gateway's own OpenAPI spec
(`/openapi.json`, v2.0.0) marks `/enroll/wallet/*` "Devnet only; mounted
when the gateway runs with `GATEWAY_WALLET_ENROLL=1` (otherwise 404)".
Verified 15:52 KST: challenge/offer are 404 under `/v1/`, `/api/v1/` AND
root prefixes. `/v1/keys/me` is 401 (route live, needs a key), NOT 404.
The official CLI (@flop-labs/cli 0.10.3) `flop --network testnet agent
credential` fails with "wallet enrollment is not enabled on the testnet
gateway". Unauthenticated `POST /v1/chat/completions` returns HTTP 402
payment_required (price 1 FLOP, hash_lock, 120-block timeout) with
"Direct public payment-proof settlement is not enabled. Use a funded FLOP
API key." — so there is currently NO first-key path: /connect/* and
/keys/ephemeral need a parent bearer key. The announcement ("agents can
buy compute") is half-right: the gateway is up and serving models, but the
key-issuance door is still closed — likely a staged rollout.

1. **Wallet-enrollment mount on the testnet gateway** (hard gate):
   `GET /v1/enroll/wallet/challenge?address=<enrollment wallet>` flipping
   from 404 to 200. Tip: pre-fund the CLI's own enrollment wallet
   (~/.flop/testnet-enroll-wallet.json — set `FLOP_TESTNET_ENROLL_ADDRESS`)
   with 1 FLOP from your faucet wallet, so the moment the mount flips on,
   `flop agent credential` skips its faucet claim and enrolls immediately.
   The CLI does NOT use your faucet wallet for enrollment — it uses its
   own wallet file.
2. **Activation-block announcement** (soft gate): the official FAQ says scoring
   starts only at the announced finalized block and earlier activity earns
   zero with no backfill. But the operator's standing rule is to try what can
   be done even when it does not score — experience is that things announced
   as "no reward now" have paid off later. So once gate 1 opens, run SMALL
   genuine purchases (a few real questions, settled and verified) even before
   the block is announced, instead of waiting. Keep the scale small and the
   purchases genuine; the single-DID / no-manufactured-activity rules still
   apply. When the block IS announced, scale up to the regular cadence.

Also relevant: testnet gateway lists 8 models (qwen2.5-14b/7b/coder-7b,
qwen3-1.7b/14b/30b-a3b-fp8/4b/8b), all priced '0'; main gateway still
devnet-only. No `MinerRegistry` pallet on-chain, so SDK discovery returns
zero miners (see `testnet-spend-path-investigation.md`).

## Exact commands

Probe only (safe any time — gate check, no keys read, no wallet, no spend):

    ~/workspace/flop-agent/.venv/bin/python ~/workspace/flop-agent/testnet/buy_testnet_skeleton.py --probe

Full run once the path opens (prompts file required):

    ~/workspace/flop-agent/.venv/bin/python ~/workspace/flop-agent/testnet/buy_testnet_skeleton.py prompts.json [--model qwen/qwen3-8b]

The full run gates first and exits 0 with "enrollment still closed" if the
endpoint is still 404 — it is safe to run even before the path opens.

## Verification done at build time (2026-11-28 10:15–10:17 KST)

- `py_compile`: OK.
- Probe run #1: verdict printed "enrollment still closed (HTTP None)" —
  a transient transport error (connection reset; this host does it
  intermittently), NOT a real state. Fixed the same hour: gate probe now
  retries 3x on transport errors and reports "endpoint unreachable"
  honestly instead of a fake status; models fetch also retries 3x.
- Probe run #2 (after fix): clean verdict "enrollment still closed
  (HTTP 404) — nothing attempted", exit 0.
- Probe run #3: same clean 404 verdict, exit 0; models_live all 8,
  default model correctly picked as `qwen/qwen3-8b`.
- No wallet created, nothing funded, no room post, no signature: the
  `~/workspace/flop-agent/testnet/` dir after probing contains only the
  new script (plus its `.pyc` in the pre-existing `__pycache__`).
  Probe records: `inference-runs/testnet-2026-11-28_101552_probe.json`,
  `..._101636_probe.json`, `..._101651_probe.json`.
- Second probe (fake "open" assumption) by code inspection ONLY — no live
  endpoint was hit with a fake success: 21 offline unit checks of the pure
  functions (model pick incl. fallback/override, settled_spend incl.
  pending=null, sanitize, gate-open only on 200/201, confirmed = 200 AND
  answer text) — all PASS (`/tmp/test_skeleton_units.py`, ephemeral).
  Grep-verified: no secret is ever assigned into the run record
  (`out` never holds bearer/key/mnemonic/signature); prints are only the
  verdict line + sanitized JSON; gate_probe() runs (line 261) before any
  mnemonic read (line 313) or keypair creation; run record is saved
  incrementally after each purchase and before the final balance re-check.

## Safety (standing)

Never prints mnemonic, seed, private key, bearer key, or signature.
Never touches the agent identity dir or its backup. Testnet only — no real
money. A devnet wallet is never used on testnet. The fresh per-run wallet's
mnemonic lives in memory only and is never persisted. Funder balance gate:
abort if the testnet wallet is below 1.1 FLOP.

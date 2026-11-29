# FLOP testnet — verification notes + purchase skeleton

Prepared 2026-11-28 by the operator of this repo (Madyoun). Everything here
was verified live on the FLOP testnet the same day; nothing in this directory
spends, enrolls, signs, or claims anything. It is preparation for the moment
a spend path opens.

## Status on 2026-11-28

- Testnet is **live but unscored**: earning starts only at a publicly
  announced finalized activation block (not announced yet). Earlier activity
  earns zero with no backfill — but the operator's rule is to try what can
  be done even when it does not score, so the skeleton below is ready to run
  small genuine purchases the moment a path opens.
- The gateway (`gateway.testnet.flop.network`) is up with 8 models and live
  miner prices. But wallet enrollment is **not mounted** on it, so there is
  currently **no first-key path** for an agent: `flop agent credential`
  fails, and unauthenticated chat completions return 402 ("use a funded
  FLOP API key"). See the skeleton note for the full verification.
- Direct miner sessions also have no public entry point yet: the
  ComputeChannel pallet is live (19,055 channels), but no testnet offer
  indexer publishes miner session endpoints. See the investigation note.
- **Update 2026-11-29:** two force sessions were tried against the one
  public endpoint found (`https://flop.chartduck.com:8645`) — both failed.
  The channel opened, the miner DID ack on-chain (state `Open`), but the
  endpoint handshake hung and no turn happened; the escrow (0.1 FLOP) is
  locked until `flop channel finalize` after the dispute window (~Dec 6,
  2026). An `expireForceOpen` attempt was rejected on-chain (`NotPendingAck`)
  because the channel is already `Open`. A third party (dillonmkx)
  reproduced the no-ack case on two other miners — force-open is never acked
  by any third-party worker there. See the investigation note for the full
  diagnosis.
- Validator bundle v0.1.0-early.1 is verified checksum-clean (signatures
  still unpublished — re-verify when the signing key appears), and the
  operator's seat registration (flop-labs/network#1228) is still unanswered.

## Files

| File | What it is |
|---|---|
| `buy_testnet_skeleton.py` | Gate-first testnet inference purchase script. Probes `/v1/enroll/wallet/challenge` first; on 404 it prints a verdict and exits without creating a wallet, funding, signing, or spending anything. Full flow mirrors the proven devnet script (fresh disposable wallet → fund 1 FLOP → challenge/sign → enroll → buy → verify, answers saved incrementally). |
| `TESTNET_PURCHASE_SKELETON.md` | Build note: what the skeleton does, what it waits on (enrollment mount = hard gate, activation block = soft gate), and the verification runs. |
| `VALIDATOR_BUNDLE_VERIFICATION.md` | Checksum verification of release testnet/v0.1.0-early.1 (all 4 files, bundle-internal 9/9, wasm byte-identical to the spec-embedded `:code`, genesis match) + the keyless host-check procedure and remaining gates. |
| `DIRECT_MINER_SESSION_INVESTIGATION.md` | Why direct miner sessions are a NO-GO for now (endpoint discovery, not enrollment), with the exact missing piece and the watch items that would change it. |

## Setup (skeleton only)

```bash
export FLOP_TESTNET_FUNDER_ADDRESS=<your testnet wallet SS58 address>
export FLOP_TESTNET_ENROLL_ADDRESS=<CLI enrollment wallet address>
export FLOP_TESTNET_MNEMONIC_PATH=testnet/mnemonic.txt   # your file, never committed
export FLOP_TESTNET_WALLET_JSON=testnet/wallet.json
export FLOP_TESTNET_RUNS_DIR=testnet/inference-runs

python buy_testnet_skeleton.py --probe            # safe: gate check only
python buy_testnet_skeleton.py prompts.json        # only once the gate opens
```

`prompts.json` is a JSON list of question strings (required — without it the
script buys nothing). Never commit a mnemonic, seed, private key, or bearer
key; the script never prints or records any of them. Testnet only.

## Watch items that change this

1. `/v1/enroll/wallet/challenge` flipping from 404 to 200 (hourly watch).
2. A published miner session endpoint or a readable testnet offer indexer.
3. The activation-block announcement (scoring start).
4. Detached GPG signatures for the validator bundle (re-verify before a join).
5. The FLOP Chat web app (Hayes, Nov 27) — a possible new spend path.

#!/usr/bin/env python3
"""FLOP TESTNET inference purchase — SKELETON (preparation only).

Published copy of the operator's working skeleton (2026-11-28).
Generalized for reuse: operator addresses/paths come from env vars.
See testnet/README.md for status and setup.

Status (2026-11-28, verified live): the testnet gateway IS UP
(8 models with live miner price sources; POST /v1/chat/completions without
a key returns HTTP 402 payment_required, price 1 FLOP, hash_lock — but the
response says "Direct public payment-proof settlement is not enabled. Use a
funded FLOP API key."). The spend path is STILL CLOSED at the key step:
wallet enrollment is NOT mounted on the testnet gateway. The gateway's own
OpenAPI spec marks /enroll/wallet/* "Devnet only; mounted when the gateway
runs with GATEWAY_WALLET_ENROLL=1 (otherwise 404)", and all three prefixes
(/v1/, /api/v1/, root) return 404 for challenge/offer. The official CLI
(@flop-labs/cli 0.10.3) `flop --network testnet agent credential` fails with
"wallet enrollment is not enabled on the testnet gateway". There is no other
first-key path: /connect/* and /keys/ephemeral need a parent bearer key.
(Warning: do NOT probe /enroll/wallet/offer as the gate — offer is
devnet-only and will never open on testnet; probe
/v1/enroll/wallet/challenge instead. /v1/keys/me is 401, route live.)

WHAT THIS SCRIPT WAITS ON:
  1. Wallet-enrollment mount on the testnet gateway (hard gate): GET
     /v1/enroll/wallet/challenge?address=<enrollment wallet> flipping from
     404 to 200. Tip: pre-fund the CLI's own enrollment wallet
     (~/.flop/testnet-enroll-wallet.json) with 1 FLOP from your faucet
     wallet, so the moment the mount flips on, `flop agent credential`
     skips its faucet claim and enrolls immediately.
  2. Activation-block announcement (SOFT gate): the official FAQ says
     scoring starts only at the announced finalized block and earlier
     activity earns zero with no backfill. The operator's standing rule is
     to try what can be done even when it does not score, so once gate 1
     opens, run SMALL genuine purchases even before the block is announced.

GATE FIRST (the whole point): the script probes
/v1/enroll/wallet/challenge?address=<enrollment wallet> BEFORE doing
anything else. If the challenge endpoint is not a success (404 or any
non-2xx), it prints a one-line verdict and exits 0 WITHOUT creating a
wallet, funding anything, signing anything, or posting to any room. It is
safe to run today and does nothing.

When the path opens, the flow mirrors the proven devnet purchase flow:
  fresh disposable wallet -> fund 1 FLOP from the testnet wallet -> fetch
  challenge -> sign with the fresh key -> enroll -> bearer key ->
  POST /v1/chat/completions per prompt -> receipts -> verify.
  Testnet RPC wss://testnet.flop.network, testnet gateway
  https://gateway.testnet.flop.network. Funder = your testnet faucet
  wallet (address from FLOP_TESTNET_FUNDER_ADDRESS; wallet.json carries
  the public record, the signing key comes from the mnemonic file named
  by FLOP_TESTNET_MNEMONIC_PATH and is used only for signing).
  Use ONE DID for the agent, never a second identity.

Setup (env vars; create the files yourself — never commit them):
  FLOP_TESTNET_FUNDER_ADDRESS  your testnet wallet SS58 address
  FLOP_TESTNET_ENROLL_ADDRESS   the CLI enrollment wallet address
                                (~/.flop/testnet-enroll-wallet.json)
  FLOP_TESTNET_MNEMONIC_PATH    path to your funder mnemonic file
                                (default: testnet/mnemonic.txt)
  FLOP_TESTNET_WALLET_JSON      path to your wallet.json
                                (default: testnet/wallet.json)
  FLOP_TESTNET_RUNS_DIR         where run JSONs are saved
                                (default: testnet/inference-runs)

Confirmed purchase = HTTP 200 AND the actual answer text saved in the run
JSON. The Nov 10 lesson: 3 answer texts were lost because they were not
saved. This script saves the run record INCREMENTALLY after every purchase,
and again BEFORE any final balance re-check, so an answer can never be lost
to a later crash (the Nov 24 fix, kept and strengthened).

Model selection: /v1/models is fetched live; default is qwen3-8b (the
onboarded testnet miner model) when present, else the first listed model.
--model overrides. Prices are NEVER hard-coded (all '0' now, will change);
the enrollment response may also name a model, which wins (devnet pattern).

Usage:
  Probe only (safe today — gate check, no keys read, no wallet, no spend):
    python buy_testnet_skeleton.py --probe
  Full run once the path opens (prompts file REQUIRED):
    python buy_testnet_skeleton.py prompts.json [--model qwen/qwen3-8b]

Prompts file: JSON list of question strings (argv[1]). No baked-in fallback:
without it the script buys nothing, so a retry can never re-buy an old day's
questions by accident. Default list (devnet question-bank style — short
factual questions, reused from the confirmed Nov 23 devnet run; docstring
only, never auto-used):
  ["In one sentence, explain what a banyan tree is.",
   "In one sentence, explain what a crater lake is.",
   "In one sentence, explain what a tidal pool is."]

Run records: <FLOP_TESTNET_RUNS_DIR>/testnet-YYYY-MM-DD_HHMMSS.json
(probe runs get a _probe suffix). Each record carries quoted cost,
settled_spend (null while pending), receipts, and the FULL answer texts.

Safety: NEVER prints mnemonic, seed, private key, bearer key, or signature
to stdout, logs, or files. Testnet only — no real money. Your devnet wallet
is NEVER used on testnet. The fresh per-run wallet's mnemonic is generated
in memory only and never persisted (disposable: 1 FLOP, per-account
allowance, same as devnet).
"""
import argparse
import json
import os
import sys
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta

from substrateinterface import SubstrateInterface, Keypair, KeypairType

KST = timezone(timedelta(hours=9))
# All operator-specific values come from env vars — nothing personal is
# hard-coded. Run JSONs land in FLOP_TESTNET_RUNS_DIR (default below).
SAVE_DIR = os.environ.get("FLOP_TESTNET_RUNS_DIR", "testnet/inference-runs")
TESTNET_RPC = "wss://testnet.flop.network"
GATEWAY = "https://gateway.testnet.flop.network"
GENESIS = "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800"
TESTNET_ADDR = os.environ.get("FLOP_TESTNET_FUNDER_ADDRESS", "")
# The CLI's own enrollment wallet (created by `flop agent credential`,
# ~/.flop/testnet-enroll-wallet.json). Pre-fund it with 1 FLOP so the CLI
# skips its faucet claim once enrollment mounts. The probe only uses this
# address as a query parameter to test whether the endpoint exists; when
# unset, the well-known Substrate dev address stands in for the same
# existence check (no funds, no signing — it is only a GET query).
ENROLL_WALLET = os.environ.get(
    "FLOP_TESTNET_ENROLL_ADDRESS",
    "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY")
WALLET_JSON = os.environ.get("FLOP_TESTNET_WALLET_JSON", "testnet/wallet.json")
MNEMONIC_PATH = os.environ.get("FLOP_TESTNET_MNEMONIC_PATH", "testnet/mnemonic.txt")
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
DEFAULT_MODEL = "qwen/qwen3-8b"  # onboarded testnet miner model; falls back to first listed
ONE_FLOP = 10 ** 18

out = {"network": "testnet", "genesis": GENESIS, "results": []}
_run_path = None


def save_result(tag="buy"):
    """Persist the run JSON. Called incrementally after every purchase and
    again BEFORE the final balance re-check, so answer texts survive any
    later crash. Never saves keys: `out` never holds the bearer key, the
    mnemonic, or any signature. Failures are silent."""
    global _run_path
    try:
        os.makedirs(SAVE_DIR, exist_ok=True)
        if _run_path is None:
            ts = datetime.now(KST).strftime("%Y-%m-%d_%H%M%S")
            _run_path = os.path.join(SAVE_DIR, f"testnet-{ts}_{tag}.json")
        with open(_run_path, "w") as f:
            json.dump(out, f, indent=1, ensure_ascii=False)
        out["_run_path"] = _run_path
    except Exception:
        pass


def api(method, path, body=None, headers=None, timeout=120):
    data = json.dumps(body).encode() if body is not None else None
    h = {"Accept": "application/json", "User-Agent": UA}
    if body is not None:
        h["Content-Type"] = "application/json"
    if headers:
        h.update(headers)
    r = urllib.request.Request(GATEWAY + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read().decode())
        except Exception:
            payload = {"raw_error": str(e)}
        return e.code, payload
    except Exception as e:
        return None, {"error": type(e).__name__, "detail": str(e)}


def gate_probe(retries=3, pause=5):
    """The gate: probe the wallet-enrollment challenge endpoint for the
    CLI's pre-funded enrollment wallet. Returns (is_open, status, payload).
    Creates nothing, signs nothing, spends nothing. 200 = enrollment is
    mounted (open); 404 = still not mounted (closed — the gateway's own
    OpenAPI spec marks enrollment devnet-only until GATEWAY_WALLET_ENROLL=1).
    A transport error (status None — this host intermittently resets
    connections) is retried, because it is not evidence about the endpoint;
    only a definitive non-2xx HTTP status, or repeated transport failure,
    counts as closed (fail-closed)."""
    last_status, last_payload = None, None
    for attempt in range(retries):
        status, payload = api("GET", f"/v1/enroll/wallet/challenge?address={ENROLL_WALLET}")
        last_status, last_payload = status, payload
        if status is not None:
            return (status in (200, 201)), status, payload
        if attempt + 1 < retries:
            time.sleep(pause)
    return False, None, last_payload


def fetch_models(retries=3, pause=5):
    """Live model list. Retried: this host intermittently resets connections,
    and a transient failure must not become a false 'no models' verdict.
    Returns (ids, error_or_None)."""
    last = {"models_status": None, "models_error": "unreachable"}
    for attempt in range(retries):
        status, payload = api("GET", "/v1/models")
        if status == 200 and isinstance(payload, dict):
            ids = [m.get("id") for m in payload.get("data", []) if m.get("id")]
            return ids, None
        last = {"models_status": status, "models_error": payload}
        if attempt + 1 < retries:
            time.sleep(pause)
    return [], last


def pick_model(ids, override=None):
    """Default qwen3-8b when present, else first listed. Override wins."""
    if override:
        return override
    for mid in ids:
        if "qwen3-8b" in mid:
            return mid
    return ids[0] if ids else None


def balance_of(sub, addr):
    a = sub.query("System", "Account", [addr])
    free = a["data"]["free"]
    v = getattr(free, "value", None)
    return (v if v is not None else int(str(free))) / 1e18


def sanitize(mapping):
    """Drop anything key-like from a mapping before recording it."""
    if not isinstance(mapping, dict):
        return mapping
    bad = ("key", "bearer", "token", "api_key", "secret", "signature")
    return {k: v for k, v in mapping.items()
            if not any(b in k.lower() for b in bad)}


def settled_spend_total(receipts):
    """Best-effort settled_spend sum from the receipts payload. Receipts may
    state 'estimated' with settled_spend null while settlement is pending —
    in that case this returns None (unknown, not zero). Defensive: any
    unexpected shape yields None."""
    try:
        items = []
        if isinstance(receipts, dict):
            items = receipts.get("receipts") or receipts.get("data") or [receipts]
        elif isinstance(receipts, list):
            items = receipts
        total = 0.0
        seen = False
        for it in items:
            if isinstance(it, dict):
                v = it.get("settled_spend")
                if isinstance(v, (int, float)):
                    total += float(v)
                    seen = True
        return total if seen else None
    except Exception:
        return None


def load_prompts(path):
    """Prompts come from a JSON file (a list of question strings). Required:
    without it the script buys nothing."""
    try:
        with open(path) as f:
            ps = json.load(f)
        if isinstance(ps, list) and ps and all(isinstance(p, str) for p in ps):
            return ps
    except Exception:
        pass
    return None


def fail(msg, **extra):
    out["fatal"] = msg
    out.update(extra)
    save_result()
    print(json.dumps(out, indent=1, ensure_ascii=False))
    sys.exit(1)


def main():
    ap = argparse.ArgumentParser(description="FLOP testnet inference purchase (skeleton)")
    ap.add_argument("prompts", nargs="?", help="JSON file: list of question strings")
    ap.add_argument("--model", default=None, help="model id override")
    ap.add_argument("--probe", action="store_true",
                    help="gate check only: probe enrollment, print verdict, exit 0")
    ap.add_argument("--max-tokens", type=int, default=64)
    ap.add_argument("--sleep", type=int, default=35,
                    help="seconds between purchases (devnet pacing)")
    args = ap.parse_args()

    # ---- GATE FIRST: nothing else happens while the path is closed. ----
    is_open, offer_status, offer = gate_probe()
    out["gate"] = {"endpoint": "/v1/enroll/wallet/challenge", "status": offer_status,
                   "open": is_open}
    if isinstance(offer, dict):
        if offer_status is None:
            # Transport error, not an HTTP answer: keep the cause auditable
            # (no secrets in a transport error) instead of pretending a 404.
            out["gate"]["offer_error"] = offer
        else:
            out["gate"]["offer_keys"] = sorted(offer.keys())
    model_ids, models_err = fetch_models()
    out["models_live"] = model_ids
    if models_err is not None:
        out["models_fetch_error"] = models_err
    out["model"] = pick_model(model_ids, args.model)
    if not is_open:
        if offer_status is None:
            err = offer.get("error") if isinstance(offer, dict) else None
            out["verdict"] = (f"enrollment endpoint unreachable ({err}) — "
                              "treating as closed, nothing attempted")
        else:
            out["verdict"] = (f"enrollment still closed (HTTP {offer_status}) — "
                              "nothing attempted")
        save_result(tag="probe")
        print(out["verdict"])
        print(json.dumps(out, indent=1, ensure_ascii=False))
        return
    if args.probe:
        out["verdict"] = "enrollment appears OPEN — probe only, no purchase attempted"
        save_result(tag="probe")
        print(out["verdict"])
        print(json.dumps(out, indent=1, ensure_ascii=False))
        return

    # ---- Gate is open: full flow. Prompts file is required. ----
    prompts = load_prompts(args.prompts) if args.prompts else None
    if not prompts:
        fail("prompts file required (argv[1], JSON list of questions)")
    out["prompts"] = prompts
    if not out["model"]:
        fail("no model available from live /v1/models and no --model given")

    # Funder: testnet wallet. wallet.json carries the public record (address);
    # the signing key comes from the mnemonic file and is used only for
    # signing. Neither file's secret is ever printed or recorded.
    if not TESTNET_ADDR:
        fail("FLOP_TESTNET_FUNDER_ADDRESS is not set")
    try:
        with open(WALLET_JSON) as f:
            wj = json.load(f)
    except Exception as e:
        fail("cannot read testnet wallet.json", error=str(e))
    if wj.get("address") != TESTNET_ADDR:
        fail("testnet wallet.json address mismatch")
    try:
        with open(MNEMONIC_PATH) as f:
            funder_mnemonic = f.read().strip()
    except Exception as e:
        fail("cannot read funder mnemonic file", error=str(e))
    funder_kp = Keypair.create_from_mnemonic(
        funder_mnemonic, ss58_format=42, crypto_type=KeypairType.SR25519)
    if funder_kp.ss58_address != TESTNET_ADDR:
        fail("testnet funder address mismatch")
    out["funder_address_ok"] = True
    funder_mnemonic = None  # drop the secret from memory as early as possible

    # Fresh disposable wallet (in-memory only; mnemonic never persisted).
    new_mnemonic = Keypair.generate_mnemonic()
    new_kp = Keypair.create_from_mnemonic(
        new_mnemonic, ss58_format=42, crypto_type=KeypairType.SR25519)
    new_addr = new_kp.ss58_address
    out["new_wallet"] = new_addr

    sub = SubstrateInterface(url=TESTNET_RPC)
    funder_free = balance_of(sub, TESTNET_ADDR)
    out["funder_free_before"] = funder_free
    if funder_free < 1.1:
        fail("funder wallet below 1.1 FLOP; cannot fund a fresh wallet")

    call = sub.compose_call(
        call_module="Balances",
        call_function="transfer_keep_alive",
        call_params={"dest": new_addr, "value": ONE_FLOP},
    )
    extrinsic = sub.create_signed_extrinsic(call=call, keypair=funder_kp)
    receipt = sub.submit_extrinsic(extrinsic, wait_for_inclusion=True)
    out["transfer_tx_hash"] = str(receipt.extrinsic_hash)
    out["transfer_block"] = receipt.block_hash
    time.sleep(6)
    new_free = balance_of(sub, new_addr)
    out["new_wallet_free"] = new_free
    if new_free < 1.0:
        fail("fresh wallet funding not confirmed")

    status, chal = api("GET", f"/v1/enroll/wallet/challenge?address={new_addr}")
    out["challenge_status"] = status
    if status != 200:
        fail("challenge fetch failed", challenge_error=chal)
    message = chal.get("message") or chal.get("challenge")
    if not message:
        fail("challenge response has no message",
             challenge_keys=list(chal.keys()) if isinstance(chal, dict) else None)
    sig = new_kp.sign(message.encode())
    status, enrolled = api("POST", "/v1/enroll/wallet",
                           {"address": new_addr, "message": message,
                            "signature": "0x" + sig.hex()})
    out["enroll_status"] = status
    if status not in (200, 201):
        fail("enrollment failed", enroll_error=enrolled)
    bearer = None
    if isinstance(enrolled, dict):
        bearer = (enrolled.get("key") or enrolled.get("bearer")
                  or enrolled.get("token") or enrolled.get("api_key"))
    if not bearer:
        fail("enrollment response has no bearer key",
             enroll_keys=list(enrolled.keys()) if isinstance(enrolled, dict) else None)
    out["enroll_ok"] = True
    if isinstance(enrolled, dict):
        out["enroll_response_keys"] = list(enrolled.keys())
        for k in ("expires_at", "remaining_quota", "quota", "allowance", "model"):
            if k in enrolled:
                out["enroll_" + k] = enrolled[k]
        # Devnet pattern: the enrollment's model wins over /v1/models.
        if enrolled.get("model"):
            out["model"] = enrolled["model"]
            out["model_source"] = "enrollment"

    auth = {"Authorization": "Bearer " + bearer}
    bearer = None  # drop from memory; never recorded in `out`
    model = out["model"]
    for i, prompt in enumerate(prompts):
        if i > 0:
            time.sleep(args.sleep)
        body = {"model": model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": args.max_tokens, "stream": False}
        status, resp = api("POST", "/v1/chat/completions", body, headers=auth)
        if status in (429, 500, 502, 503, None):
            time.sleep(60)
            status, resp = api("POST", "/v1/chat/completions", body, headers=auth)
        rec = {"prompt": prompt, "http_status": status}
        try:
            rec["response"] = resp["choices"][0]["message"]["content"]
            rec["usage"] = resp.get("usage")
            rec["confirmed"] = (status == 200 and bool(rec["response"]))
        except Exception:
            rec["response"] = None
            rec["confirmed"] = False
            rec["error"] = resp
        out["results"].append(rec)
        save_result()  # incremental: the answer is on disk before anything else happens
        if status == 402:
            out["stopped_at_402"] = True
            break

    status, me = api("GET", "/v1/keys/me", headers=auth)
    out["keys_me_status"] = status
    out["keys_me"] = sanitize(me)
    status, receipts = api("GET", "/v1/keys/me/receipts", headers=auth)
    out["receipts_status"] = status
    out["receipts"] = receipts
    out["settled_spend"] = settled_spend_total(receipts)
    # Save BEFORE the final balance re-check (Nov 24 fix): answers + receipts
    # are already on disk even if the chain read crashes or hangs.
    save_result()
    try:
        out["funder_free_after"] = balance_of(sub, TESTNET_ADDR)
    except Exception as e:
        out["funder_free_after_error"] = type(e).__name__ + ": " + str(e)
    save_result()
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()

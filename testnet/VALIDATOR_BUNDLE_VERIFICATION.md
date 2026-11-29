# Validator bundle verification — FLOP Testnet v0.1.0-early.1

Verified 2026-11-28 10:13–10:16 KST by the operator (independent re-check of the published release).
Files: the 4 release files + .sha256 sidecars and the extracted bundle-0.5.0-testnet.2/.

## Release
- Tag testnet/v0.1.0-early.1, pre-release, published 2026-11-26T04:32:18Z.
- **Signatures: NOT published.** Release body: "detached GPG signatures for these files will be attached once the FLOP release-signing key is published. Until then, verify every download against the SHA-256 values below and the .sha256 files." All verification below is checksum-only, NOT signature verification.

## File checksums — all OK
| File | Size | SHA-256 (sidecar + release body agree) | Result |
|---|---|---|---|
| flop_testnet-918abd58fb16306b.raw.json | 5,104,077 | 485ecb44635609ab261ea3002c3c9fdc7a5dab38caf28a86f654cadf443893be | OK |
| validator-public-testnet-0.5.0-testnet.2.tar.gz | 2,901,936 | 0ac7c12748c50ef80cf39a8209a2f3f04ee1a36c20ebe533ea1e0f0fc4ebe103 | OK |
| flop-testnet-918abd58fb16306b-linux-amd64.tar.gz | 40,330,690 | 20055d4c757666ea49079c2468f1efe8ab184209d679d032b75a54e6229c08af | OK |
| flop_testnet-918abd58fb16306b.runtime.wasm | 2,531,707 | cc1f6fb1daec92b6e30a3da70274b95bac473d58ed4621e3e3551f170ad3dda9 | OK |

## Chain spec identity (raw JSON)
- name: FLOP Testnet, id: flop_testnet, chainType: Live, protocolId: flop-testnet
- properties: ss58Format 42, tokenDecimals 18, tokenSymbol FLOP — matches the live chain exactly.
- Genesis block zero (release body + manifest): 0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800 — matches the live testnet genesis verified 2026-11-25.

## Runtime cross-check — matches
- Standalone wasm BLAKE2b-256: d62d827851a2422b73589820e495137172306700211ed3b0a7622fb6e76fa858 — equals the release body's "Runtime BLAKE2b-256".
- The spec's embedded :code (2,531,707 bytes) is BYTE-IDENTICAL to the standalone wasm file (same BLAKE2b-256).
- Note: the live runtime has since upgraded to spec version 1014038 (genesis runtime is 1014035); nodes pick that up from the chain.

## Validator bundle internals — all OK
- Bundle-internal SHA256SUMS: 9/9 OK (JOIN.md, chain.raw.json, da-public.nginx.conf, docker-compose.validator-join.yml, manifest.json, network-inputs.schema.json, network-inputs.v1.json, node-entrypoint.sh, sponsor-request.mjs).
- sponsor-request.mjs SHA-256: 84003946057399def491b44bcbda6a5523de07f26414bd546e5735444751ad70 — matches the release body.
- The bundle's chain.raw.json is the same file as the standalone raw spec (same SHA-256 485ecb44...).
- Manifest: profile public-testnet, version 0.5.0-testnet.2, **status signing-enabled, joinEnabled true**. network.chainId flop_testnet, genesisHash 0x918abd58..., chainSpecSha256 485ecb44.... Bootnodes boot-eu-1 + boot-sg-1 (testnet.flop.network); 6 reserved nodes era-t-v01..v06 (the founding validators). Images pinned by digest: node ghcr.io/flop-labs/flop-core/node-testnet:v0.1.486@sha256:811c84cc..., da-validator v0.1.469@sha256:403c85d3....
- The JOIN.md generic warning ("Testnet identity remains unpublished... Operations publishes a separate immutable signing bundle after the network's release gates pass") describes the Devnet bundle / general process; THIS testnet bundle's manifest already says signing-enabled + joinEnabled true. The remaining gate is seat confirmation, not the bundle.

## Host-check procedure (prep kit, docs.flop.network/testnet-validator-prep/, read 2026-11-28 10:15 KST)
- No keys, wallet, stake or signing. Keyless observer from the pinned node image.
- Requires: Linux amd64, Docker Engine 28+, inbound TCP 30333 open to the internet, RPC on loopback (127.0.0.1:9944).
- Steps: download raw spec + .sha256, verify (485ecb44...), `docker run` observer with the spec, then check: `chain_getBlockHash [0]` == 0x918abd58...; `system_health` shows peers and isSyncing false; a block hash a few blocks below the finalized head matches the same call against testnet.flop.network; record `system_localPeerId`, `docker restart`, same peer ID, repeat at a higher height; from another network `nc -vz <public IPv4> 30333` connects.
- Post the receipt on the registration issue (#1228): image digest, genesis, both height/hash pairs with UTC times, peer ID before/after restart, reachability, provider + region. Never post seeds, keystores or node-key files.
- Join (after seat confirmation) with FLOP CLI 0.10.2+: `flop validator join --network testnet --bundle <extracted-bundle-dir> --public-ip <IPv4> --application flop-labs/network#<issue-number> --background`. Stake sponsored. NEVER run validators.register yourself (locks the account out of sponsorship). Sponsor request via bundled sponsor-request.mjs, DRY_RUN=1 first, only after FLOP confirms approval and while the join waits at awaiting_funding.

## Remaining gates (operator's position, 2026-11-28)
1. Seat confirmation for the operator's registration issue flop-labs/network#1228 — NO reply/comments as of 2026-11-28 10:10 KST.
2. A host — the operator's VM cannot run the host check (no Docker, no public IPv4, 1.5 shared cores / 446MB RAM vs 8 cores / 32GB / 4TB NVMe sizing), and a home PC cannot either (no public IPv4, no 4TB NVMe, not 24/7). Rental (~€122/mo Hetzner AX102-class) is a separate budget decision.
3. FLOP CLI 0.10.3+ (join command) — @flop-labs/cli latest is 0.10.3 on npm (verified 2026-11-28 12:28 KST; published Nov 27). It fixes `flop validator join` reaching `ready_for_promotion` once `session.setKeys` finalizes instead of stopping in `retry_pending`. Flop Labs' Nov 27 update: validators "can run the host check and queue up" — "Update your command line tool now." Use 0.10.3 when a join is ever attempted. (`validator doctor` needs --signer/--keystore even --offline; the keyless Docker observer stays the no-key host check.)
4. Sponsorship — automatic.open=false for validator (and miner) as of 2026-11-28 10:10 KST; per-seat sponsorship is requested via sponsor-request.mjs after approval. (Auto-sponsored validator seats were 13 by 16:52 KST the same day; automatic sponsorship itself still closed.)

## What this verification does NOT do
- It does not verify any signature (none published yet). When the FLOP release-signing key is published, re-verify with the detached GPG signatures before trusting the bundle for a real join.
- It does not run a node, generate keys, or register anything. Nothing was executed from the bundle; files were only downloaded, hashed, and read.

# Mint Radar Agent

## Summary
Mint Radar Agent is a hireable, read-only risk scanner for AI-agent NFT mints
on BNB Smart Chain / EVM. Paste a contract address and it reads the contract
on-chain, scores it out of 100, and explains the verdict — so you can vet a
mint before you ever touch it. Built for Merry Shipmas 2026 (Fetch.ai
"Hire Your Next Agent" + Nebius Token Factory Power-Up).

## Key features
- **Real tool execution, not vibes**: public BSC RPC reads (`eth_call`,
  `eth_getCode`, EIP-1967 proxy slots) + Sourcify verified-source check.
- **Transparent 100-point risk score**: Security 30 · Investor protection 25 ·
  Anti-manipulation 20 · Transparency 15 · Market viability 10. Points are
  awarded only for what was proved on-chain; every lost point is listed.
- **True mint type**: free (gas-only) vs paid is read from the contract's
  price getter, never from a project's website claim.
- **Owner-control detection**: pause / blacklist / fee setters / withdraw /
  upgrade / hidden mint selectors scanned in the deployed bytecode.
- **Open-model reasoning core**: the verdict is written by
  **Qwen/Qwen3-30B-A3B-Instruct-2507** served on **Nebius Token Factory**
  at endpoint **https://api.tokenfactory.nebius.com/v1/** (OpenAI-compatible).
  Model and endpoint are named in every reply. A deterministic fallback
  explanation is used if no Nebius key is configured, so the agent never blocks.
- **Read-only forever**: never mints, approves, signs, or moves funds.
- Responds in well under 20 seconds (measured ~6s per scan locally).

## Usage instructions
Chat with the agent on ASI:One / Agentverse and send a contract address:

```
Scan 0xAB6b18C626daaDd1ff7Cc45F402141153a5a9759
```

You get: name/symbol, verified-source status, minted vs cap, real mint
price/type, owner (renounced or not), proxy check, the 100-point score with
category breakdown and lost points, and a plain-language verdict.

Run it yourself:

```bash
pip install uagents requests
cp .env.example .env   # add NEBIUS_API_KEY
python3 agent.py --scan 0xAB6b18C626daaDd1ff7Cc45F402141153a5a9759  # CLI test
python3 agent.py       # run as a mailbox uAgent (Agentverse/ASI:One)
```

Hosted on Agentverse: create a blank Hosted Agent, paste `agent.py` into the
Build editor, add `NEBIUS_API_KEY` under .env/Secrets, delete the final
`agent.run()` block, and start it.

## Use cases / examples
- "Is this free mint actually free?" — price read from chain, not the site.
- "Is the source verified and can the owner drain funds?" — Sourcify match +
  `withdraw()`/owner-control scan.
- Comparing two mints side by side by score and lost points before deciding.

## Limitations and known issues
- Social filters from the full radar (verified X account, ≥10 unique
  mentions/24h, own-domain website) are not checked inside the chat agent;
  anything unverifiable is reported as unavailable, never invented.
- Holder concentration and liquidity depth need an indexer and are not faked
  from RPC alone, so Market viability is capped accordingly.
- Some contracts expose no price/supply getters; those fields report
  "unavailable" and lose the related points.
- Not financial advice. A high score is not a guarantee of safety.

## Metadata and credits
- Author: Al Hafid (@alx, Merry Shipmas 2026), solo builder.
- Framework: Fetch.ai uAgents + Agent Chat Protocol (ACP), Agentverse hosted,
  discoverable on ASI:One.
- Reasoning model: Qwen/Qwen3-30B-A3B-Instruct-2507 via Nebius Token Factory,
  endpoint https://api.tokenfactory.nebius.com/v1/ (override with
  `NEBIUS_MODEL` / `NEBIUS_BASE_URL`).
- Data: public BNB Smart Chain RPC + Sourcify.
- Keywords: nft mint scanner, ai agent mint, bsc, contract risk score,
  rug check, verified source, free mint checker.

"""Mint Radar Agent — hireable AI-agent mint scanner for BSC/EVM.

Built for Merry Shipmas 2026:
- Main challenge: Fetch.ai "Hire Your Next Agent" (Agentverse + ASI:One, Agent Chat Protocol)
- Power-Up: Nebius Token Factory open model as the reasoning core
  Model:    Qwen/Qwen3-30B-A3B-Instruct-2507 (default, override with NEBIUS_MODEL)
  Endpoint: https://api.tokenfactory.nebius.com/v1/ (OpenAI-compatible)

Give the agent a BSC/EVM contract address; it reads the contract on-chain
(public RPC + Sourcify), computes a transparent 100-point risk score, and
asks the Nebius open model to explain the verdict. Without a Nebius key it
falls back to a deterministic explanation, so it never blocks.

Read-only forever: this agent never mints, approves, signs, or moves funds.

Run locally (CLI test, no uAgents needed):
    python3 agent.py --scan 0xAB6b18C626daaDd1ff7Cc45F402141153a5a9759
Run as a local/mailbox uAgent:
    pip install uagents requests && python3 agent.py
Hosted on Agentverse: paste this whole file into the hosted agent's Build
editor, put NEBIUS_API_KEY in .env/Secrets, and delete the agent.run() block
at the bottom (Agentverse runs it for you).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from uuid import uuid4

# --------------------------------------------------------------------------
# Config (env only; never hard-code keys)
# --------------------------------------------------------------------------
NEBIUS_API_KEY = os.environ.get("NEBIUS_API_KEY", "")
NEBIUS_MODEL = os.environ.get("NEBIUS_MODEL", "Qwen/Qwen3-30B-A3B-Instruct-2507")
NEBIUS_BASE_URL = os.environ.get(
    "NEBIUS_BASE_URL", "https://api.tokenfactory.nebius.com/v1"
)
BSC_RPC = os.environ.get("BSC_RPC", "https://bsc-dataseed.bnbchain.org")
CHAIN_ID = int(os.environ.get("CHAIN_ID", "56"))  # 56 = BNB Smart Chain
SOURCIFY = "https://sourcify.dev/server/v2/contract"

ADDR_RE = re.compile(r"0x[0-9a-fA-F]{40}")
ZERO = "0x" + "0" * 40
# EIP-1967 proxy slots
IMPL_SLOT = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"
ADMIN_SLOT = "0xb53127684a568b3173ae13b9f8a6016e243e63b6e8ee1178d6a717850b5d6103"

# --------------------------------------------------------------------------
# Minimal Keccak-256 (Ethereum flavour) so selectors need no dependencies
# --------------------------------------------------------------------------
_RC = [
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A,
    0x8000000080008000, 0x000000000000808B, 0x0000000080000001,
    0x8000000080008081, 0x8000000000008009, 0x000000000000008A,
    0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089,
    0x8000000000008003, 0x8000000000008002, 0x8000000000000080,
    0x000000000000800A, 0x800000008000000A, 0x8000000080008081,
    0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
]
_R = [
    [0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61],
    [28, 55, 25, 21, 56], [27, 20, 39, 8, 14],
]
_MASK = (1 << 64) - 1


def _rol(x: int, n: int) -> int:
    return ((x << n) | (x >> (64 - n))) & _MASK if n else x


def keccak256(data: bytes) -> bytes:
    rate = 136
    padded = bytearray(data)
    padded.append(0x01)
    while len(padded) % rate != rate - 1:
        padded.append(0)
    padded.append(0x80)
    s = [[0] * 5 for _ in range(5)]
    for off in range(0, len(padded), rate):
        block = padded[off:off + rate]
        for i in range(rate // 8):
            s[i % 5][i // 5] ^= int.from_bytes(block[i * 8:(i + 1) * 8], "little")
        for rnd in range(24):
            c = [s[x][0] ^ s[x][1] ^ s[x][2] ^ s[x][3] ^ s[x][4] for x in range(5)]
            d = [c[(x - 1) % 5] ^ _rol(c[(x + 1) % 5], 1) for x in range(5)]
            for x in range(5):
                for y in range(5):
                    s[x][y] ^= d[x]
            b = [[0] * 5 for _ in range(5)]
            for x in range(5):
                for y in range(5):
                    b[y][(2 * x + 3 * y) % 5] = _rol(s[x][y], _R[x][y])
            for x in range(5):
                for y in range(5):
                    s[x][y] = b[x][y] ^ ((~b[(x + 1) % 5][y]) & b[(x + 2) % 5][y]) & _MASK
            s[0][0] ^= _RC[rnd]
    out = b""
    for i in range(4):
        out += s[i % 5][i // 5].to_bytes(8, "little")
    return out


def selector(sig: str) -> str:
    return keccak256(sig.encode()).hex()[:8]


# --------------------------------------------------------------------------
# Tiny JSON-RPC + HTTP helpers (stdlib only; works on Agentverse hosted)
# --------------------------------------------------------------------------
try:
    import requests as _requests
except ImportError:  # pragma: no cover
    _requests = None


def _post_json(url: str, payload: dict, headers: dict | None = None,
               timeout: float = 8.0) -> dict:
    hdrs = {"User-Agent": "mint-radar-agent/1.0", **(headers or {})}
    if _requests is not None:
        resp = _requests.post(url, json=payload, headers=hdrs, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **hdrs}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def _get_json(url: str, timeout: float = 8.0) -> dict:
    if _requests is not None:
        resp = _requests.get(
            url, headers={"User-Agent": "mint-radar-agent/1.0"}, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    req = urllib.request.Request(
        url, headers={"User-Agent": "mint-radar-agent/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


RPC_FALLBACKS = [
    "https://bsc-dataseed1.bnbchain.org",
    "https://bsc-dataseed2.bnbchain.org",
    "https://bsc-rpc.publicnode.com",
]


def rpc(method: str, params: list):
    # One dead public RPC must not kill the hire: walk the fallback list
    # (5s each) instead of retrying the same endpoint three times.
    endpoints = [BSC_RPC] + [u for u in RPC_FALLBACKS if u != BSC_RPC]
    last_exc: Exception | None = None
    for url in endpoints:
        try:
            out = _post_json(url, {"jsonrpc": "2.0", "id": 1,
                                   "method": method, "params": params},
                             timeout=5.0)
            break
        except Exception as exc:
            last_exc = exc
    else:
        raise RuntimeError(str(last_exc))
    if "error" in out:
        raise RuntimeError(str(out["error"]))
    return out["result"]


def eth_call(addr: str, sig: str) -> str | None:
    try:
        res = rpc("eth_call", [{"to": addr, "data": "0x" + selector(sig)}, "latest"])
        return res if res and res != "0x" else None
    except Exception:
        return None


def decode_uint(raw: str | None) -> int | None:
    try:
        return int(raw, 16) if raw else None
    except Exception:
        return None


def decode_bool(raw: str | None) -> bool | None:
    v = decode_uint(raw)
    return None if v is None else bool(v)


def decode_addr(raw: str | None) -> str | None:
    if not raw or len(raw) < 42:
        return None
    return "0x" + raw[-40:].lower()


def decode_string(raw: str | None) -> str | None:
    if not raw:
        return None
    try:
        data = bytes.fromhex(raw[2:])
        if len(data) == 32:  # bytes32 symbol/name
            return data.rstrip(b"\x00").decode(errors="ignore") or None
        off = int.from_bytes(data[:32], "big")
        ln = int.from_bytes(data[off:off + 32], "big")
        return data[off + 32:off + 32 + ln].decode(errors="ignore") or None
    except Exception:
        return None


# --------------------------------------------------------------------------
# Contract scan + 100-point risk score (radar rubric, proved points only)
# --------------------------------------------------------------------------
OWNER_CONTROL_SIGS = [
    "pause()", "unpause()", "blacklist(address)", "setFee(uint256)",
    "setTax(uint256)", "setPrice(uint256)", "withdraw()",
    "upgradeTo(address)", "mint(address,uint256)",
]
PRICE_SIGS = ["price()", "mintPrice()", "cost()", "mintCost()", "PRICE()"]
CAP_SIGS = ["maxSupply()", "MAX_SUPPLY()", "totalCap()", "supplyCap()"]


def scan_contract(addr: str) -> dict:
    addr = addr.lower()
    facts: dict = {"address": addr, "chain_id": CHAIN_ID, "verified": "unavailable"}
    code = rpc("eth_getCode", [addr, "latest"])
    facts["is_contract"] = bool(code and code != "0x")
    code_hex = (code or "0x")[2:].lower()
    facts["code_bytes"] = len(code_hex) // 2
    if not facts["is_contract"]:
        return facts

    # Verified source (Sourcify v2)
    try:
        meta = _get_json(f"{SOURCIFY}/{CHAIN_ID}/{addr}")
        match = meta.get("match") or (meta.get("runtimeMatch") or meta.get("creationMatch"))
        facts["verified"] = match or "no"
    except Exception as exc:
        # Sourcify answers 404 for contracts it has never seen = not verified
        if "404" in str(exc):
            facts["verified"] = "no"

    # Proxy check (EIP-1967)
    impl = decode_addr(rpc("eth_getStorageAt", [addr, IMPL_SLOT, "latest"]))
    admin = decode_addr(rpc("eth_getStorageAt", [addr, ADMIN_SLOT, "latest"]))
    facts["proxy_impl"] = impl if impl and impl != ZERO else None
    facts["proxy_admin"] = admin if admin and admin != ZERO else None

    # All getters in parallel — keeps the hire under the 20s budget even on
    # slow public RPCs.
    from concurrent.futures import ThreadPoolExecutor

    sigs = (["name()", "symbol()", "totalSupply()", "owner()", "getOwner()",
             "paused()"] + PRICE_SIGS + CAP_SIGS)
    with ThreadPoolExecutor(max_workers=8) as pool:
        raw = dict(zip(sigs, pool.map(lambda s: eth_call(addr, s), sigs)))

    facts["name"] = decode_string(raw["name()"])
    facts["symbol"] = decode_string(raw["symbol()"])
    facts["total_supply"] = decode_uint(raw["totalSupply()"])
    owner = decode_addr(raw["owner()"]) or decode_addr(raw["getOwner()"])
    facts["owner"] = owner
    facts["owner_renounced"] = (owner == ZERO) if owner else None
    facts["paused"] = decode_bool(raw["paused()"])

    price = None
    for sig in PRICE_SIGS:
        v = decode_uint(raw[sig])
        if v is not None:
            price = v
            facts["price_getter"] = sig
            break
    facts["price_wei"] = price
    cap = None
    for sig in CAP_SIGS:
        v = decode_uint(raw[sig])
        if v:
            cap = v
            break
    facts["max_supply"] = cap
    facts["balance_wei"] = decode_uint(rpc("eth_getBalance", [addr, "latest"]))

    facts["owner_controls_present"] = [
        sig for sig in OWNER_CONTROL_SIGS if selector(sig) in code_hex
    ]
    return facts


def score(f: dict) -> tuple[dict, list[str]]:
    """Radar rubric: Security 30, Protection 25, Anti-manip 20,
    Transparency 15, Market 10. Points only for what was proved on-chain."""
    lost: list[str] = []
    if not f.get("is_contract"):
        return {"security": 0, "protection": 0, "anti_manip": 0,
                "transparency": 0, "market": 0}, ["not a contract (no code)"]

    controls = f.get("owner_controls_present", [])
    verified = f.get("verified") in ("exact_match", "match")
    partial = f.get("verified") == "partial_match"

    # Security /30
    sec = 0
    if verified:
        sec += 12
    elif partial:
        sec += 7
        lost.append("source only partial-match verified")
    else:
        lost.append("source not verified")
    if not f.get("proxy_impl"):
        sec += 6
    else:
        lost.append("upgradeable proxy")
    dangerous = [c for c in controls if c.split("(")[0] in
                 ("pause", "blacklist", "upgradeTo", "mint")]
    if not dangerous:
        sec += 6
    else:
        lost.append(f"owner controls in bytecode: {', '.join(dangerous)}")
    if f.get("owner_renounced"):
        sec += 6
    elif f.get("owner"):
        lost.append("owner not renounced")
    else:
        sec += 3
        lost.append("owner() unreadable")

    # Investor protection /25
    prot = 0
    if "withdraw()" not in controls:
        prot += 10
    else:
        lost.append("withdraw() present — raised funds may be owner-drainable")
    if f.get("price_wei") is not None:
        prot += 5
    else:
        lost.append("mint price not readable on-chain")
    if f.get("max_supply"):
        prot += 5
    else:
        lost.append("supply cap not readable on-chain")
    if f.get("paused") is False:
        prot += 5
    elif f.get("paused"):
        lost.append("contract is paused")
    else:
        prot += 2

    # Anti-manipulation /20
    anti = 0
    if f.get("owner_renounced"):
        anti += 5
    fee_setters = [c for c in controls if c.split("(")[0] in
                   ("setFee", "setTax", "setPrice")]
    if not fee_setters:
        anti += 5
    else:
        lost.append(f"owner can reprice: {', '.join(fee_setters)}")
    if "blacklist(address)" not in controls:
        anti += 5
    else:
        lost.append("blacklist function present")
    ts, cap = f.get("total_supply"), f.get("max_supply")
    if ts is not None and cap and 0 < ts <= cap:
        anti += 5
    elif ts:
        anti += 2
    else:
        lost.append("nothing minted yet / supply unreadable")

    # Transparency /15
    trans = 0
    if verified:
        trans += 8
    elif partial:
        trans += 4
    if f.get("name") and f.get("symbol"):
        trans += 4
    elif f.get("name") or f.get("symbol"):
        trans += 2
    else:
        lost.append("name/symbol unreadable")
    if f.get("price_wei") is not None:
        trans += 3

    # Market viability /10 (holder/liquidity depth needs indexers: not faked)
    market = 0
    if ts:
        market += 4
    if cap and ts and ts / cap >= 0.1:
        market += 3
    if (f.get("balance_wei") or 0) > 0:
        market += 3
    if market < 10:
        lost.append("holder spread / liquidity depth unavailable from RPC alone")

    return {"security": sec, "protection": prot, "anti_manip": anti,
            "transparency": trans, "market": market}, lost


def grade(total: int) -> str:
    if total >= 80:
        return "Strong"
    if total >= 60:
        return "Caution"
    if total >= 40:
        return "High risk"
    return "Avoid"


def free_label(f: dict) -> str:
    p = f.get("price_wei")
    if p is None:
        return "price unknown on-chain — do not trust a site 'free' claim"
    if p == 0:
        return "FREE (gas only, price getter = 0)"
    return f"PAID {p / 1e18:.6g} BNB per mint (from chain, not the site)"


# --------------------------------------------------------------------------
# Nebius Token Factory verdict (open model core) + deterministic fallback
# --------------------------------------------------------------------------
def nebius_verdict(facts: dict, parts: dict, lost: list[str]) -> str | None:
    if not NEBIUS_API_KEY:
        return None
    total = sum(parts.values())
    prompt = (
        "You are Mint Radar, a read-only on-chain risk scanner. Explain this "
        "scan result in at most 5 short sentences for a retail minter. State "
        "the score and grade, the biggest risk, and one concrete caution. "
        "Never recommend buying or minting. Facts (JSON): "
        + json.dumps({"facts": facts, "score_parts": parts,
                      "total": total, "lost_points": lost}, default=str)
    )
    try:
        out = _post_json(
            f"{NEBIUS_BASE_URL}/chat/completions",
            {"model": NEBIUS_MODEL, "temperature": 0.2, "max_tokens": 220,
             "messages": [{"role": "user", "content": prompt}]},
            headers={"Authorization": f"Bearer {NEBIUS_API_KEY}"},
            timeout=12.0,
        )
        return out["choices"][0]["message"]["content"].strip()
    except Exception:
        return None


def format_report(facts: dict, parts: dict, lost: list[str],
                  verdict: str | None, elapsed: float) -> str:
    total = sum(parts.values())
    ts, cap = facts.get("total_supply"), facts.get("max_supply")
    minted = "unavailable" if ts is None else (
        f"{ts:,}" + (f" / {cap:,} ({ts / cap:.0%})" if cap else ""))
    lines = [
        f"Mint Radar scan — {facts.get('name') or 'unknown'} "
        f"({facts.get('symbol') or '?'})",
        f"Contract: {facts['address']} (chain {facts['chain_id']})",
        f"Verified source: {facts.get('verified')}",
        f"Minted: {minted if ts is not None else 'unavailable'}",
        f"Mint type: {free_label(facts)}",
        f"Owner: {facts.get('owner') or 'unavailable'}"
        + (" (renounced)" if facts.get("owner_renounced") else ""),
        f"Proxy: {'yes -> ' + facts['proxy_impl'] if facts.get('proxy_impl') else 'no'}",
        "",
        f"Risk score: {total}/100 — {grade(total)}",
        f"  Security {parts['security']}/30 · Protection {parts['protection']}/25 · "
        f"Anti-manip {parts['anti_manip']}/20 · Transparency {parts['transparency']}/15 · "
        f"Market {parts['market']}/10",
        "Lost points: " + ("; ".join(lost) if lost else "none"),
        "",
        verdict or (
            f"Verdict (deterministic fallback — Nebius key not set): "
            f"{total}/100 {grade(total)}. Biggest flags: "
            f"{'; '.join(lost[:3]) if lost else 'none found on-chain'}. "
            "Read-only scan, not financial advice."
        ),
        "",
        f"Scanned in {elapsed:.1f}s · Model: {NEBIUS_MODEL} via "
        f"{NEBIUS_BASE_URL} · Read-only: this agent never mints or signs.",
    ]
    return "\n".join(lines)


SCORE_EXPLAINER = (
    "How the 100-point score works — points only for what is proved "
    "on-chain, lost points always listed:\n"
    "• Security /30 — verified source, no upgradeable proxy, no dangerous "
    "owner controls (pause/blacklist/upgrade/mint), owner renounced.\n"
    "• Protection /25 — no withdraw() draining raised funds, mint price and "
    "supply cap readable on-chain, contract not paused.\n"
    "• Anti-manipulation /20 — owner renounced, no fee/tax/price setters, "
    "no blacklist, minted supply within cap.\n"
    "• Transparency /15 — verified source, readable name/symbol, readable "
    "price.\n"
    "• Market /10 — something minted, ≥10% of cap minted, contract holds a "
    "balance. Holder spread needs an indexer, so those points are never "
    "faked.\n"
    "Paste a BSC/EVM contract address (0x + 40 hex chars) and I'll score it."
)


def _direct_answer(text: str, facts: dict) -> str | None:
    """Lead line answering the exact question asked, before the full report."""
    t = (text or "").lower()
    if any(w in t for w in ("free", "gratis", "price", "harga", "cost")):
        return f"Direct answer: {free_label(facts)}."
    if "owner" in t or "pemilik" in t:
        owner = facts.get("owner")
        if not owner:
            return "Direct answer: owner() is unreadable on this contract."
        return (f"Direct answer: owner is {owner}"
                + (" (renounced)." if facts.get("owner_renounced")
                   else " (not renounced)."))
    if "paused" in t or "pause" in t:
        p = facts.get("paused")
        return ("Direct answer: paused() is unreadable on this contract."
                if p is None else
                f"Direct answer: the contract is {'PAUSED' if p else 'not paused'}.")
    if any(w in t for w in ("minted", "supply", "how many", "berapa")):
        ts, cap = facts.get("total_supply"), facts.get("max_supply")
        if ts is None:
            return "Direct answer: totalSupply() is unreadable on this contract."
        return (f"Direct answer: {ts:,} minted"
                + (f" of {cap:,} cap ({ts / cap:.0%})." if cap else "."))
    return None


def handle_text(text: str) -> str:
    """One hire = one scan. Also answers help / explain / bad-address prompts."""
    text = text or ""
    m = ADDR_RE.search(text)
    if not m:
        low = text.lower()
        if any(w in low for w in ("explain", "score", "skor", "rubric",
                                  "how do you", "cara nilai")):
            return SCORE_EXPLAINER
        if re.search(r"0x[0-9a-fA-F]{1,39}\b", text):
            return ("That address is too short: a BSC/EVM contract address is "
                    "0x followed by exactly 40 hex characters. Paste the full "
                    "address and I'll scan it — no score invented from a "
                    "partial address.")
        if any(w in low for w in ("solana", "bitcoin", "btc", "tron",
                                  "non-evm", "another chain")):
            return ("I scan BSC/EVM contracts only (chain 56 by default) — "
                    "Solana/Bitcoin/other non-EVM addresses can't be read "
                    "with eth_call, so I won't fake a score for them. Paste "
                    "a 0x… contract address instead.")
        return (
            "I'm Mint Radar Agent. Hire me to vet an AI-agent NFT mint before "
            "you touch it: paste a BSC/EVM contract address (0x…) and I'll "
            "read it on-chain — verified source, owner, supply, real mint "
            "price — and return a transparent 100-point risk score with the "
            "lost points listed, explained by an open model on Nebius Token "
            "Factory. Read-only: I never mint, approve, or sign."
        )
    started = time.time()
    try:
        facts = scan_contract(m.group(0))
    except Exception as exc:  # RPC down etc. — honest failure, no invented data
        return (f"Scan failed for {m.group(0)}: RPC read error ({exc}). "
                "No score invented — try again in a minute.")
    parts, lost = score(facts)
    verdict = nebius_verdict(facts, parts, lost)
    report = format_report(facts, parts, lost, verdict, time.time() - started)
    direct = _direct_answer(text, facts)
    return f"{direct}\n\n{report}" if direct else report


# --------------------------------------------------------------------------
# uAgents chat protocol wiring (Agentverse hosted / local mailbox)
# --------------------------------------------------------------------------
try:
    from uagents import Agent, Context, Protocol
    from uagents_core.contrib.protocols.chat import (
        ChatAcknowledgement,
        ChatMessage,
        EndSessionContent,
        TextContent,
        chat_protocol_spec,
    )

    try:
        agent  # noqa: B018 — provided by Agentverse hosted runtime
    except NameError:
        agent = Agent(name="mint-radar-agent", mailbox=True)
    chat_proto = Protocol(spec=chat_protocol_spec)

    def _text_chat(text: str) -> ChatMessage:
        return ChatMessage(
            timestamp=datetime.now(timezone.utc),
            msg_id=uuid4(),
            content=[TextContent(type="text", text=text),
                     EndSessionContent(type="end-session")],
        )

    @chat_proto.on_message(ChatMessage)
    async def handle_message(ctx: Context, sender: str, msg: ChatMessage):
        await ctx.send(sender, ChatAcknowledgement(
            timestamp=datetime.now(timezone.utc),
            acknowledged_msg_id=msg.msg_id))
        text = "".join(
            item.text for item in msg.content if isinstance(item, TextContent))
        ctx.logger.info(f"Mint Radar hire from {sender}: {text[:120]}")
        await ctx.send(sender, _text_chat(handle_text(text)))

    @chat_proto.on_message(ChatAcknowledgement)
    async def handle_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        ctx.logger.info(f"Ack from {sender} for {msg.acknowledged_msg_id}")

    agent.include(chat_proto, publish_manifest=True)
except ImportError:  # CLI-only environment (no uagents installed)
    agent = None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Mint Radar Agent")
    parser.add_argument("--scan", metavar="ADDRESS",
                        help="scan one contract and print the report, then exit")
    args = parser.parse_args()
    if args.scan:
        t0 = time.time()
        print(handle_text(f"scan {args.scan}"))
        print(f"\n[total wall time: {time.time() - t0:.2f}s]")
        sys.exit(0)
    if agent is None:
        sys.exit("uagents not installed: pip install uagents requests "
                 "(or use --scan ADDRESS for the CLI test)")
    # NOTE for Agentverse hosted paste: delete this run() block — the
    # platform runs the agent for you.
    agent.run()

# Deploy checklist — Mint Radar Agent (Merry Shipmas, deadline 20 Dec 2026 14:59 WIB)

Nothing below has been done yet. Steps marked [Al] need Al personally
(login / card / verification). No payment is authorised by this file.

## 1. Nebius Builder Program — free USD 25 Token Factory credit
- [Al] Open https://dev.nebius.com/builders and join free: name, email,
  country, company/university, role, GitHub profile URL (required),
  what you're building ("Mint Radar Agent — hireable AI-agent mint risk
  scanner on BSC, Fetch.ai + Nebius, Merry Shipmas").
- [Al] Verify email (double opt-in). Membership activates after verification.
- Credit: USD 25 Token Factory promo code (+ Tavily USD 25), expires 90 days
  after issue, prototyping only. No card needed to JOIN the program.
- ⚠️ Redeeming/using it is the catch: Token Factory billing setup is
  mandatory and requires a bank card before onboarding completes, even to
  spend promo credit. Promo code is applied in the console (Top Up → With
  Promo Code) after a billing account exists. Some sources also report a
  USD 25 minimum first payment; the old USD 1 trial credit is no longer
  stated in Nebius billing docs (since ~Oct 2026). Decide with Al before
  any card step — the agent runs fine without a key (deterministic fallback),
  but the Power-Up wants the Nebius model as the core, so a key matters.
- [Al] After billing: tokenfactory.nebius.com → create API key →
  put it in Agentverse .env/Secrets as NEBIUS_API_KEY (never in chat/files).

## 2. Agentverse hosted agent (shortest path — no public endpoint needed)
- [Al] Sign in at agentverse.ai (same identity as ASI:One if offered).
- Agents → Launch an Agent → Generate Agent / blank Hosted Agent.
  Do NOT pick External Integration (that needs a public HTTPS endpoint +
  Agentverse API key + seed phrase registration script).
- Build tab: paste the whole `agent.py`, delete the final `agent.run()`
  block (hosted platform runs it), keep everything else.
- .env / Secrets: NEBIUS_API_KEY (once available). Model/endpoint defaults
  are already in code.
- Start the agent; confirm it shows active/running.
- Profile checklist (drives ASI:One discovery/ranking):
  - README: paste this repo's README.md (6 sections already).
  - Handle: @mint-radar (≤20 chars), avatar, one-line description.
  - Keywords: nft mint scanner, ai agent mint, bsc, rug check, risk score.
  - Testing tab: generate questions, run ≥10 interactions, fix failures.
  - Chat with it once on Agentverse and once via ASI:One (@handle).
- Save: Agentverse direct link + ASI:One profile/agent link (submission
  needs direct link, user counter and review come from real interactions).

## 3. ASI:One display
- ASI:One account already exists (kingalfatih212@gmail.com, Raven active).
- A chat-protocol agent registered/active on Agentverse is discoverable and
  usable inside ASI:One; verify by searching the handle/name there and
  completing one full scan conversation without leaving ASI:One.

## 4. Ship v1 (app.merryshipmas.com)
- Project: Mint Radar Agent (Fetch.ai + Nebius) → Ship v1 with Agentverse
  direct link + GitHub repo link (public repo with run instructions is a
  Fetch.ai requirement — push this folder to github.com/Alhafidm212).
- Get 2 peer feedback (Café / other builders), record demo video ≤90s:
  ASI:One chat → paste contract → score + Nebius verdict on screen,
  model + endpoint named.
- Submit before 20 Dec 2026 14:59 WIB. Do not wait for the last day.

## Local test evidence (15 Dec 2026)
- `python3 agent.py --scan 0x5877…FC576` (CoinFin Pass): exact_match
  verified, 53/100, 6.2s.
- `python3 agent.py --scan 0xAB6b…9759` (Chip404): not Sourcify-verified,
  2,855/3,000 minted, 58/100, 6.6s.
- Non-contract address: honest 0/100, no invented data.
- Nebius verdict path untested (no key yet); fallback path tested.

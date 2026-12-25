# RWA Whale Tracker

Who holds tokenized treasuries and gold on Ethereum, how concentrated they are, and what the big wallets did this week.

Tracks BUIDL, USYC, USDY, OUSG, USTB, PAXG and XAUT. Updates daily with GitHub Actions.

**Live dashboard:** add your GitHub Pages link here

## Setup (about 15 minutes, free)
1. Get a free API key at https://dev.blockscout.com
2. Create a public GitHub repo and upload these files. The hidden `.github` folder is easy to miss: use "Add file > Create new file", type `.github/workflows/update.yml` and paste the contents.
3. Settings > Secrets and variables > Actions > New secret: `BLOCKSCOUT_API_KEY`
4. Actions tab > Update dashboard > Run workflow
5. Settings > Pages > Deploy from a branch > `main`, folder `/docs`

Run locally: `BLOCKSCOUT_API_KEY=yourkey python tracker.py`, then open `docs/index.html`.

## Method
- Whale move: a transfer of $1M or more (1% of supply when no price is available) in the last 7 days.
- Mint: tokens sent from the zero address. Redeem/burn: tokens sent to it.
- Change: top-holder balance compared with the previous daily snapshot.

## Limits
- Ethereum only, so values are not a fund's total size across chains.
- A wallet is not a person. Large holders are often custodians, exchanges or contracts.
- Many of these tokens are permissioned, so a few holders is expected, not automatically a red flag.
- A balance can grow without a purchase if a token rebases.
- BUIDL falls back to $1 when the API has no price.

## Findings
Write three findings here after the first week, each with a transaction or wallet link.

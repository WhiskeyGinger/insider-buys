# Insider Buy Alerts

Posts to Discord when a company's CEO, CFO, president, chair, director or 10% owner **buys their own company's stock on the open market** (SEC Form 4, code P) for at least $100,000.

- Source: SEC EDGAR latest-filings feed (free, official). Filings appear within 2 business days of the trade.
- Ignores sales, stock awards, option exercises and gifts.
- 🔥 flags when 2+ insiders bought the same stock within 30 days.
- 🗓️ flags trades made under a pre-scheduled 10b5-1 plan (less meaningful).

## Picture cards
Each alert carries an Odds & Ends picture card (`cardkit.py`, the same file is used in every scanner repo). It shows
the amount, who bought (CEO, CFO, director…), the company, price and shares, how much they now own, and a gold
"N INSIDERS" flag for cluster buys. Headless Chrome (preinstalled on GitHub's runners) draws it. If drawing or the
upload fails, the normal text alert goes out. Set the variable `DISCORD_PICK_IMAGES` to `off` for text only.

## Track record
Every posted insider buy alert is paper-tracked in `track.py`, which is kept identical in insider-buys and congress-trades:
- The entry is the closing price on the day the alert was posted, which is what a member could have bought at.
- Results are taken after **1 week, 30 days and 90 days** and compared with the S&P 500 (SPY) over the same days.
- Prices come from Yahoo's free chart API, with Stooq as a fallback. They are checked once a day after the 3 PM Central close.
- One **📊 track record** message in the channel edits itself after each daily update (pin it). Optional secret
  `SCOREBOARD_WEBHOOK_URL` sends it to another channel.
- The record is never pruned. It lives in the workflow cache (`.state/track.json`) and is copied to the `data` branch
  (`track.json`), which restores it if the cache is lost.

**Research only — not investment advice.**

## Setup
- Secret `DISCORD_WEBHOOK_URL` — the #insider-buys webhook
- Secret or variable `SEC_CONTACT` — your e-mail (the SEC requires one in the request header)
- Optional variable `MIN_VALUE` (default 100000)

Actions → Insider buys → Run workflow: `probe` (check the feed), `sample` (test message), `run`.

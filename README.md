# rdt-cli

[![CI](https://github.com/jackwener/rdt-cli/actions/workflows/ci.yml/badge.svg)](https://github.com/jackwener/rdt-cli/actions/workflows/ci.yml)
[![PyPI version](https://img.shields.io/pypi/v/rdt-cli.svg)](https://pypi.org/project/rdt-cli/)
[![Python](https://img.shields.io/badge/python-%3E%3D3.10-blue.svg)](https://pypi.org/project/rdt-cli/)

A CLI for Reddit — browse feeds, read posts, search, and interact via reverse-engineered API 📖

[English](#features) | [中文](#功能特性)

## More Tools

- [xiaohongshu-cli](https://github.com/jackwener/xiaohongshu-cli) — Xiaohongshu CLI for search, reading, and posting
- [twitter-cli](https://github.com/jackwener/twitter-cli) — Twitter/X CLI for timelines, bookmarks, and posting
- [bilibili-cli](https://github.com/jackwener/bilibili-cli) — Bilibili CLI for videos, users, search, and feeds
- [discord-cli](https://github.com/jackwener/discord-cli) — Discord CLI for local-first sync, search, and export
- [tg-cli](https://github.com/jackwener/tg-cli) — Telegram CLI for local-first sync, search, and export

## Features

- 🔐 **Auth** — auto-extract browser cookies, status check, whoami
- 🏠 **Feed** — browse home feed, popular, /r/all, and subscription-only feed (`--subs-only`)
- 📋 **Subreddits** — browse any subreddit with sort/time filters, view subreddit info
- 📰 **Posts** — read posts and comment trees with syntax highlighting
- 💬 **Expanded comments** — `--expand-more` loads additional `more comments` entries
- 🔢 **Short-index navigation** — `rdt show 3` to read, `rdt open 3` to browser
- 🔍 **Search** — full-text search with subreddit, sort, and time filters
- 📤 **Export** — export search results to CSV or JSON; `-o file.json` on any listing
- 👤 **Users** — view user profiles, post history, comment history, saved and upvoted items
- ⬆️ **Interactions** — upvote/downvote, save/unsave, subscribe/unsubscribe, comment (with 1.5-4s rate-limit delay)
- ✍️ **Create posts** — save text/link **drafts** headlessly (`rdt post --draft`); publish text/link/image posts with a browser reCAPTCHA token (`--recaptcha-token`) or automatic solving via solvecaptcha.com
- 🛡️ **Anti-detection** — consistent Chrome 133 fingerprint, `sec-ch-ua` alignment, Gaussian jitter, exponential backoff
- 📊 **Structured output** — `--yaml`, `--json`, `--output FILE`, `--compact`, `--full-text`
- 📦 **Stable envelope** — see [SCHEMA.md](./SCHEMA.md) for `ok/schema_version/data/error`
- 🤖 **Agent-friendly** — Rich output on stderr, `--compact` for token-efficient output

> **AI Agent Tip:** Prefer `--yaml` for structured output unless strict JSON is required. Non-TTY stdout defaults to YAML automatically. Use `--compact` to reduce token usage.

## Installation

```bash
# Recommended: uv tool (fast, isolated)
uv tool install rdt-cli

# Or: pipx
pipx install rdt-cli
```

Upgrade to the latest version:

```bash
uv tool upgrade rdt-cli
# Or: pipx upgrade rdt-cli
```

From source:

```bash
git clone git@github.com:jackwener/rdt-cli.git
cd rdt-cli
uv sync
```

A source checkout installs `rdt` only into the project's virtualenv, so it is not on your `PATH` yet. Two ways to run it:

**1. From the project directory** (no install):

```bash
cd rdt-cli
uv run rdt status
uv run rdt popular -n 5
```

Since you run it from the project directory, a `.env` there is picked up automatically (see [Cookies via environment variables](#cookies-via-environment-variables-no-browser-access)).

**2. Install globally** so `rdt` works from any directory:

```bash
cd rdt-cli
uv tool install -e .
```

With `-e` (editable), code changes take effect immediately without reinstalling. Move your `.env` to the config directory so it is found from anywhere — `./.env` is only read in the current directory:

```bash
mkdir -p ~/.config/rdt-cli && mv .env ~/.config/rdt-cli/.env
```

**First steps:**

1. Put your cookie into the `.env`: `RDT_SESSION='...'`
2. Check the login with `rdt status` — it should report *Authenticated (source: env)*
3. `rdt --help` lists all commands (`feed`, `popular`, `sub <name>`, `read <id>`, `search <query>`, …)

## Usage

```bash
# ─── Auth ─────────────────────────────────────────
rdt login                             # Extract cookies from browser
rdt status                            # Check login status
rdt status --json                     # Structured JSON envelope
rdt whoami                            # Detailed profile (karma, account age)
rdt logout                            # Clear saved cookies

# ─── Browse ───────────────────────────────────────
rdt feed                              # Home feed (requires login)
rdt feed --subs-only                  # Subscriptions-only feed (no algorithm)
rdt feed --subs-only -n 5 --max-subs 10  # Limit per-sub posts and max subs
rdt popular                           # Popular posts
rdt popular --full-text               # Show full titles
rdt all                               # /r/all
rdt sub python                        # Browse subreddit
rdt sub programming -s top -t week    # Sort + time filter
rdt sub-info python                   # Subreddit info (subscribers, etc.)
rdt rules python                      # Subreddit rules
rdt user spez                         # User profile
rdt user-posts spez                   # User's submitted posts
rdt user-comments spez                # User's comments
rdt saved                             # Your saved posts/items
rdt upvoted                           # Your upvoted posts
rdt custom-feeds                      # List your custom feeds (multis)
rdt custom-feed dev -s hot            # Browse posts from custom feed

# Short index works after list commands (feed/popular/sub/search)
rdt sub python
rdt show 1                            # Read post #1 from listing
rdt open 1                            # Open post #1 in browser
rdt upvote 1                          # Upvote post #1

# ─── Reading ──────────────────────────────────────
rdt read 1abc123                      # Read post by ID
rdt read 1abc123 --expand-more        # Expand top-level "more comments"
rdt show 3                            # Read result #3 from last listing
rdt show 3 --expand-more              # Expand additional comments from cache-backed post
rdt show 1 -s top                     # Sort comments by top
rdt open 3                            # Open in browser

# ─── Search ───────────────────────────────────────
rdt search "python async"             # Global search
rdt search "rust vs go" -r programming  # Within subreddit
rdt search "ML" -s top -t year        # Sort by top, last year
rdt search "AI" -o results.json       # Save to file
rdt search "rust" --compact --json    # Compact agent output

# ─── Export ───────────────────────────────────────
rdt export "python tips" -n 100 -o tips.csv
rdt export "rust" --format json -o results.json

# ─── Diagnostics ──────────────────────────────────
rdt stats                       # API usage, errors, timeouts, latency (last 24h)
rdt stats --since 7d --json     # longer window, structured output

# ─── Interactions (require login) ─────────────────
rdt upvote 3                          # Upvote result #3
rdt upvote 3 --down                   # Downvote
rdt upvote 3 --undo                   # Remove vote
rdt save 3                            # Save result #3
rdt save 3 --undo                     # Unsave
rdt subscribe python                  # Subscribe to r/python
rdt subscribe python --undo           # Unsubscribe
rdt comment 3 "Great post!"           # Comment on result #3
rdt delete 1abc123 -y                 # Delete your own post (t1_… for comments)

# ─── Create posts (require login) ─────────────────
# Drafts save headlessly. Publishing is gated behind reCAPTCHA Enterprise:
# either pass --recaptcha-token from a browser (single-use, ~2 min), or set
# RDT_SOLVECAPTCHA_API_KEY (or APIKEY_SOLVECAPTCHA) and a token is bought from
# solvecaptcha.com automatically right before publishing (paid, ~10-60s).
rdt post python "WIP title" --text "Hello **world**" --draft   # Save a text draft
rdt post news "Cool read" --url https://example.com --draft    # Save a link draft
rdt post python "Title" --text "body" --recaptcha-token <tok>  # Publish text post
rdt post pics "My cat" --image cat.jpg                         # Publish image (captcha auto-solved)
rdt post u_yourname "On my profile" --text "hi"                # Publish to profile
rdt post python "Guide" --text "step 1 ![img] done" --embed step1.jpg  # Inline image in a text post
rdt post python "Report" --text "summary **md**" --image chart.png     # Text post + attached image
rdt flairs askscience                                          # List post flair templates (id + text)
rdt post askscience "Q" --text "…" --flair-id <template-id>    # Publish with flair (some subs require it)

# ─── Custom Feeds (require login) ─────────────
rdt custom-feeds                      # List your custom feeds
rdt custom-feed dev -s hot            # Browse posts in custom feed
rdt custom-feed-add dev golang        # Add r/golang to custom feed
rdt custom-feed-remove dev golang     # Remove r/golang from custom feed
rdt custom-feed-create tech -s rust   # Create custom feed
rdt custom-feed-delete tech -y        # Delete custom feed
```

> **Post flair (live-verified):** some communities require flair. `rdt flairs
<subreddit>` lists the templates; pass the id via `--flair-id` when
> publishing (plus `--flair-text` to override text-editable templates).
> Publish-only, community posts only. Careful: a template with empty default
> text still applies without `--flair-text`, but renders as a blank
> (invisible) label — the listing flags such templates.

> **Attached image in a text post:** `--text` + `--image` publishes a markdown
> text post with the image attached (`image.url` in the mutation input): it
> renders after the body, uncaptioned. The body stays markdown, so formatting
> works — markdown just can't _inline_ images; for that use `--embed`.
>
> **Feed visibility trade-off (live-verified):** an attached image is the
> post's preview media, so it shows on feed/list cards too. Inline (`--embed`)
> images are body content only — feed cards show just the text preview, and
> the images appear only once the post is opened. Pick `--image` for feed
> visibility, `--embed` for placement and captions. Combining `--embed` with
> `--image` gives both (live-verified): the feed card shows the attached image
> (inline embeds stay feed-hidden), and the opened post shows the inline
> embeds in place _plus_ the attachment after the body — so attach a distinct
> image unless you want it appearing twice in the post.

> **Inline images in text posts:** each `--embed FILE` uploads an image and
> replaces one `![img]` marker in `--text` (markers are substituted in order).
> On publish, the body is sent editor-style as RTJSON (`content.richText`,
> _instead of_ markdown — Reddit stores the RTJSON canonically and derives the
> markdown export from it): New Reddit renders each marker as a real inline
> image block (caption = file name). The RTJSON body is plain text, so keep
> `--text` unformatted when embedding — markdown syntax would show literally.
> Drafts are markdown-only, so embeds there stay links to the Reddit-hosted
> image (`https://i.redd.it/<id>.<ext>`, which serves unsigned —
> `preview.redd.it` URLs don't).

> **Note:** Reddit drafts store text/link only — not images (image drafts aren't
> supported by Reddit). Publishing any post requires a reCAPTCHA Enterprise
> token: capture one from a browser, or let rdt-cli buy one via
> [Solvecaptcha](https://solvecaptcha.com) — set `RDT_SOLVECAPTCHA_API_KEY` or
> `APIKEY_SOLVECAPTCHA` (its 2captcha-compatible API is called directly over
> httpx, so no extra dependencies). Each solve is a paid API call (~10-60s).

## Authentication

rdt-cli resolves credentials in priority order:

1. **Environment variables** — `RDT_COOKIE` / `RDT_SESSION` (see below); never touches your browser
2. **Saved cookies** — loads from `~/.config/rdt-cli/credential.json`
3. **Browser cookies** — _last resort_: auto-detects installed browsers and extracts cookies (Chrome, Firefox, Edge, Brave)

`rdt login` tries the saved credential, then falls back to browser extraction.

> **Public commands run anonymously.** Read-only commands (`popular`, `all`, `sub`, `sub-info`, `user`, `user-posts`, `user-comments`, `search`, `export`, `read`, `show`) never read your browser's cookie database. They use a saved credential if one already exists, otherwise they run unauthenticated. Run `rdt login` once to browse these authenticated (e.g., for NSFW visibility or personalized ranking). Only commands that require an account (`feed`, `saved`, `upvoted`, `upvote`, `save`, `subscribe`, `comment`) fall back to browser cookie extraction.

### Cookies via environment variables (no browser access)

If you'd rather rdt-cli **not read your browser's cookie database**, supply cookies yourself. These take priority over the saved file and browser extraction, and are read fresh each run (never written to disk):

| Variable      | Description                                                                                           |
| ------------- | ----------------------------------------------------------------------------------------------------- |
| `RDT_COOKIE`  | A full raw Cookie header (`name=value; name2=value2; …`) — most robust, carries the whole session set |
| `RDT_SESSION` | Just the `reddit_session` cookie value (convenience)                                                  |
| `RDT_MODHASH` | Optional `modhash`; enables write actions (vote/save/comment)                                         |

**Getting your cookie manually** — Reddit now requires a browser-established session even for "public" reads (a plain HTTP client is blocked by Reddit's anti-bot), so copy the cookie your browser already has:

1. Open **reddit.com** in your browser — **logged in** (recommended: `reddit_session` lasts weeks and enables write actions) or logged out (anonymous, read-only; the anonymous token expires in ~a day).
2. Open **DevTools** — `F12` or `⌥⌘I` (macOS) — and select the **Network** tab.
3. Load `https://www.reddit.com/r/popular.json` (or reload any reddit page).
4. Click the top request → **Headers** → **Request Headers** → select the whole **`cookie:`** value and copy it.
   - _Alternative:_ **Application/Storage → Cookies → `https://www.reddit.com`** lists cookies individually; the ones that matter are `reddit_session` (logged in) or `token_v2` / `loid` / `edgebucket` (anonymous).

**Setting the env var** — use **single quotes** (the value contains `;`, `=`, `%`):

```bash
# Recommended: the whole cookie header (zsh — macOS default)
export RDT_COOKIE='loid=...; edgebucket=...; token_v2=...; reddit_session=...'
echo "export RDT_COOKIE='...'" >> ~/.zshrc && source ~/.zshrc   # persist
# bash: append to ~/.bashrc instead of ~/.zshrc

# Or, if you only have the session cookie:
export RDT_SESSION='<reddit_session value>'
export RDT_MODHASH='<modhash value>'   # optional — enables voting/commenting
```

**Or use a `.env` file** — on startup rdt-cli loads `./.env` (current directory) and `~/.config/rdt-cli/.env`. Variables already set in your shell win over the files, and `./.env` wins over the config-dir file. Empty values (`RDT_SESSION=`) are ignored. Quote values that contain `;` or `#`:

```bash
# ~/.config/rdt-cli/.env  (chmod 600 — it holds your session)
RDT_COOKIE='loid=...; token_v2=...; reddit_session=...'
RDT_SESSION=...
```

Verify:

```bash
rdt status        # → ✅ Authenticated (source: env)
rdt popular -n 5  # → posts
```

> The logged-in cookie is an account credential — treat it like a password; don't commit or share it (`~/.zshrc` stores it in plaintext).

### Cookie TTL

Saved cookies are valid for **7 days** by default. After that, the client automatically attempts to refresh from the browser. If browser extraction fails, the existing cookies are used with a warning.

### Short-Index Navigation

After any listing command such as `feed`, `popular`, `all`, `sub`, or `search`, the CLI stores the latest ordered post list in `~/.config/rdt-cli/index_cache.json`.

- `rdt show <N>` reads the Nth post from the latest listing
- `rdt open <N>` opens the Nth post in the browser
- `rdt upvote <N>`, `rdt save <N>`, `rdt comment <N>` reuse the same short index
- Empty listings clear the index cache, so old results are not reused by accident

## Environment Variables

| Variable                   | Default | Description                                                                                            |
| -------------------------- | ------- | ------------------------------------------------------------------------------------------------------ |
| `OUTPUT`                   | `auto`  | Output format: `json`, `yaml`, `rich`, or `auto` (→ YAML when non-TTY)                                 |
| `RDT_SOLVECAPTCHA_API_KEY` | —       | Solvecaptcha API key — enables automatic reCAPTCHA solving when publishing posts                       |
| `APIKEY_SOLVECAPTCHA`      | —       | Fallback for the above (solvecaptcha-python's own convention)                                          |
| `RDT_COOKIE`               | —       | Raw Cookie header for auth (highest priority, never persisted) — see [Authentication](#authentication) |
| `RDT_SESSION`              | —       | `reddit_session` cookie value (convenience)                                                            |
| `RDT_MODHASH`              | —       | `modhash` value; enables write actions                                                                 |
| `RDT_REQUEST_LOG`          | `1`     | `0` disables the request log (see [Request Log](#request-log))                                         |
| `RDT_REQUEST_LOG_DIR`      | `~/.local/state/rdt-cli/logs` | Request log directory (honors `XDG_STATE_HOME`)                                  |
| `RDT_REQUEST_LOG_RETENTION_DAYS` | `30` | Days of request logs to keep (`0` = keep forever)                                              |

## Config File

`~/.config/rdt-cli/config.json` (optional) — settings applied when no env var overrides them:

```json
{
  "solvecaptcha_api_key": "your-solvecaptcha-key"
}
```

Solvecaptcha key priority: `RDT_SOLVECAPTCHA_API_KEY` → `APIKEY_SOLVECAPTCHA` → config file.
A missing or invalid file is ignored silently.

## Rate Limiting & Anti-Detection

rdt-cli includes anti-detection measures designed to minimize risk:

### Request Timing

- **Gaussian jitter**: Delays between requests use a truncated Gaussian distribution (~1s mean, σ=0.3)
- **Random long pauses**: ~5% of requests include an additional 2-5 second delay simulating reading behavior
- **Auto-retry**: Exponential backoff on HTTP 429/5xx and network errors (up to 3 retries)

### Request Log

Every outgoing HTTP attempt — Reddit reads and writes, retries, timeouts, the S3
image upload and Solvecaptcha calls — is appended as one JSON line to
`~/.local/state/rdt-cli/logs/requests-YYYY-MM-DD.jsonl` (UTC days; older files are
pruned after 30 days). Each line carries the command, endpoint, query params, status,
`outcome` (`ok`, `http_4xx`, `http_5xx`, `rate_limited`, `html_instead_of_json`,
`timeout`, `network_error`, `request_error`), duration, attempt number, and Reddit's
`x-ratelimit-used/remaining/reset` headers. Cookies, headers and bodies are never
logged; secret query params (API keys, modhash, signatures) are redacted.

`rdt stats [--since 24h]` summarizes it: calls vs. retries, success rate, outcomes,
lowest remaining rate-limit budget, per-endpoint latency (p50/p95) and errors,
requests per command, and the most recent errors. For ad-hoc queries use `jq`:

```bash
jq -c 'select(.outcome != "ok")' ~/.local/state/rdt-cli/logs/requests-*.jsonl
```

### Browser Fingerprint Consistency

- **UA/Platform alignment**: User-Agent, `sec-ch-ua`, `sec-ch-ua-platform`, `sec-ch-ua-mobile` are all consistent (Chrome 133)
- **Cookie merge**: Set-Cookie headers from Reddit responses are merged back into the session

## Structured Output

All `--json` / `--yaml` output uses the shared envelope from [SCHEMA.md](./SCHEMA.md):

```yaml
ok: true
schema_version: "1"
data: { ... }
```

When stdout is not a TTY (e.g., piped or invoked by an AI agent), output defaults to YAML.
Use `OUTPUT=yaml|json|rich|auto` to override.

## Use as AI Agent Skill

rdt-cli ships with a [`SKILL.md`](./SKILL.md) that teaches AI agents how to use it.

### [Skills CLI](https://github.com/vercel-labs/skills) (Recommended)

```bash
npx skills add jackwener/rdt-cli
```

| Flag             | Description                                           |
| ---------------- | ----------------------------------------------------- |
| `-g`             | Install globally (user-level, shared across projects) |
| `-a claude-code` | Target a specific agent                               |
| `-y`             | Non-interactive mode                                  |

### Manual Install

```bash
mkdir -p .agents/skills
git clone git@github.com:jackwener/rdt-cli.git .agents/skills/rdt-cli
```

## Project Structure

```text
rdt_cli/
├── __init__.py           # Version
├── __main__.py           # python -m rdt_cli entry point
├── cli.py                # Click entry point & command registration
├── client.py             # Reddit API client (rate-limit, retry, anti-detection)
├── auth.py               # Cookie authentication + TTL refresh
├── captcha.py            # reCAPTCHA Enterprise solving via the Solvecaptcha API
├── constants.py          # URLs, headers, sort options
├── exceptions.py         # Error hierarchy (6 exception types)
├── index_cache.py        # Short-index cache for show/open commands
├── request_log.py        # Persistent JSONL log of every HTTP request
├── richtext.py           # RTJSON document building (inline images in self-posts)
└── commands/
    ├── _common.py        # Shared helpers (envelope, output routing, formatters)
    ├── auth.py           # login, logout, status, whoami
    ├── browse.py         # feed, popular, all, sub, sub-info, rules, user, user-posts, user-comments, saved, upvoted, open
    ├── post.py           # read, show
    ├── search.py         # search, export
    ├── social.py         # upvote, save, subscribe, comment, delete
    ├── stats.py          # stats (request log summary)
    └── submit.py         # post (text/link/image, drafts)
```

## Development

```bash
# Install dependencies
uv sync

# Run tests
uv run pytest tests/ -v

# Unit tests only (no network)
uv run pytest tests/ -v -m "not smoke"

# Smoke tests (need cookies)
uv run pytest tests/ -v -m smoke

# Lint
uv run ruff check .
```

## Troubleshooting

**Q: `No Reddit cookies found`**

1. Open any browser and visit https://www.reddit.com/
2. Log in with your account
3. Run `rdt login` (auto-detects browser)

**Q: `database is locked`**

Close the browser Cookie database lock — close browser, then retry `rdt login`.

**Q: `Session expired`**

Your cookies have expired. Run `rdt logout && rdt login` to refresh.

**Q: `Rate limited`**

Wait and retry; the built-in exponential backoff handles this automatically.

**Q: Requests are slow**

The built-in Gaussian jitter delay (~1s between requests) is intentional to mimic natural browsing and avoid triggering Reddit's rate limiting.

## License

Apache-2.0

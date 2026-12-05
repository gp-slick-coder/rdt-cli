"""Constants for Reddit CLI — API endpoints, headers, and config paths."""

from pathlib import Path

# ── Config ──────────────────────────────────────────────────────────
CONFIG_DIR = Path.home() / ".config" / "rdt-cli"
CREDENTIAL_FILE = CONFIG_DIR / "credential.json"
# Optional user settings (JSON). See rdt_cli.config.load_user_config.
USER_CONFIG_FILE = CONFIG_DIR / "config.json"
# Optional dotenv files loaded at startup (see rdt_cli.config.load_dotenv_files).
# Checked in this order; the first file to set a variable wins.
DOTENV_FILENAME = ".env"
USER_DOTENV_FILE = CONFIG_DIR / ".env"

# ── Environment variables (non-browser credential source) ───────────
ENV_COOKIE = "RDT_COOKIE"    # raw Cookie header: "a=1; b=2; ..."
ENV_SESSION = "RDT_SESSION"  # convenience: reddit_session cookie value
ENV_MODHASH = "RDT_MODHASH"  # optional: modhash (enables write actions)

# ── Base URL ────────────────────────────────────────────────────────
BASE_URL = "https://www.reddit.com"
# All reads go to api.reddit.com: www.reddit.com/*.json answers 403 ("blocked
# by network security") regardless of TLS fingerprint, while the api. host
# serves the same Listing JSON for the same cookies — no .json suffix needed.
API_BASE_URL = "https://api.reddit.com"
OAUTH_URL = "https://oauth.reddit.com"

# ── Reddit JSON API ─────────────────────────────────────────────────
# Read endpoints are paths on API_BASE_URL (JSON without a .json suffix).

# Listing endpoints (GET)
HOME_URL = "/"
POPULAR_URL = "/r/popular"
ALL_URL = "/r/all"
SUBREDDIT_URL = "/r/{subreddit}"              # hot by default
SUBREDDIT_NEW_URL = "/r/{subreddit}/new"
SUBREDDIT_TOP_URL = "/r/{subreddit}/top"
SUBREDDIT_RISING_URL = "/r/{subreddit}/rising"
SUBREDDIT_ABOUT_URL = "/r/{subreddit}/about"
SUBREDDIT_RULES_URL = "/r/{subreddit}/about/rules"

# Post / comments
POST_COMMENTS_URL = "/r/{subreddit}/comments/{post_id}"
POST_COMMENTS_SHORT_URL = "/comments/{post_id}"
MORECHILDREN_URL = "/api/morechildren"

# Search
SEARCH_URL = "/search"
SUBREDDIT_SEARCH_URL = "/r/{subreddit}/search"

# User
USER_ABOUT_URL = "/user/{username}/about"
USER_POSTS_URL = "/user/{username}/submitted"
USER_COMMENTS_URL = "/user/{username}/comments"
USER_SAVED_URL = "/user/{username}/saved"
USER_UPVOTED_URL = "/user/{username}/upvoted"

# Auth / identity (OAuth)
ME_URL = "/api/v1/me"

# Write actions (OAuth, POST)
VOTE_URL = "/api/vote"
SAVE_URL = "/api/save"
UNSAVE_URL = "/api/unsave"
DEL_URL = "/api/del"
SUBSCRIBE_URL = "/api/subscribe"
COMMENT_URL = "/api/comment"
SUBSCRIPTIONS_URL = "/subreddits/mine/subscriber"

# ── Post creation (Reddit web GraphQL) ──────────────────────────────
# Modern Reddit ("shreddit") creates posts/drafts and leases media uploads
# through a single GraphQL endpoint on www.reddit.com. JSON body is
# {operation, variables, csrf_token}; csrf_token is double-submit (same value
# in the cookie jar and the body). See rdt_cli.client for the flow.
GRAPHQL_URL = "/svc/shreddit/graphql"
OP_CREATE_POST = "CreatePost"              # subreddit posts
OP_CREATE_PROFILE_POST = "CreateProfilePost"  # posts to u_<username> profile
OP_CREATE_DRAFT = "CreateDraft"
OP_MEDIA_LEASE = "CreateMediaUploadLease"

# S3 host that serves uploaded media; the object URL is "<host>/<mediaId>".
MEDIA_S3_HOST = "https://reddit-uploaded-media.s3-accelerate.amazonaws.com"

# CDN host that serves uploaded media as "<host>/<mediaId>.<ext>" WITHOUT a
# signature — used for inline image embeds in self-post markdown. (Unsigned
# preview.redd.it URLs return 403: the "s=" query param there is a signature.)
MEDIA_CDN_HOST = "https://i.redd.it"

# ── reCAPTCHA Enterprise (post publishing) ──────────────────────────
# Reddit gates post publishing (CreatePost/CreateProfilePost) behind reCAPTCHA
# Enterprise: invisible, score-based. RECAPTCHA_SITEKEY is Reddit's public web
# key (embedded in every shreddit page); RECAPTCHA_ACTION comes from captured
# CreatePost traffic. A token can be captured from a browser, or bought from a
# captcha-solving service (see rdt_cli.captcha).
RECAPTCHA_SITEKEY = "6LfirrMoAAAAAHZOipvza4kpp_VtTwLNuXVwURNQ"
RECAPTCHA_ACTION = "post_submit"

# Solvecaptcha (solvecaptcha.com) — 2captcha-compatible API (in.php / res.php),
# the same protocol the solvecaptcha-python package wraps. rdt_cli.captcha
# calls it directly over httpx, so no extra runtime dependency is needed.
SOLVECAPTCHA_API_URL = "https://api.solvecaptcha.com"
# Env vars checked for the API key, in priority order. APIKEY_SOLVECAPTCHA is
# the solvecaptcha-python package's own convention.
SOLVECAPTCHA_KEY_ENV_VARS = ("RDT_SOLVECAPTCHA_API_KEY", "APIKEY_SOLVECAPTCHA")

# Image posts: allowed content types (extension → MIME). The lease token sent
# to Reddit is the uppercased subtype (e.g. image/jpeg → "JPEG"); the actual S3
# upload URL and fields come from the lease response.
IMAGE_MIME_TYPES = {
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
}

# MIME → file extension for media URLs (Reddit uses "jpg" for JPEGs).
IMAGE_MIME_TO_EXT = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/gif": "gif",
    "image/webp": "webp",
}

# ── Request Headers (Chrome 133, macOS) ─────────────────────────────
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/133.0.0.0 Safari/537.36"
    ),
    "sec-ch-ua": '"Chromium";v="133", "Not(A:Brand";v="99", "Google Chrome";v="133"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"macOS"',
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
}

# ── Cookie keys required for authenticated sessions ─────────────────
REQUIRED_COOKIES = {"reddit_session"}

# ── Sort options ────────────────────────────────────────────────────
SORT_OPTIONS = ["hot", "new", "top", "rising", "controversial", "best"]

# ── Time filter for top/controversial ───────────────────────────────
TIME_FILTERS = ["hour", "day", "week", "month", "year", "all"]

# ── Search sort options ─────────────────────────────────────────────
SEARCH_SORT_OPTIONS = ["relevance", "hot", "top", "new", "comments"]

# ── Default page size ───────────────────────────────────────────────
DEFAULT_LIMIT = 25
MAX_LIMIT = 100

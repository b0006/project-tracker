"""Which tickets a branch, a pull request or a commit names (D-11, D-12). Pure: no DB, no
settings, no clock.

A key is `UL-<n>` with the report rule's boundaries, case-insensitive (`TICKET_KEY_IN_TEXT`,
`(?<![A-Za-z0-9])UL-([0-9]+)(?!\\d)`): `ul-9`, `UL-9` and `Ul-9` are ticket 9, `XUL-9` is no key,
`UL-90` is only ticket 90 and `UL-9x` is ticket 9. Ids above the key parser's cap are dropped.

A key *drives* status when it is in the branch name (the PR head ref) or the PR title, or when it
directly follows a closing keyword (`closes`, `fixes:`, `resolved` …) in a PR body or a commit
message. Any other key only *links*. A revert (head ref `revert-…` or a title starting
`Revert "`) never drives: everything it names is link-only, checked before any key matching
(RESEARCH Pitfall 2).

`normalize_github_login` cleans and checks a GitHub handle the lead types (D-19): GitHub's
username rule, after dropping surrounding whitespace and one leading `@`.

`parse_pr_url` is the one parser of a pull request URL a person gives the tracker (MCP
`link_pr`, T-04-23): only `https://github.com/<org>/<repo>/pull/<n>`, the owner being the team's
org. The tracker never fetches that URL; it builds the api.github.com path from the parts.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from .report_format import TICKET_KEY_IN_TEXT, key_number
from .ticket_keys import _MAX_ID

# A closing keyword, an optional colon, whitespace, then a key (D-11).
CLOSING_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9])(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s*:?\s+UL-([0-9]+)(?!\d)"
)

# More digits than any id can have: skipped before int(), so a hostile body cannot trip
# Python's int-from-string digit limit (a ValueError would make the delivery poison). Leading
# zeros count toward that limit too, so they are dropped before int() sees the digits (WR-03).
_MAX_DIGITS = len(str(_MAX_ID))


def _ids(digits: Iterable[str]) -> set[int]:
    out: set[int] = set()
    for d in digits:
        n = key_number(d, max_digits=_MAX_DIGITS)
        if n is not None and 1 <= n <= _MAX_ID:
            out.add(n)
    return out


def keys_in(text: str | None) -> set[int]:
    """Every ticket id named in `text`."""
    return _ids(TICKET_KEY_IN_TEXT.findall(text or ""))


def closing_keys(text: str | None) -> set[int]:
    """The ids that directly follow a closing keyword in `text`."""
    return _ids(CLOSING_RE.findall(text or ""))


def is_revert(head_ref: str | None, title: str | None) -> bool:
    """GitHub's revert button names the branch `revert-<n>-<ref>` and the PR `Revert "<title>"`."""
    return (head_ref or "").startswith("revert-") or (title or "").startswith('Revert "')


def pr_keys(head_ref: str | None, title: str | None, body: str | None) -> tuple[set[int], set[int]]:
    """(drive, link) for one pull request. Drive: head ref, title and closing-keyword body keys.
    Link: every other body key. A revert drives nothing; everything it names only links."""
    named = keys_in(head_ref) | keys_in(title) | keys_in(body)
    if is_revert(head_ref, title):
        return set(), named
    drive = keys_in(head_ref) | keys_in(title) | closing_keys(body)
    return drive, keys_in(body) - drive


def branch_drives(ref: str | None, *, sender_is_bot: bool) -> set[int]:
    """The ids a pushed branch name drives: none for a bot's push or a `revert-` branch."""
    if sender_is_bot or (ref or "").startswith("revert-"):
        return set()
    return keys_in(ref)


def commit_keys(messages: Iterable[str | None]) -> tuple[set[int], set[int]]:
    """(drive, link) over a push's commit messages: closing-keyword keys drive the branch link,
    plain keys only link."""
    drive: set[int] = set()
    named: set[int] = set()
    for message in messages:
        drive |= closing_keys(message)
        named |= keys_in(message)
    return drive, named - drive


# A pull request page on github.com, nothing else: no other scheme, host, port, user info, path,
# query or fragment (`\Z`, not `$`, so a trailing newline is refused too).
PR_URL_RE = re.compile(
    r"^https://github\.com/(?P<owner>[A-Za-z0-9-]{1,39})/(?P<repo>[A-Za-z0-9._-]{1,100})"
    r"/pull/(?P<n>[0-9]{1,7})/?\Z"
)
_PR_URL_MAX = 300


def parse_pr_url(url: str | None, *, org: str) -> tuple[str, int] | None:
    """`(repo_full_name, number)` for a PR URL in `org` (owner compared case-insensitively and
    spelled as `org`), else None. Surrounding spaces and tabs are ignored; a line break is not."""
    text = (url or "").strip(" \t")
    if len(text) > _PR_URL_MAX:
        return None
    m = PR_URL_RE.match(text)
    if m is None or m["owner"].lower() != org.lower() or m["repo"] in {".", ".."}:
        return None
    number = int(m["n"])
    if number < 1:
        return None
    return f"{org}/{m['repo']}", number


# GitHub's username rule (RESEARCH A4): 1-39 letters, digits and single dashes, no dash at
# either end. The UI checks the same pattern (UI-SPEC Contract 5).
GITHUB_LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")


def normalize_github_login(raw: str | None) -> str | None:
    """A handle as the lead typed it, cleaned: surrounding spaces and one leading `@` dropped.
    Empty means "no handle" (None). Raises `ValueError` when the rest breaks GitHub's rule."""
    text = (raw or "").strip()
    if text.startswith("@"):
        text = text[1:]
    if not text:
        return None
    if not GITHUB_LOGIN_RE.fullmatch(text):
        raise ValueError("Not a GitHub username.")
    return text

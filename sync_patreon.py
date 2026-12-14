#!/usr/bin/env python3
"""
Patreon -> VRChat VIP list sync.

Reads the active patrons of your Patreon campaign and writes their VRChat
display names to vip.txt (one name per line). The VRChat world (VipGate.cs)
loads that file from GitHub Pages.

Where the VRChat name comes from:
  The "note" you write on each member in Patreon (Audience / Relationship
  manager). Put a line like:
      vrc: Their VRChat Name
  Several "vrc:" lines are allowed (alt accounts, or old + new name).
  Patrons without such a line are skipped (counted in the log, never named).

Privacy: only VRChat names are written. Emails / real names are never
requested, printed or saved. GitHub Actions logs of a public repo are public.

Environment variables:
  PATREON_TOKEN        Creator's Access Token (v2 client). Required (not in --mock).
  PATREON_CAMPAIGN_ID  Optional. If empty, the token's first campaign is used.
  VIP_TIERS            Optional. Comma-separated tier titles or tier ids that
                       give VIP. Empty = every active paying patron is VIP.
  ALLOW_EMPTY          Set to 1 to allow writing an empty list over a non-empty one.

Usage:
  python sync_patreon.py                 # live, writes vip.txt
  python sync_patreon.py --dry-run       # live, prints result count only
  python sync_patreon.py --mock FILE     # offline test with a saved API response
"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://www.patreon.com/api/oauth2/v2"
USER_AGENT = "VRChat-VIP-Sync/1.0"
OUT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vip.txt")
# Hand-written names that are always VIP (owner, admins, gifts). One VRChat name per line, # = comment.
PERMANENT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "permanent.txt")
NOTE_RE = re.compile(r"^\s*vrc(?:hat)?\s*[:=]\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
MAX_NAME_LEN = 64


def fail(msg):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(1)


def api_get(url, token):
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + token,
        "User-Agent": USER_AGENT,
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        # Body may echo request details; print status only.
        fail("Patreon API returned HTTP %d for %s" % (e.code, url.split("?")[0]))
    except urllib.error.URLError as e:
        fail("Network error: %s" % e.reason)


def get_campaign_id(token):
    cid = os.environ.get("PATREON_CAMPAIGN_ID", "").strip()
    if cid:
        return cid
    data = api_get(API + "/campaigns", token)
    camps = data.get("data") or []
    if not camps:
        fail("This token has no campaign. Use the Creator's Access Token of your creator account.")
    return camps[0]["id"]


def fetch_pages(token, campaign_id):
    """Yields each raw page of the members endpoint."""
    params = {
        "include": "currently_entitled_tiers",
        "fields[member]": "patron_status,note",
        "fields[tier]": "title",
        "page[count]": "1000",
    }
    while True:
        url = "%s/campaigns/%s/members?%s" % (API, campaign_id, urllib.parse.urlencode(params))
        page = api_get(url, token)
        yield page
        cursor = (((page.get("meta") or {}).get("pagination") or {}).get("cursors") or {}).get("next")
        if not cursor:
            break
        params["page[cursor]"] = cursor


def clean_name(raw):
    name = raw.replace("\r", " ").replace("\n", " ").strip()
    name = name.lstrip("#").strip()
    if not name or len(name) > MAX_NAME_LEN:
        return None
    return name


def extract(pages, vip_tiers):
    names = set()
    stats = {"active": 0, "vip_tier": 0, "no_name": 0}
    for page in pages:
        tier_titles = {}
        for inc in page.get("included") or []:
            if inc.get("type") == "tier":
                tier_titles[inc["id"]] = ((inc.get("attributes") or {}).get("title") or "").strip().lower()

        for m in page.get("data") or []:
            attrs = m.get("attributes") or {}
            if attrs.get("patron_status") != "active_patron":
                continue
            stats["active"] += 1

            tiers = (((m.get("relationships") or {}).get("currently_entitled_tiers") or {}).get("data")) or []
            tier_keys = set()
            for t in tiers:
                tier_keys.add(t["id"].lower())
                if t["id"] in tier_titles:
                    tier_keys.add(tier_titles[t["id"]])
            if vip_tiers:
                if not (tier_keys & vip_tiers):
                    continue
            elif not tiers:
                continue  # active but not entitled to any tier
            stats["vip_tier"] += 1

            # Every "vrc:" line counts: alt accounts, or old + new name after a rename.
            found = [n for n in (clean_name(x) for x in NOTE_RE.findall(attrs.get("note") or "")) if n]
            if not found:
                stats["no_name"] += 1
                continue
            names.update(found)
    return sorted(names, key=lambda s: s.lower()), stats


def read_permanent():
    if not os.path.exists(PERMANENT_FILE):
        return []
    with open(PERMANENT_FILE, encoding="utf-8") as f:
        out = []
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            name = clean_name(line)
            if name:
                out.append(name)
        return out


def merge(a, b):
    """Union, case-insensitive, keeps the first spelling seen."""
    seen = {}
    for n in list(a) + list(b):
        seen.setdefault(n.lower(), n)
    return sorted(seen.values(), key=lambda s: s.lower())


MANUAL_HEAD = "# ===== اسماء ثابتة: اكتب اسماءك تحت هذا السطر، كل اسم في سطر (ما تنمسح) ====="
AUTO_HEAD = "# ===== اسماء باتريون: تتحدث تلقائيا، لا تعدل تحت هذا السطر ====="


def clean_lines(lines):
    out = []
    for l in lines:
        l = l.strip()
        if l and not l.startswith("#"):
            n = clean_name(l)
            if n:
                out.append(n)
    return out


def read_existing():
    """Returns (manual names, auto names) from the current vip.txt.
    Manual = lines between the two headers. A file without headers is all auto."""
    if not os.path.exists(OUT_FILE):
        return [], []
    with open(OUT_FILE, encoding="utf-8") as f:
        lines = f.read().splitlines()
    heads = [i for i, l in enumerate(lines) if l.strip().startswith("# =====")]
    if len(heads) < 2:
        return [], clean_lines(lines)
    return clean_lines(lines[heads[0] + 1:heads[1]]), clean_lines(lines[heads[1] + 1:])


def main():
    args = sys.argv[1:]
    dry = "--dry-run" in args
    cache = os.environ.get("PATREON_CACHE", "")
    vip_tiers = {t.strip().lower() for t in os.environ.get("VIP_TIERS", "").split(",") if t.strip()}

    if "--cached" in args:
        # Re-apply the Patreon names fetched earlier in this run on top of the newest vip.txt.
        with open(cache, encoding="utf-8") as f:
            patreon = json.load(f)
    else:
        if "--mock" in args:
            path = args[args.index("--mock") + 1]
            with open(path, encoding="utf-8") as f:
                mock = json.load(f)
            pages = mock if isinstance(mock, list) else [mock]
        else:
            token = os.environ.get("PATREON_TOKEN", "").strip()
            if not token:
                fail("PATREON_TOKEN is not set (add it as a GitHub Actions secret).")
            pages = fetch_pages(token, get_campaign_id(token))
        names, stats = extract(pages, vip_tiers)
        patreon = sorted(names, key=lambda s: s.lower())
        print("Active patrons: %d | in VIP tiers: %d | missing 'vrc:' note: %d | from Patreon: %d"
              % (stats["active"], stats["vip_tier"], stats["no_name"], len(patreon)))
        if cache:
            with open(cache, "w", encoding="utf-8") as f:
                json.dump(patreon, f, ensure_ascii=False)

    manual, old_auto = read_existing()
    keep = merge(manual, [])                       # manual section stays exactly the user's names (deduped)
    taken = {n.lower() for n in keep}
    auto = [n for n in merge(patreon, read_permanent()) if n.lower() not in taken]
    print("Fixed (hand-written): %d | Patreon + permanent.txt: %d | total: %d"
          % (len(keep), len(auto), len(keep) + len(auto)))

    if dry:
        return

    if not patreon and old_auto and os.environ.get("ALLOW_EMPTY") != "1":
        fail("Patreon gave no names but vip.txt has %d auto names. Not overwriting "
             "(check VIP_TIERS). Set ALLOW_EMPTY=1 to force." % len(old_auto))

    text = "\n".join([MANUAL_HEAD] + keep + ["", AUTO_HEAD] + auto) + "\n"
    if os.path.exists(OUT_FILE):
        with open(OUT_FILE, encoding="utf-8") as f:
            if f.read() == text:
                print("No change.")
                return
    with open(OUT_FILE, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("vip.txt updated.")


if __name__ == "__main__":
    main()

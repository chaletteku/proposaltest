#!/usr/bin/env python3
"""
Viral Content Sync — Supabase edition
--------------------------------------
Scrapes one tracker's competitors via Apify (profiles for follower counts,
then recent posts), keeps the standout posts, and UPSERTS into the Supabase
`posts` table.

A post is kept when it clears a small noise floor AND passes ANY of three
tests (OR, not AND -- the old AND rule starved small and large accounts
alike):
  1. engagement rate  >= MIN_ER
  2. comments         >= MIN_COMMENTS
  3. engagements      >= OUTLIER_X x that account's OWN median engagements
     (median taken over the posts scraped this run -- a real baseline, so a
     5k-follower account is judged against itself, not against a 300k one)
On top of that, every account always contributes its TOP_N_PER_COMP best
posts, so a quiet week still fills the dashboard instead of showing zero.

Widening the filter costs NOTHING extra on Apify: the scrape already pulls
every post, the filter only decides what gets stored.

Upsert notes: existing posts get their metrics/video URL refreshed (fresh
CDN links let previously skipped videos transcribe); status / transcript /
ai_breakdown are never in the payload, so worked rows are never clobbered.
engagement_rate and viral_score are generated columns — never written.

Env (required): TRACKER ("IG", "FB", "TT", "XHS" or "AI"), APIFY_TOKEN, SUPABASE_URL,
                SUPABASE_SERVICE_ROLE_KEY
Env (tuning, all optional -- set as GitHub Actions *Variables*):
     MIN_ER (0.02)  MIN_COMMENTS (15)  MIN_ENGAGE (20)  OUTLIER_X (1.5)
     TOP_N_PER_COMP (3)  MAX_PER_COMP (15)  DAYS_BACK (60)
     RESULTS_LIMIT (50)  MAX_ROWS (2500)
     TT_MAX_USD (0.75) -- hard spending cap for one TikTok run
     XHS_MAX_USD (0.75) -- hard spending cap for one Xiaohongshu run
"""

import json
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

TRACKER = (os.environ.get("TRACKER") or "AI").strip().upper()
SUPABASE_URL = (os.environ.get("SUPABASE_URL") or "").rstrip("/")

POLL_INTERVAL = 30
POLL_TIMEOUT = 900
PROTECTED = ("拍摄中", "已处理")


def _envf(name, default):
    try:
        return float(os.environ.get(name) or default)
    except ValueError:
        return float(default)


def _envi(name, default):
    try:
        return int(float(os.environ.get(name) or default))
    except ValueError:
        return int(default)


# --- tuning knobs (GitHub Actions Variables; defaults are the loose set) ---
MIN_ER         = _envf("MIN_ER", 0.02)        # 2% engagement rate
MIN_COMMENTS   = _envi("MIN_COMMENTS", 15)    # absolute comment count
MIN_ENGAGE     = _envi("MIN_ENGAGE", 20)      # noise floor: likes+comments
OUTLIER_X      = _envf("OUTLIER_X", 1.5)      # x the account's own median
TOP_N_PER_COMP = _envi("TOP_N_PER_COMP", 3)   # always keep each account's best N
MAX_PER_COMP   = _envi("MAX_PER_COMP", 15)    # cap per account, so one big
                                              # account cannot flood the board
DAYS_BACK      = _envi("DAYS_BACK", 60)       # lookback window (free volume)
RESULTS_LIMIT  = _envi("RESULTS_LIMIT", 50)   # posts scraped per account (costs $)
MAX_ROWS       = _envi("MAX_ROWS", 2500)      # dashboard payload cap
# TikTok's scraper bills per video. Apify stops the run at this many dollars,
# so four weekly runs (4 x 0.75 = $3) plus IG/FB stay inside the free $5/month.
TT_MAX_USD     = _envf("TT_MAX_USD", 0.75)
TT_USD_PER_VIDEO = 0.0037                     # free-plan price per result
# Xiaohongshu (小红书): memo23~xiaohongshu-all-in-one-scraper. One run returns
# each creator's profile (follower count) AND their newest notes. It bills per
# note, per creator profile and per run start; Apify free-plan accounts get at
# most XHS_NOTES_PER_RUN notes per run, so the accounts are split over runs.
XHS_ACTOR        = os.environ.get("XHS_ACTOR") or "memo23~xiaohongshu-all-in-one-scraper"
XHS_MAX_USD      = _envf("XHS_MAX_USD", 0.75)
XHS_USD_PER_NOTE = 0.003
XHS_USD_PER_PROFILE = 0.02
XHS_USD_PER_RUN  = 0.005
XHS_NOTES_PER_RUN = _envi("XHS_NOTES_PER_RUN", 20)   # free-plan cap of the actor
XHS_MIN_PER      = 5                                  # the actor's own minimum
XHS_COVER_BUCKET = "covers"                   # public Supabase Storage bucket


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------


def _request(url, method="GET", data=None, headers=None, timeout=60):
    hdrs = headers or {}
    body = None
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            try:
                return json.loads(raw)
            except (json.JSONDecodeError, ValueError):
                return raw
    except urllib.error.HTTPError as exc:
        print(f"  HTTP {exc.code} for {method} {url[:100]}")
        print(f"  Response: {exc.read().decode('utf-8', errors='replace')[:400]}")
        raise


def sb(path, method="GET", data=None, prefer=None):
    key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    headers = {"apikey": key}  # new-style keys are not JWTs: apikey header only
    if prefer:
        headers["Prefer"] = prefer
    return _request(f"{SUPABASE_URL}/rest/v1/{path}", method, data, headers, 60)


# ---------------------------------------------------------------------------
# Competitors (self-service list in Supabase)
# ---------------------------------------------------------------------------


def fb_handle(n):
    """Facebook page link / @name / plain name -> page slug (or numeric id)."""
    n = (n or "").strip()
    if "facebook.com" in n or "fb.com" in n:
        if "://" not in n:
            n = "https://" + n
        u = urllib.parse.urlparse(n)
        qs = urllib.parse.parse_qs(u.query)
        if u.path.rstrip("/").endswith("profile.php") and qs.get("id"):
            return qs["id"][0]
        parts = [p for p in u.path.split("/") if p]
        if parts and parts[0] in ("pg", "people") and len(parts) > 1:
            parts = parts[1:]
        if not parts or parts[0] in ("watch", "reel", "share", "groups", "events",
                                     "photo", "photo.php", "story.php", "permalink.php"):
            return ""
        n = parts[0]
    return n.lstrip("@").strip().lower()


def fb_page_url(h):
    return (f"https://www.facebook.com/profile.php?id={h}" if h.isdigit()
            else f"https://www.facebook.com/{h}")


def tt_handle(n):
    """TikTok profile link / @name / plain name -> username (no @, lowercase).
    Video links and short links (vm.tiktok.com/...) carry no username -> ''."""
    n = (n or "").strip()
    if "tiktok.com" in n:
        if "://" not in n:
            n = "https://" + n
        parts = [p for p in urllib.parse.urlparse(n).path.split("/") if p]
        if not parts or not parts[0].startswith("@"):
            return ""
        n = parts[0]
    return n.lstrip("@").strip().lower()


XHS_ID_RE = re.compile(r"^[0-9a-f]{24}$")


def xhs_id(n):
    """小红书 profile link / bare user id -> the 24-char user id ('' if neither).
    Note links (/explore/..., /discovery/item/...) carry no user id -> ''."""
    n = (n or "").strip()
    if XHS_ID_RE.match(n.lower()):
        return n.lower()
    m = re.search(r"xiaohongshu\.com/user/profile/([0-9a-fA-F]{24})", n)
    return m.group(1).lower() if m else ""


def xhs_profile_url(uid):
    return f"https://www.xiaohongshu.com/user/profile/{uid}"


def xhs_resolve(link):
    """App share link (xhslink.com/...) -> user id, by following the redirect."""
    m = re.search(r"https?://xhslink\.com/\S+", link or "")
    if not m:
        return ""
    req = urllib.request.Request(m.group(0).rstrip("，,。"), headers={
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                      "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            final, body = resp.geturl(), resp.read(200000).decode("utf-8", "replace")
    except Exception as exc:
        print(f"  WARNING: could not open share link {link[:50]}: {exc}")
        return ""
    return xhs_id(final) or xhs_id(body)


def fetch_competitors():
    rows = sb(f"competitors?select=id,username&tracker=eq.{TRACKER}&active=is.true")
    names = []
    for r in rows:
        n = (r.get("username") or "").strip()
        if TRACKER == "XHS":
            uid = xhs_id(n)
            if not uid and "xhslink.com" in n:
                uid = xhs_resolve(n)
                if uid:
                    # store the real profile link, so the dashboard (which cannot
                    # follow redirects) recognises this account as active
                    try:
                        sb(f"competitors?id=eq.{r['id']}", method="PATCH",
                           data={"username": xhs_profile_url(uid)},
                           prefer="return=minimal")
                        print(f"  share link -> {xhs_profile_url(uid)} (saved)")
                    except Exception as exc:
                        print(f"  WARNING: could not save resolved link: {exc}")
            if not uid:
                print(f"  WARNING: skipping (need a 小红书 profile link): {n[:60]}")
                continue
            if uid not in names:
                names.append(uid)
            continue
        if TRACKER == "TT":
            h = tt_handle(n)
            if not h:
                print(f"  WARNING: skipping non-profile link: {n[:60]}")
                continue
            if h not in names:
                names.append(h)
            continue
        if TRACKER == "FB":
            h = fb_handle(n)
            if not h:
                print(f"  WARNING: skipping non-page link: {n[:60]}")
                continue
            names.append(h)
            continue
        if "instagram.com" in n:
            parts = [p for p in urllib.parse.urlparse(n).path.split("/") if p]
            if not parts or parts[0] in ("p", "reel", "reels", "stories", "tv"):
                print(f"  WARNING: skipping non-profile link: {n[:60]}")
                continue
            n = parts[0]
        n = n.lstrip("@").strip()
        if n:
            names.append(n)
    return names


def suggest_competitors(profile_items):
    """Rolling shortlist: replace last week's un-adopted suggestions with
    this week's most frequent unseen related profiles."""
    existing = {(r.get("username") or "").lower().lstrip("@")
                for r in sb("competitors?select=username")}
    counts = {}
    for prof in profile_items:
        for rp in (prof.get("relatedProfiles") or []):
            u = (rp.get("username") or "").strip().lower()
            if u and u not in existing:
                counts[u] = counts.get(u, 0) + 1
    top = sorted(counts.items(), key=lambda x: -x[1])[:8]
    if not top:
        print("[Suggest] no new related profiles this run")
        return
    # clear old un-adopted suggestions for this tracker
    pat = urllib.parse.quote("系统推荐*")
    sb(f"competitors?tracker=eq.{TRACKER}&active=is.false&notes=like.{pat}",
       method="DELETE", prefer="return=minimal")
    today = datetime.now(timezone.utc).date().isoformat()
    sb("competitors", method="POST", prefer="return=minimal", data=[
        {"username": u, "tracker": TRACKER, "active": False,
         "notes": f"系统推荐 {today}(相关度 {n})— 觉得好就把 active 打勾"}
        for u, n in top
    ])
    print(f"[Suggest] refreshed shortlist: {', '.join(u for u, _ in top)}")


# ---------------------------------------------------------------------------
# Apify
# ---------------------------------------------------------------------------


def run_actor(token, actor_id, actor_input, label, max_usd=None):
    print(f"[{label}] {actor_id}...")
    cap = f"&maxTotalChargeUsd={max_usd:.2f}" if max_usd else ""
    result = _request(f"https://api.apify.com/v2/acts/{actor_id}/runs?token={token}{cap}",
                      "POST", actor_input, timeout=120)
    run_id = result["data"]["id"]
    print(f"  run {run_id}")
    deadline = time.time() + POLL_TIMEOUT
    while time.time() < deadline:
        time.sleep(POLL_INTERVAL)
        st = _request(f"https://api.apify.com/v2/actor-runs/{run_id}?token={token}",
                      timeout=30)["data"]
        print(f"  {st['status']}")
        if st["status"] == "SUCCEEDED":
            items = _request(
                f"https://api.apify.com/v2/datasets/{st['defaultDatasetId']}/items"
                f"?token={token}&clean=true", timeout=120)
            items = items if isinstance(items, list) else []
            if not items:
                # an empty result with a green run: show why (the actor's own log)
                try:
                    log = _request(f"https://api.apify.com/v2/actor-runs/{run_id}/log"
                                   f"?token={token}", timeout=30)
                    log = log.decode("utf-8", "replace") if isinstance(log, bytes) else str(log)
                    print("  0 results. Actor log (last lines):")
                    for line in log.strip().splitlines()[-25:]:
                        print("    | " + line[:300])
                except Exception as exc:
                    print(f"  0 results (could not read the actor log: {exc})")
            return items
        if st["status"] in ("FAILED", "ABORTED", "TIMED-OUT"):
            raise RuntimeError(f"Apify run ended: {st['status']}")
    # abort so a run nobody will fetch stops billing
    try:
        _request(f"https://api.apify.com/v2/actor-runs/{run_id}/abort?token={token}",
                 "POST", timeout=30)
        print(f"  aborted {run_id} to stop billing")
    except Exception as exc:
        print(f"  WARNING: could not abort {run_id}: {exc}")
    raise TimeoutError(f"run {run_id} exceeded {POLL_TIMEOUT}s — fewer competitors "
                       f"or a higher POLL_TIMEOUT needed")


# ---------------------------------------------------------------------------
# Transform
# ---------------------------------------------------------------------------


def parse_date(v):
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v, tz=timezone.utc).date().isoformat()
    if isinstance(v, str):
        try:
            return datetime.fromisoformat(v.replace("Z", "+00:00")).date().isoformat()
        except ValueError:
            pass
    return None


def post_type(p):
    m = {"Image": "Image", "Video": "Video", "Sidecar": "Carousel", "Reel": "Reel"}
    return m.get((p.get("type") or "").strip(),
                 "Video" if p.get("isVideo") else "Image")


def _rec(row):
    likes, comments, fol = row["likes"], row["comments"], row["followers"]
    return {
        "row": row,
        "eng": likes + comments,
        "er": (likes + comments) / fol,
        "comments": comments,
        # same weighting the dashboard sorts by, so "top N" means the same thing
        "score": (likes + comments * 3) / fol * 100,
    }


def ig_by_comp(posts, followers_map, today):
    by_comp, nofol, broken = {}, 0, 0
    for p in posts:
        if p.get("error") or not p.get("shortCode"):
            broken += 1
            continue
        u = (p.get("ownerUsername") or (p.get("owner") or {}).get("username") or "")
        u = u.lower().strip()
        fol = followers_map.get(u, 0)
        if not fol:
            nofol += 1
            continue
        pt = post_type(p)
        tags = p.get("hashtags") or []
        by_comp.setdefault(u, []).append(_rec({
            "post_id": p["shortCode"],
            "tracker": TRACKER,
            "competitor": u,
            "caption": (p.get("caption") or "")[:5000],
            "post_type": pt,
            "likes": int(p.get("likesCount") or p.get("likes") or 0),
            "comments": int(p.get("commentsCount") or p.get("comments") or 0),
            "followers": fol,
            "post_date": parse_date(p.get("timestamp")),
            "post_url": f"https://www.instagram.com/p/{p['shortCode']}/",
            "thumbnail_url": p.get("displayUrl") or p.get("imageUrl") or None,
            "video_url": p.get("videoUrl") or None,
            "hashtags": ", ".join(tags) if isinstance(tags, list) else str(tags),
            "is_video": bool(p.get("isVideo") or pt in ("Video", "Reel")),
            "last_synced": today,
        }))
    return by_comp, nofol, broken


def _int(v):
    if isinstance(v, dict):
        v = v.get("count") or v.get("total_count") or 0
    try:
        return int(float(v or 0))
    except (TypeError, ValueError):
        return 0


def fb_by_comp(posts, followers_map, today):
    """Facebook pages: apify~facebook-posts-scraper output -> rows.
    `likes` on FB = total reactions (all emoji), the closest match to IG likes."""
    by_comp, nofol, broken = {}, 0, 0
    for p in posts:
        pid = str(p.get("postId") or p.get("id") or "").strip()
        url = p.get("url") or p.get("topLevelUrl") or ""
        if p.get("error") or not (pid or url):
            broken += 1
            continue
        if not pid:
            pid = re.sub(r"\W+", "_", url.split("facebook.com/")[-1])[:80]
        # which tracked page this post belongs to: the input URL echoed back
        u = (fb_handle(p.get("facebookUrl") or p.get("inputUrl") or "")
             or fb_handle((p.get("user") or {}).get("profileUrl") or "")
             or (p.get("pageName") or "").strip().lower())
        fol = followers_map.get(u, 0)
        if not fol:
            nofol += 1
            continue
        media = p.get("media") or []
        m0 = media[0] if media and isinstance(media[0], dict) else {}
        kind = (m0.get("__typename") or m0.get("type") or "").lower()
        is_video = bool(p.get("isVideo") or "video" in kind
                        or "/videos/" in url or "/reel/" in url or "/watch" in url)
        direct = (p.get("videoUrl") or m0.get("videoUrl") or m0.get("video_url")
                  or m0.get("playable_url") or m0.get("browser_native_hd_url")
                  or m0.get("browser_native_sd_url"))
        thumb = (m0.get("thumbnail") or (m0.get("photo_image") or {}).get("uri")
                 or (m0.get("image") or {}).get("uri") if m0 else None)
        text = p.get("text") or p.get("postText") or ""
        tags = re.findall(r"#([\w\u4e00-\u9fff]+)", text)
        by_comp.setdefault(u, []).append(_rec({
            "post_id": "fb_" + pid,
            "tracker": TRACKER,
            "competitor": u,
            "caption": text[:5000],
            "post_type": ("Reel" if "/reel/" in url else "Video") if is_video
                         else ("Image" if m0 else "Text"),
            "likes": _int(p.get("likes") or p.get("reactionsCount")
                          or p.get("topReactionsCount")),
            "comments": _int(p.get("comments") or p.get("commentsCount")),
            "followers": fol,
            "post_date": parse_date(p.get("time") or p.get("timestamp")),
            "post_url": url or f"https://www.facebook.com/{pid}",
            "thumbnail_url": thumb or None,
            # no direct mp4? keep the post link: transcribe_videos.py fetches it with yt-dlp
            "video_url": (direct or url or None) if is_video else None,
            "hashtags": ", ".join(dict.fromkeys(tags)),
            "is_video": is_video,
            "last_synced": today,
        }))
    return by_comp, nofol, broken


def tt_by_comp(posts, today):
    """TikTok: clockworks~tiktok-scraper output -> rows.
    One scrape returns the videos AND the author's follower count, so there is
    no separate profile step. `likes` = hearts (diggCount); plays / shares /
    saves go to their own columns (views / shares / saves)."""
    from datetime import timedelta
    cutoff = (datetime.now(timezone.utc) - timedelta(days=DAYS_BACK)).date().isoformat()
    by_comp, nofol, broken, old = {}, 0, 0, 0
    for p in posts:
        vid = str(p.get("id") or "").strip()
        if p.get("error") or not vid:
            if p.get("error"):
                print(f"  WARNING: {str(p.get('input') or p.get('url') or '')[:50]} "
                      f"-> {str(p.get('error'))[:80]}")
            broken += 1
            continue
        am = p.get("authorMeta") or {}
        u = (am.get("name") or tt_handle(p.get("input") or "") or "").strip().lower()
        fol = _int(am.get("fans"))
        if not u or not fol:
            nofol += 1
            continue
        day = parse_date(p.get("createTimeISO") or p.get("createTime"))
        # date filter done here, not on Apify: their date filter is a paid add-on
        if day and day < cutoff:
            old += 1
            continue
        vm = p.get("videoMeta") or {}
        text = p.get("text") or ""
        tags = [h.get("name") for h in (p.get("hashtags") or [])
                if isinstance(h, dict) and h.get("name")]
        url = p.get("webVideoUrl") or f"https://www.tiktok.com/@{u}/video/{vid}"
        slides = bool(p.get("isSlideshow"))
        by_comp.setdefault(u, []).append(_rec({
            "post_id": "tt_" + vid,
            "tracker": TRACKER,
            "competitor": u,
            "caption": text[:5000],
            "post_type": "Carousel" if slides else "Video",
            "likes": _int(p.get("diggCount")),
            "comments": _int(p.get("commentCount")),
            "followers": fol,
            "views": _int(p.get("playCount")),
            "shares": _int(p.get("shareCount")),
            "saves": _int(p.get("collectCount")),
            "post_date": day,
            "post_url": url,
            "thumbnail_url": vm.get("coverUrl") or vm.get("originalCoverUrl") or None,
            # the post link, not an mp4: transcribe_videos.py fetches it with yt-dlp
            "video_url": None if slides else url,
            "hashtags": ", ".join(dict.fromkeys(tags)),
            "is_video": not slides,
            "last_synced": today,
        }))
    if old:
        print(f"  {old} videos older than {DAYS_BACK} days skipped")
    return by_comp, nofol, broken


def _pick(d, *keys):
    """First non-empty value among several possible field names."""
    for k in keys:
        v = d.get(k)
        if v not in (None, "", [], {}):
            return v
    return None


def xhs_row_uid(p):
    """Which tracked account an actor row belongs to."""
    a = p.get("author") if isinstance(p.get("author"), dict) else {}
    u = p.get("user") if isinstance(p.get("user"), dict) else {}
    for v in (p.get("creatorId"), p.get("authorId"), p.get("userId"),
              p.get("author_user_id"), p.get("user_id"), p.get("userid"),
              a.get("user_id"), a.get("userid"), a.get("id"),
              u.get("user_id"), u.get("userid"), u.get("id"),
              p.get("authorUrl"), p.get("profileUrl"), p.get("url"),
              p.get("profile_url"), p.get("input")):
        uid = xhs_id(str(v or ""))
        if uid:
            return uid
    return ""


def xhs_date(v):
    if isinstance(v, str) and v.strip().isdigit():
        v = int(v)
    if isinstance(v, (int, float)) and v > 1e11:      # milliseconds
        v = v / 1000
    return parse_date(v)


def xhs_by_comp(posts, followers_map, names_map, today):
    """小红书: memo23~xiaohongshu-all-in-one-scraper note rows -> rows.
    `likes` = 点赞; 收藏 / 分享 go to saves / shares. Xiaohongshu shows no
    play count, so `views` stays empty unless the scraper happens to return one.
    The first caption line is the note title -- the dashboard shows it as the hook."""
    from datetime import timedelta
    cutoff = (datetime.now(timezone.utc) - timedelta(days=DAYS_BACK)).date().isoformat()
    by_comp, nofol, broken, old = {}, 0, 0, 0
    for p in posts:
        if (p.get("type") or p.get("record_type") or "note") != "note":
            continue
        nid = str(_pick(p, "noteId", "note_id", "id") or "").strip()
        if p.get("error") or not nid:
            if p.get("error"):
                print(f"  WARNING: {str(p.get('input') or '')[:50]} "
                      f"-> {str(p.get('error'))[:80]}")
            broken += 1
            continue
        u = xhs_row_uid(p)
        fol = followers_map.get(u, 0) or _int(p.get("creatorFollowers"))
        if not u or not fol:
            nofol += 1
            continue
        nick = str(_pick(p, "authorName", "author_nickname", "nickname") or "").strip()
        if nick:
            names_map.setdefault(u, nick)
        day = xhs_date(_pick(p, "publishedAt", "create_time", "time", "publish_time", "timestamp"))
        if day and day < cutoff:          # pinned notes are often old
            old += 1
            continue
        title = str(_pick(p, "title", "display_title") or "").strip()
        desc = str(_pick(p, "text", "desc", "description", "content") or "").strip()
        desc = desc.replace("[话题]#", "")            # "#tag[话题]#" -> "#tag"
        text = title + "\n" + desc if title and desc and not desc.startswith(title) \
            else (desc or title)
        tags = p.get("hashtags") or re.findall(r"#([\w\u4e00-\u9fff]+)", desc)
        tags = [t.get("name") if isinstance(t, dict) else t for t in tags]
        imgs = p.get("images") or p.get("image_urls") or []
        kind = str(_pick(p, "kind", "note_type", "noteType") or "").lower()
        video_url = _pick(p, "videoUrl", "video_url", "video")
        if not isinstance(video_url, str):
            video_url = None
        is_video = kind == "video" or bool(video_url)
        url = _pick(p, "url", "note_url") or f"https://www.xiaohongshu.com/explore/{nid}"
        tok = str(_pick(p, "xsecToken", "xsec_token") or "")
        if tok and "xsec_token" not in url:
            # without the token the web link often answers "当前笔记暂时无法浏览"
            url += (("&" if "?" in url else "?") + "xsec_token="
                    + urllib.parse.quote(tok, safe="=") + "&xsec_source=pc_user")
        cover = _pick(p, "coverUrl", "cover_url", "cover") or (imgs[0] if imgs else None)
        if isinstance(cover, dict):
            cover = _pick(cover, "url", "url_default", "url_pre")
        views = _int(p.get("view_count"))
        by_comp.setdefault(u, []).append(_rec({
            "post_id": "xhs_" + nid,
            "tracker": TRACKER,
            "competitor": u,
            "author_name": names_map.get(u) or None,
            "caption": text[:5000],
            "post_type": "Video" if is_video else (
                "Carousel" if max(len(imgs), _int(p.get("imageCount"))) > 1 else "Image"),
            "likes": _int(_pick(p, "likes", "liked_count")),
            "comments": _int(_pick(p, "comments", "commentsCount", "comments_count")),
            "followers": fol,
            "views": views or None,
            "shares": _int(_pick(p, "shares", "shared_count", "share_count")),
            "saves": _int(_pick(p, "saves", "collects", "collected_count")),
            "post_date": day,
            "post_url": url,
            "thumbnail_url": cover or None,
            # a signed mp4 that expires within hours; transcription runs right
            # after this sync. No mp4? the note link goes through yt-dlp instead.
            "video_url": (video_url or url) if is_video else None,
            "hashtags": ", ".join(dict.fromkeys(str(t) for t in tags if t)),
            "is_video": is_video,
            "last_synced": today,
        }))
    if old:
        print(f"  {old} notes older than {DAYS_BACK} days skipped")
    return by_comp, nofol, broken


def xhs_known_covers():
    """Covers earlier runs already copied to Supabase Storage (not fetched twice)."""
    try:
        rows = sb("posts?select=post_id,competitor,followers,thumbnail_url&tracker=eq.XHS"
                  "&order=last_synced.desc.nullslast&limit=1000")
    except Exception as exc:
        print(f"  NOTE: could not read earlier 小红书 rows ({exc})")
        return {}, {}
    mark = f"/storage/v1/object/public/{XHS_COVER_BUCKET}/"
    known = {}
    for r in rows:
        known[r.get("competitor")] = max(known.get(r.get("competitor"), 0),
                                         int(r.get("followers") or 0))
    return ({r["post_id"]: r["thumbnail_url"] for r in rows
             if mark in (r.get("thumbnail_url") or "")}, known)


def _storage(path, method="POST", body=None, headers=None):
    key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    hdrs = {"apikey": key, "Authorization": f"Bearer {key}"}
    hdrs.update(headers or {})
    req = urllib.request.Request(f"{SUPABASE_URL}/storage/v1/{path}",
                                 data=body, headers=hdrs, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def xhs_host_covers(rows, have):
    """小红书 cover links are signed and die within hours, and the site blocks
    hot-linking. Copy each kept cover into a public Supabase Storage bucket and
    point thumbnail_url there, so the dashboard keeps showing it. Any failure
    leaves the original link in place -- the sync itself never fails on covers."""
    try:
        _storage("bucket", body=json.dumps(
            {"id": XHS_COVER_BUCKET, "name": XHS_COVER_BUCKET, "public": True}).encode(),
            headers={"Content-Type": "application/json"})
        print(f"  [Covers] created public bucket '{XHS_COVER_BUCKET}'")
    except urllib.error.HTTPError as exc:
        msg = exc.read().decode("utf-8", "replace")
        if exc.code not in (400, 409) or "exist" not in msg.lower():
            print(f"  [Covers] cannot use Supabase Storage (HTTP {exc.code}: "
                  f"{msg[:120]}) -- keeping the original cover links")
            return
    except Exception as exc:
        print(f"  [Covers] cannot reach Supabase Storage ({exc}) -- keeping original links")
        return
    done = reused = failed = 0
    for r in rows:
        if r["post_id"] in have:
            r["thumbnail_url"] = have[r["post_id"]]
            reused += 1
            continue
        src = r.get("thumbnail_url")
        if not src:
            continue
        try:
            req = urllib.request.Request(src.replace("http://", "https://", 1), headers={
                "User-Agent": "Mozilla/5.0", "Referer": "https://www.xiaohongshu.com/"})
            with urllib.request.urlopen(req, timeout=45) as resp:
                ctype = (resp.headers.get("Content-Type") or "image/jpeg").split(";")[0]
                data = resp.read(6_000_000)
            if not ctype.startswith("image/") or len(data) < 500:
                raise ValueError(f"not an image ({ctype}, {len(data)} bytes)")
            ext = {"image/webp": "webp", "image/png": "png",
                   "image/heic": "heic", "image/avif": "avif"}.get(ctype, "jpg")
            name = f"{r['post_id']}.{ext}"
            _storage(f"object/{XHS_COVER_BUCKET}/{name}", body=data,
                     headers={"Content-Type": ctype, "x-upsert": "true",
                              "Cache-Control": "max-age=31536000"})
            r["thumbnail_url"] = (f"{SUPABASE_URL}/storage/v1/object/public/"
                                  f"{XHS_COVER_BUCKET}/{name}")
            done += 1
        except Exception as exc:
            failed += 1
            if failed <= 3:
                print(f"  [Covers] {r['post_id']}: {str(exc)[:100]}")
    print(f"  [Covers] {done} saved, {reused} already saved, {failed} failed")


EXTRA_COLS = ("views", "shares", "saves", "author_name")


def upsert(rows):
    """Write rows. A database created before the TikTok columns existed
    rejects them (PGRST204) -- retry without, so the sync still lands, and
    print the one line of SQL that adds them."""
    def write(batch_rows):
        for i in range(0, len(batch_rows), 100):
            sb("posts?on_conflict=post_id", method="POST", data=batch_rows[i:i+100],
               prefer="resolution=merge-duplicates,return=minimal")
    try:
        write(rows)
    except urllib.error.HTTPError as exc:
        if exc.code != 400 or not any(c in rows[0] for c in EXTRA_COLS):
            raise
        print("  NOTE: posts 表还缺 views / shares / saves / author_name 其中几列 —— "
              "这次先不存播放/收藏数和账号昵称。")
        print("        到 Supabase → SQL Editor 跑这一句,下次同步就会有:")
        print("        alter table posts add column if not exists views bigint, "
              "add column if not exists shares integer, "
              "add column if not exists saves integer, "
              "add column if not exists author_name text;")
        write([{k: v for k, v in r.items() if k not in EXTRA_COLS} for r in rows])


def to_rows(by_comp, nofol, broken):
    """Judge each account against ITSELF and guarantee every account
    contributes its best few posts."""
    rows, below_total, rescued_total = [], 0, 0
    print(f"  {'账号':<24}{'抓到':>5}{'入选':>5}{'补位':>5}  基准/中位互动")
    for u in sorted(by_comp):
        recs = by_comp[u]
        engs = [r["eng"] for r in recs]
        med = statistics.median(engs) if len(engs) >= 3 else 0
        keep_ids, kept = set(), []
        for r in recs:
            if r["eng"] < MIN_ENGAGE:
                continue
            if (r["er"] >= MIN_ER
                    or r["comments"] >= MIN_COMMENTS
                    or (med > 0 and r["eng"] >= OUTLIER_X * med)):
                keep_ids.add(r["row"]["post_id"])
                kept.append(r)
        passed = len(kept)
        # safety net: a quiet account still contributes its best posts
        rescued = 0
        if passed < TOP_N_PER_COMP:
            for r in sorted(recs, key=lambda r: -r["score"]):
                if r["row"]["post_id"] in keep_ids:
                    continue
                keep_ids.add(r["row"]["post_id"])
                kept.append(r)
                rescued += 1
                if len(kept) >= TOP_N_PER_COMP:
                    break
        # cap: keep the best MAX_PER_COMP so one large account cannot flood
        capped = 0
        if len(kept) > MAX_PER_COMP:
            kept.sort(key=lambda r: -r["score"])
            capped = len(kept) - MAX_PER_COMP
            kept = kept[:MAX_PER_COMP]
        below_total += len(recs) - passed
        rescued_total += rescued
        rows.extend(r["row"] for r in kept)
        note = f" · 超额截掉 {capped}" if capped else ""
        print(f"  @{u:<23}{len(recs):>5}{len(kept):>5}{rescued:>5}  "
              f"中位 {int(med)} 互动 · {recs[0]['row']['followers']:,} 粉{note}")

    print(f"  ── 合计 {len(rows)} 条入库 "
          f"({len(rows) - rescued_total} 达标 + {rescued_total} 补位) | "
          f"{below_total} 条未达标 | {nofol} 条缺粉丝数 | {broken} 条抓取失败")
    if len(rows) < 20:
        print("  提示: 内容偏少。到仓库 Settings → Variables 调松阈值，例如")
        print("        MIN_ER=0.01  MIN_COMMENTS=8  OUTLIER_X=1.2  TOP_N_PER_COMP=5")
        print("        想要每个账号更多条 → 调大 MAX_PER_COMP")
        print("        或在 Supabase 的 competitors 表多加几个竞对账号。")
    return rows


# ---------------------------------------------------------------------------
# Cleanup (dashboard weight, not Supabase limits — free tier holds 500MB)
# ---------------------------------------------------------------------------


def cleanup():
    rows = sb("posts?select=post_id,status,last_synced&order=last_synced.asc.nullsfirst")
    if len(rows) <= MAX_ROWS:
        print(f"[Cleanup] {len(rows)} rows <= {MAX_ROWS}, nothing removed")
        return
    overflow = len(rows) - MAX_ROWS
    victims = [r["post_id"] for r in rows if r.get("status") not in PROTECTED][:overflow]
    if not victims:
        print(f"[Cleanup] WARNING: {overflow} over cap but all rows carry work")
        return
    for i in range(0, len(victims), 100):
        chunk = ",".join(victims[i:i+100])  # IG shortcodes are URL-safe
        sb(f"posts?post_id=in.({chunk})",
           method="DELETE", prefer="return=minimal")
    print(f"[Cleanup] removed {len(victims)} oldest unworked rows")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main():
    token = (os.environ.get("APIFY_TOKEN") or "").strip()
    if not token or not SUPABASE_URL or not os.environ.get("SUPABASE_SERVICE_ROLE_KEY"):
        print("ERROR: APIFY_TOKEN / SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY required")
        sys.exit(1)

    names = fetch_competitors()
    if not names:
        print(f"No active {TRACKER} competitors in Supabase — nothing to do.")
        return
    print(f"[{TRACKER}] {len(names)} competitors: {', '.join(names[:8])}"
          + (" ..." if len(names) > 8 else ""))
    print(f"  filter: ER>={MIN_ER:.1%} OR comments>={MIN_COMMENTS} OR "
          f"engagements>={OUTLIER_X}x own median | floor {MIN_ENGAGE} | "
          f"keep {TOP_N_PER_COMP}-{MAX_PER_COMP} per account")

    today = datetime.now(timezone.utc).date().isoformat()
    if TRACKER == "TT":
        # one actor, one run: videos + follower counts together. No Apify date
        # filter and no video download -- both are paid add-ons we don't need.
        cap = max(TT_MAX_USD, 0.5)            # 0.5 is the lowest cap Apify accepts
        fit = int(cap / TT_USD_PER_VIDEO / max(len(names), 1))
        est = len(names) * RESULTS_LIMIT * TT_USD_PER_VIDEO
        print(f"  预计花费 <= ${est:.2f}(上限 ${cap:.2f},到了就自动停)")
        if est > cap:
            print(f"  NOTE: {len(names)} 个账号 x {RESULTS_LIMIT} 条 超过上限,"
                  f"这次每个账号只抓 {fit} 条。想抓更多:减少账号,"
                  f"或在 Variables 把 TT_MAX_USD 调高(会多花 Apify 额度)。")
        per = max(1, min(RESULTS_LIMIT, fit))
        posts = run_actor(token, "clockworks~tiktok-scraper",
                          {"profiles": names, "resultsPerPage": per,
                           "profileScrapeSections": ["videos"],
                           "profileSorting": "latest",
                           # pinned videos are usually old (outside DAYS_BACK)
                           # but would still be billed -- skip them
                           "excludePinnedPosts": True,
                           "shouldDownloadVideos": False,
                           "shouldDownloadCovers": False,
                           "downloadSubtitlesOptions": "NEVER_DOWNLOAD_SUBTITLES"},
                          "TikTok videos", max_usd=cap)
        print(f"  scraped {len(posts)} videos (<= {per}/account, "
              f"keeping the last {DAYS_BACK} days)")
        rows = to_rows(*tt_by_comp(posts, today))
    elif TRACKER == "XHS":
        cap = max(XHS_MAX_USD, 0.5)           # 0.5 is the lowest cap Apify accepts
        per = max(XHS_MIN_PER, min(RESULTS_LIMIT, XHS_NOTES_PER_RUN))
        group = max(1, XHS_NOTES_PER_RUN // per)       # accounts per run

        def cost(n_acc, n_per):
            runs = -(-n_acc // max(1, XHS_NOTES_PER_RUN // n_per))
            return (n_acc * (XHS_USD_PER_PROFILE + n_per * XHS_USD_PER_NOTE)
                    + runs * XHS_USD_PER_RUN)

        if cost(len(names), per) > cap and per > XHS_MIN_PER:
            print(f"  NOTE: {len(names)} 个账号 x {per} 条 超过上限 ${cap:.2f},"
                  f"这次每个账号改抓 {XHS_MIN_PER} 条。")
            per = XHS_MIN_PER
            group = max(1, XHS_NOTES_PER_RUN // per)
        while len(names) > 1 and cost(len(names), per) > cap:
            print(f"  NOTE: 超过上限 ${cap:.2f},这次跳过 {names[-1]}。想全抓:"
                  f"在 Variables 把 XHS_MAX_USD 调高(会多花 Apify 额度)。")
            names = names[:-1]
        print(f"  预计花费 <= ${cost(len(names), per):.2f}(上限 ${cap:.2f})· "
              f"每个账号最新 {per} 条 · 分 {-(-len(names) // group)} 次抓")

        have_covers, known_fol = xhs_known_covers()
        followers, names_map, notes, spent = {}, {}, [], 0.0
        for i in range(0, len(names), group):
            chunk = names[i:i + group]
            try:
                items = run_actor(token, XHS_ACTOR,
                                  {"creators": chunk, "includeCreatorNotes": True,
                                   "maxNotesPerCreator": per,
                                   "maxItems": per * len(chunk),
                                   # filtered before billing: old notes cost nothing
                                   "publishedAfter": f"{DAYS_BACK}d"},
                                  f"小红书 {i // group + 1}", max_usd=max(cap - spent, 0.5))
            except Exception as exc:
                print(f"  WARNING: {', '.join(chunk)} 这一批失败: {str(exc)[:160]}")
                continue
            spent += cost(len(chunk), per)
            for it in items:
                kind = it.get("type") or ""
                if kind == "note":
                    notes.append(it)
                    continue
                u = xhs_row_uid(it)
                c = _int(_pick(it, "followers", "fans", "followerCount", "followersCount"))
                if kind == "creator":
                    print(f"  creator {u}: followers={it.get('followers')!r} "
                          f"notes={it.get('notes')!r} name={it.get('name')!r}")
                if u and c:
                    followers[u] = c
                nick = str(_pick(it, "name", "nickname", "userName") or "").strip()
                if u and nick:
                    names_map[u] = nick
                if kind and kind != "creator":
                    print(f"  NOTE: unexpected row type '{kind}': {sorted(it.keys())[:20]}")
            if i == 0 and items:
                for kind in ("creator", "note"):
                    one = next((x for x in items if x.get("type") == kind), None)
                    if one:
                        print(f"  {kind} fields: {sorted(one.keys())}")
        # The scraper sometimes answers with a rounded placeholder (5,747 -> 1,000).
        # The note rows carry their own copy; take the larger, and never accept a
        # sudden big drop against what earlier runs stored.
        for n in notes:
            u, c = xhs_row_uid(n), _int(n.get("creatorFollowers"))
            if u and c > followers.get(u, 0):
                followers[u] = c
        for u in names:
            old, new = known_fol.get(u, 0), followers.get(u, 0)
            if old and new < old * 0.6:
                print(f"  NOTE: {u} 粉丝数这次回传 {new:,},之前是 {old:,} —— 看起来不对,沿用之前的。")
                followers[u] = old
        print(f"  scraped {len(notes)} notes from {len(names)} accounts "
              f"(<= {per}/account, last {DAYS_BACK} days) · "
              f"followers for {sum(1 for u in names if u in followers)}/{len(names)}")
        rows = to_rows(*xhs_by_comp(notes, followers, names_map, today))
        for r in rows:                       # nickname learnt from a later row
            r["author_name"] = r.get("author_name") or names_map.get(r["competitor"])
        if rows:
            xhs_host_covers(rows, have_covers)
    elif TRACKER == "FB":
        urls = [{"url": fb_page_url(h)} for h in names]
        pages = run_actor(token, "apify~facebook-pages-scraper",
                          {"startUrls": urls}, "Step 1 pages")
        followers = {}
        for pr in pages:
            c = _int(pr.get("followers") or pr.get("followersCount")
                     or pr.get("likes"))
            if not c:
                continue
            for k in (pr.get("facebookUrl"), pr.get("inputUrl"),
                      pr.get("pageUrl"), pr.get("url")):
                h = fb_handle(k or "")
                if h:
                    followers[h] = c
            if pr.get("pageId"):
                followers[str(pr["pageId"])] = c
            if pr.get("title") or pr.get("pageName"):
                followers[(pr.get("title") or pr.get("pageName")).strip().lower()] = c
        print(f"  followers for {sum(1 for h in names if h in followers)}/{len(names)}")
        posts = run_actor(token, "apify~facebook-posts-scraper",
                          {"startUrls": urls, "resultsLimit": RESULTS_LIMIT,
                           "onlyPostsNewerThan": f"{DAYS_BACK} days"}, "Step 2 posts")
        print(f"  scraped {len(posts)} posts (last {DAYS_BACK} days, "
              f"<= {RESULTS_LIMIT}/page)")
        rows = to_rows(*fb_by_comp(posts, followers, today))
    else:
        profiles = run_actor(token, "apify~instagram-profile-scraper",
                             {"usernames": names}, "Step 1 profiles")
        followers = {}
        for pr in profiles:
            u = (pr.get("username") or "").lower().strip()
            c = pr.get("followersCount") or pr.get("followers") or 0
            if u and c:
                followers[u] = int(c)
        print(f"  followers for {len(followers)}/{len(names)}")

        try:
            suggest_competitors(profiles)
        except Exception as exc:
            print(f"[Suggest] skipped ({exc})")

        posts = run_actor(token, "apify~instagram-post-scraper",
                          {"username": names, "resultsLimit": RESULTS_LIMIT,
                           "onlyPostsNewerThan": f"{DAYS_BACK} days"}, "Step 2 posts")
        print(f"  scraped {len(posts)} posts (last {DAYS_BACK} days, "
              f"<= {RESULTS_LIMIT}/account)")
        rows = to_rows(*ig_by_comp(posts, followers, today))

    if rows:
        upsert(rows)
        print(f"[Upsert] {len(rows)} rows written")

        # An IG 403 usually means the CDN signature expired, not that the video
        # is gone. This sync just refreshed those URLs — clear the fail marks so
        # transcription gets another shot with the fresh links.
        mark = urllib.parse.quote("(转录失败)")
        sb(f"posts?transcript=eq.{mark}&last_synced=eq.{today}",
           method="PATCH", data={"transcript": None}, prefer="return=minimal")
        print("[Upsert] reopened previously-failed transcripts with fresh URLs")
    else:
        print("[Upsert] nothing passed the filter — check the per-account table "
              "above, then loosen the Variables or add more competitors")

    try:
        cleanup()
    except Exception as exc:
        print(f"[Cleanup] skipped ({exc})")

    print("Done.")


if __name__ == "__main__":
    main()

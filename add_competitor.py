#!/usr/bin/env python3
"""
Add one competitor without touching SQL.
Run from GitHub: Actions -> Add Competitor -> Run workflow -> paste the link.

The platform is read from the link (xiaohongshu / tiktok / facebook /
instagram); a bare account name needs the TRACKER input. An account that is
already on the list is switched back on instead of being added twice.

Env: LINK, TRACKER (optional: IG / FB / TT / XHS), SUPABASE_URL,
     SUPABASE_SERVICE_ROLE_KEY
"""
import os
import sys

link = (os.environ.get("LINK") or "").strip()
want = (os.environ.get("TRACKER") or "").strip().upper()
host = link.lower()
tracker = ("XHS" if "xiaohongshu.com" in host or "xhslink.com" in host
           else "TT" if "tiktok.com" in host
           else "FB" if "facebook.com" in host or "fb.com" in host
           else "IG" if "instagram.com" in host
           else want)
if not link or tracker not in ("IG", "FB", "TT", "XHS"):
    print("ERROR: 贴账号主页链接;只填账号名的话,要在「平台」选 IG / FB / TT / XHS")
    sys.exit(1)
os.environ["TRACKER"] = tracker
import sync_content as sc  # noqa: E402  (reads TRACKER at import)


def key_of(name):
    """The same identity sync_content.py scrapes by."""
    n = (name or "").strip()
    if tracker == "XHS":
        return sc.xhs_id(n) or (sc.xhs_resolve(n) if "xhslink.com" in n else "")
    if tracker == "TT":
        return sc.tt_handle(n)
    if tracker == "FB":
        return sc.fb_handle(n)
    if "instagram.com" in n:
        import urllib.parse
        parts = [p for p in urllib.parse.urlparse(
            n if "://" in n else "https://" + n).path.split("/") if p]
        if not parts or parts[0] in ("p", "reel", "reels", "stories", "tv"):
            return ""
        n = parts[0]
    return n.lstrip("@").strip().lower()


key = key_of(link)
if not key:
    print(f"ERROR: 认不出这个账号 —— 要贴【主页】链接,不是帖子/笔记链接: {link[:80]}")
    sys.exit(1)
username = sc.xhs_profile_url(key) if tracker == "XHS" else key

rows = sc.sb(f"competitors?select=id,username,active&tracker=eq.{tracker}")
same = [r for r in rows if r.get("username") == username
        or (r.get("active") is not None and key_of(r.get("username")) == key)]
if same:
    if same[0].get("active"):
        print(f"[{tracker}] 已经在追踪了: {same[0]['username']}")
    else:
        sc.sb(f"competitors?id=eq.{same[0]['id']}", method="PATCH",
              data={"active": True, "notes": None}, prefer="return=minimal")
        print(f"[{tracker}] 原本停用,已重新打开: {same[0]['username']}")
else:
    sc.sb("competitors", method="POST", prefer="return=minimal",
          data=[{"username": username, "tracker": tracker, "active": True}])
    print(f"[{tracker}] 已加入: {username}")

now = sc.sb(f"competitors?select=username,active&tracker=eq.{tracker}&active=is.true")
print(f"[{tracker}] 现在追踪 {len(now)} 个: " + ", ".join(r["username"] for r in now))

"""Refresh clips.json with new highlight videos from official YouTube channels.

Runs in GitHub Actions on a schedule. It reads each channel's public RSS feed (no key needed),
keeps videos whose titles match a team or player the hub follows, and drops clips older than 21 days.
The site plays these clips inline with YouTube's official embed.
"""
import json, re, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

CHANNELS = {
    "NBA": "UCWJ2lWNubArHWmf3FIHbfcQ",
    "NFL": "UCDVYQ4Zhbm3S2dlz7P1GBDg",
}
# (channel, words in the title, hub ids to tag, needs "highlight" in the title)
RULES = [
    ("NBA", ["76ers", "sixers"], ["six"], True),
    ("NBA", ["maxey"], ["six", "maxey"], False),
    ("NBA", ["lebron"], ["six", "lebron"], False),
    ("NFL", ["steelers"], ["pit"], True),
    ("NFL", ["eagles"], ["barkley"], True),
    ("NFL", ["saquon", "barkley"], ["barkley"], False),
    ("NFL", ["cowboys"], ["pickens"], True),
    ("NFL", ["pickens"], ["pickens"], False),
]
KEEP_DAYS = 21
MAX_CLIPS = 40
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}


def fetch(channel_id):
    url = "https://www.youtube.com/feeds/videos.xml?channel_id=" + channel_id
    req = urllib.request.Request(url, headers={"User-Agent": "sports-hub-clips/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return ET.fromstring(r.read())


def main():
    try:
        with open("clips.json") as f:
            old = json.load(f).get("clips", [])
    except (OSError, ValueError):
        old = []
    clips = {c["yt"]: c for c in old if isinstance(c, dict) and re.fullmatch(r"[\w-]{11}", c.get("yt", ""))}
    for src, cid in CHANNELS.items():
        try:
            root = fetch(cid)
        except Exception as e:  # keep the clips we already had from this channel
            print(f"{src}: feed failed ({e})")
            continue
        for entry in root.findall("a:entry", NS):
            vid = (entry.findtext("yt:videoId", "", NS) or "").strip()
            title = (entry.findtext("a:title", "", NS) or "").strip()
            at = (entry.findtext("a:published", "", NS) or "").strip()
            if not re.fullmatch(r"[\w-]{11}", vid) or not title:
                continue
            low = title.lower()
            tags = []
            for ch, words, ids, needs_hl in RULES:
                if ch == src and any(re.search(r"\b" + re.escape(w) + r"\b", low) for w in words) and (not needs_hl or "highlight" in low):
                    tags += [i for i in ids if i not in tags]
            if tags:
                clips[vid] = {"yt": vid, "ttl": title, "src": src, "at": at, "w": tags}
        print(f"{src}: ok")
    cutoff = datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)

    def when(c):
        try:
            return datetime.fromisoformat(c["at"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            return datetime.min.replace(tzinfo=timezone.utc)

    keep = sorted((c for c in clips.values() if when(c) >= cutoff), key=lambda c: (when(c), c["yt"]), reverse=True)[:MAX_CLIPS]
    with open("clips.json", "w") as f:
        json.dump({"clips": keep}, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"{len(keep)} clips saved")


if __name__ == "__main__":
    main()

"""Turn a list of videos into a few readable Markdown files ("packs") of timestamped transcripts.

    python transcript_packs.py videos.txt                 # one link per line, optionally "link | title"
    python transcript_packs.py --playlist PLAYLIST_LINK   # every video of a YouTube playlist
    python transcript_packs.py videos.txt --dry-run       # what would be requested, no request made

Needs SUPADATA_API_KEY in the environment. Every answer is stored in <out>/cache, so no video is requested twice.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

CHARS_PER_TOKEN = 4  # rough average for English text
STOP_ERRORS = {"limit-exceeded", "unauthorized", "upgrade-required"}
YOUTUBE_ID = re.compile(r"(?:v=|youtu\.be/|/shorts/|/live/|/embed/)([\w-]{11})")


def read_list(text: str) -> list[dict]:
    """Links in order, each once. A line is `link` or `link | title`; empty lines and # comments are skipped."""
    videos: dict[str, dict] = {}
    for line in text.splitlines():
        url, _, title = (part.strip() for part in line.partition("|"))
        if url and not url.startswith("#"):
            videos.setdefault(video_key(url), {"url": url, "title": title or url})
    return list(videos.values())


def video_key(url: str) -> str:
    """The YouTube id, or a short hash of any other link: the name of the cache file."""
    found = YOUTUBE_ID.search(url)
    return found.group(1) if found else hashlib.sha256(url.encode()).hexdigest()[:16]


def clock(ms: float) -> str:
    s = int(ms // 1000)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def at(url: str, ms: float) -> str:
    """A link that opens the video at this moment (YouTube only)."""
    found = YOUTUBE_ID.search(url)
    return f"https://youtu.be/{found.group(1)}?t={int(ms // 1000)}" if found else url


def paragraphs(chunks: list[dict], seconds: int = 60) -> list[tuple[float, str]]:
    """Caption lines joined into paragraphs of about `seconds`, each with its start in milliseconds."""
    out: list[tuple[float, list[str]]] = []
    for c in chunks:
        if not out or c["offset"] - out[-1][0] >= seconds * 1000:
            out.append((c["offset"], []))
        out[-1][1].append(" ".join(c["text"].split()))
    return [(start, " ".join(words)) for start, words in out]


def render(video: dict, chunks: list[dict]) -> str:
    body = "\n\n".join(f"[{clock(start)}]({at(video['url'], start)}) {text}" for start, text in paragraphs(chunks))
    return f"## {video['title']}\n\n{video['url']}\n\n{body}\n"


def make_packs(texts: list[str], tokens: int) -> list[list[str]]:
    """Texts in order, as many per pack as fit. A text is never split: one above the limit is a pack of its own."""
    packs: list[list[str]] = []
    used = 0
    for text in texts:
        size = len(text)
        if not packs or used + size > tokens * CHARS_PER_TOKEN:
            packs.append([])
            used = 0
        packs[-1].append(text)
        used += size
    return packs


def make_client(key: str):
    from supadata import Supadata

    class Client(Supadata):
        """supadata 1.6.0 raises a TypeError on the `source` field the service now adds to a transcript: leave it out."""

        def _request(self, method, path, **kwargs):
            answer = super()._request(method, path, **kwargs)
            if path == "/transcript":
                answer.pop("source", None)
            return answer

    return Client(api_key=key)


def fetch(client, video: dict, cache: Path, lang: str) -> list[dict] | None:
    """The caption lines of one video, stored for the next run; None when the video has no captions."""
    from supadata.errors import SupadataError

    try:
        answer = client.transcript(url=video["url"], lang=lang, mode="native")  # existing captions only
    except SupadataError as e:
        if e.error != "transcript-unavailable":
            raise
        chunks = None
    else:
        chunks = [{"text": c.text, "offset": c.offset} for c in answer.content] or None
    cache.write_text(json.dumps({**video, "chunks": chunks}, ensure_ascii=False), encoding="utf-8")
    return chunks


def run(client, videos: list[dict], out: Path, *, tokens=20_000, limit=100, lang="en", pause=1.1, sleep=time.sleep) -> dict:
    """Request what is not in the cache (at most `limit` requests), then write the packs from everything that is."""
    from supadata.errors import SupadataError

    folder = out / "cache"
    folder.mkdir(parents=True, exist_ok=True)
    texts, count = [], {"requested": 0, "cached": 0, "no captions": 0, "failed": 0, "left": 0}
    stopped = False
    for video in videos:
        cache = folder / f"{video_key(video['url'])}.json"
        if cache.is_file():
            chunks = json.loads(cache.read_text(encoding="utf-8"))["chunks"]
            count["cached"] += 1
        elif stopped or count["requested"] >= limit:
            count["left"] += 1
            continue
        else:
            if count["requested"]:
                sleep(pause)
            count["requested"] += 1
            try:
                chunks = fetch(client, video, cache, lang)
            except SupadataError as e:
                print(f"{video['url']}: {e.error}", file=sys.stderr)
                stopped = e.error in STOP_ERRORS
                count["failed"] += 1
                continue
        if chunks:
            texts.append(render(video, chunks))
        else:
            count["no captions"] += 1
    packs = make_packs(texts, tokens)
    for old in out.glob("pack_*.md"):
        old.unlink()
    for i, pack in enumerate(packs, 1):
        (out / f"pack_{i:03d}.md").write_text(f"# Pack {i} of {len(packs)}\n\n" + "\n".join(pack), encoding="utf-8")
    return count | {"packs": len(packs)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("list", nargs="?", help="text file with one video link per line")
    ap.add_argument("--playlist", help="YouTube playlist link (one extra credit to list it)")
    ap.add_argument("--out", type=Path, default=Path("packs"))
    ap.add_argument("--pack-tokens", type=int, default=20_000, help="size of a pack, estimated at 4 characters a token")
    ap.add_argument("--max-requests", type=int, default=100, help="most transcript requests of this run")
    ap.add_argument("--lang", default="en")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    if bool(args.list) == bool(args.playlist):
        ap.error("give a list file or --playlist")
    if args.dry_run and args.playlist:
        ap.error("--dry-run works with a list file: listing a playlist is itself a request")
    videos = read_list(Path(args.list).read_text(encoding="utf-8")) if args.list else []
    if args.dry_run:
        new = [v for v in videos if not (args.out / "cache" / f"{video_key(v['url'])}.json").is_file()]
        print(f"{len(videos)} videos, {len(new)} not stored yet, {min(len(new), args.max_requests)} would be requested")
        return 0
    key = os.environ.get("SUPADATA_API_KEY")
    if not key:
        ap.error("set SUPADATA_API_KEY first")
    client = make_client(key)
    if args.playlist:
        ids = client.youtube.playlist.videos(id=args.playlist, limit=5000)
        videos = read_list("\n".join(f"https://www.youtube.com/watch?v={i}" for i in [*ids.video_ids, *ids.short_ids, *ids.live_ids]))
    print(run(client, videos, args.out, tokens=args.pack_tokens, limit=args.max_requests, lang=args.lang))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Play a song on YouTube: find the top video for the query and open its watch page,
which starts playing. Falls back to the search page if the lookup fails."""
import json
import re
from urllib.parse import quote_plus

import httpx

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                         "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
           "Accept-Language": "en-US,en;q=0.9"}
VIDEO = re.compile(r'"videoRenderer":\{"videoId":"([\w-]{11})"(.{0,1500}?)"title":\{"runs":\[\{"text":"((?:[^"\\]|\\.)*)"',
                   re.S)


def first_video(query):
    """Return (video_id, title) of the top non-ad search result, or None."""
    try:
        response = httpx.get("https://www.youtube.com/results?search_query=" + quote_plus(query),
                             headers=HEADERS, timeout=8, follow_redirects=True)
        response.raise_for_status()
    except httpx.HTTPError:
        return None
    match = VIDEO.search(response.text)
    if not match:
        return None
    try:
        title = json.loads('"' + match[3] + '"')
    except ValueError:
        title = match[3]
    return match[1], title


def play(query, service, opener):
    """service is "youtube" or "youtube music". opener opens a URL (default browser or Chrome)."""
    query = query.strip()
    found = first_video(query)
    music = service == "youtube music"
    if not found:
        opener(("https://music.youtube.com/search?q=" if music else
                "https://www.youtube.com/results?search_query=") + quote_plus(query))
        return "Search opened · Choose a video to play"
    video, title = found
    opener(("https://music.youtube.com/watch?v=" if music else "https://www.youtube.com/watch?v=") + video)
    return "Playing " + title[:90]

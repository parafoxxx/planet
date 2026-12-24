"""Use Spotify's bundled desktop controls. No shell or caller-selected switches."""
import json
import os
import re
import subprocess
import time
from urllib.parse import quote

from .targets import APPS


def command(cli, *args):
    return subprocess.run([str(cli), *args], capture_output=True, timeout=8,
                          creationflags=subprocess.CREATE_NO_WINDOW, check=True).stdout


def search(query):
    path = next((p for p in APPS["spotify"] if p.is_file()), None)
    encoded = quote(query.strip(), safe="")
    # The Windows URI handler can turn an encoded space into a literal '+'.
    if path and query.isalnum():
        try:
            os.startfile("spotify:search:" + encoded)
            return "opened"
        except OSError:
            pass
    os.startfile("https://open.spotify.com/search/" + encoded)
    return "opened"


def play(query):
    path = next((p for p in APPS["spotify"] if p.is_file()), None)
    query = query.strip()
    if path:
        cli = path.with_name("spotify_cli.exe")
        if cli.is_file() and not query.startswith("-"):
            for delay in (0, 1, 2, 3):
                time.sleep(delay)
                try:
                    if query.casefold() in ("resume", "music", "song", "any song", "कोई गाना"):
                        command(cli, "play")
                        return "Playback requested"
                    data = command(cli, "search", query, "--type", "track", "--limit", "1", "--format", "json")
                    track = json.loads(data)["tracks"][0]
                    if not re.fullmatch(r"spotify:track:[a-zA-Z0-9]{22}", track["uri"]):
                        break
                    command(cli, "play", track["uri"])
                    return "Requested " + track["name"] + " · " + ", ".join(track["artists"])
                except subprocess.CalledProcessError:
                    continue
                except (ValueError, KeyError, TypeError, IndexError, OSError, subprocess.TimeoutExpired):
                    break
    search(query)
    return "Search opened · Select a track in Spotify"

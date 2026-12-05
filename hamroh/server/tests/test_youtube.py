"""YouTube tahlilchisi (tarmoqsiz, namunaviy sahifalar bilan)."""
import json

from aqlon import youtube
from aqlon.agent.tools import TOOLS


def _page(data):
    return f"<html><script>var ytInitialData = {json.dumps(data)};</script></html>"


def test_parse_channels_and_videos():
    data = {"contents": [{"channelRenderer": {"channelId": "UC" + "a" * 22, "title": {"simpleText": "Ziyahonov"}}},
                         {"videoRenderer": {"videoId": "abcdefghijk", "title": {"runs": [{"text": "Yangi video"}]},
                                            "ownerText": {"runs": [{"text": "Ziyahonov"}]}}}]}
    html = _page(data)
    ch = youtube.parse_channels(html)
    assert ch[0]["id"] == "UC" + "a" * 22 and youtube._best(ch, "ziyaxonov")["nom"] == "Ziyahonov"
    v = youtube.parse_videos(html)
    assert v[0]["url"] == "https://www.youtube.com/watch?v=abcdefghijk" and v[0]["nom"] == "Yangi video"


def test_parse_rss():
    xml = """<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015">
      <entry><yt:videoId>AAAAAAAAAAA</yt:videoId><title>Oxirgi</title><published>2026-12-01T10:00:00+00:00</published></entry>
      <entry><yt:videoId>BBBBBBBBBBB</yt:videoId><title>Oldingi</title></entry></feed>"""
    r = youtube.parse_rss(xml)
    assert r[0]["id"] == "AAAAAAAAAAA" and r[0]["qachon"] == "2026-12-01 10:00" and len(r) == 2


def test_tool_registered():
    assert "youtube" in {t["name"] for t in TOOLS}

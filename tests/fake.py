"""Deezer falso y determinista para probar el motor sin red."""
import random
import re
import urllib.parse

from ghostplaylist.net import NetError

N_ARTISTS = 60


def _track(tid, aid, rnd, explicit=None, title=None):
    return {"id": tid, "type": "track", "readable": True,
            "title": title or "Cancion %d" % tid, "duration": rnd.randint(150, 300),
            "rank": rnd.randint(150_000, 990_000), "explicit_lyrics": explicit if explicit is not None else rnd.random() < 0.15,
            "preview": "https://cdn/p%d.mp3" % tid, "link": "https://www.deezer.com/track/%d" % tid,
            "artist": {"id": aid, "name": "Artista %d" % aid},
            "album": {"id": tid * 10, "title": "Album %d" % tid, "cover_medium": "https://cdn/c%d.jpg" % tid}}


class FakeFetcher:
    def __init__(self, fail_hosts=()):
        self.rnd = random.Random(1)
        self.requests = 0
        self.cache_hits = 0
        self.tracks = {}
        self.by_artist = {}
        tid = 1000
        for a in range(1, N_ARTISTS + 1):
            self.by_artist[a] = []
            for k in range(12):
                tid += 1
                title = None
                if k == 10:
                    title = "Cancion %d (Live)" % tid
                if k == 11:
                    title = "Cancion %d - Karaoke Version" % tid
                if k == 3:
                    title = "Jingle Bells %d" % tid
                t = _track(tid, a, self.rnd, title=title)
                t["bpm"] = self.rnd.choice([0, 70, 90, 100, 110, 120, 128, 140, 170])
                t["release_date"] = "%d-01-01" % self.rnd.randint(1975, 2025)
                self.tracks[tid] = t
                self.by_artist[a].append(t)

    def _related(self, a):
        # artistas "cercanos": vecinos en la numeración
        return [((a + d - 1) % N_ARTISTS) + 1 for d in (1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6, 7)]

    def get_json(self, url, params=None, ttl=None, retries=3):
        self.requests += 1
        if params:
            url += "?" + urllib.parse.urlencode(params)
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        lim = int(q.get("limit", 25))
        m = re.match(r"/track/(\d+)$", u.path)
        if m:
            t = self.tracks.get(int(m.group(1)))
            if not t:
                return {"error": {"code": 800, "message": "no data"}}
            return dict(t)
        m = re.match(r"/album/(\d+)$", u.path)
        if m:
            tid = int(m.group(1)) // 10
            a = self.tracks[tid]["artist"]["id"] if tid in self.tracks else 0
            # artistas 1-20: Pop; 21-40: Rap; resto: Jazz
            g = "Pop" if a <= 20 else ("Rap/Hip Hop" if a <= 40 else "Jazz")
            return {"id": int(m.group(1)), "genres": {"data": [{"id": 1, "name": g}]}}
        m = re.match(r"/artist/(\d+)/(top|radio|related)$", u.path)
        if m:
            a, kind = int(m.group(1)), m.group(2)
            if kind == "top":
                return {"data": [{k: v for k, v in t.items() if k not in ("bpm", "release_date")} for t in self.by_artist[a][:lim]]}
            if kind == "related":
                return {"data": [{"id": r, "name": "Artista %d" % r, "nb_fan": 1000} for r in self._related(a)][:lim]}
            out = []
            for r in self._related(a)[:8]:
                out += self.by_artist[r][:5]
            return {"data": [{k: v for k, v in t.items() if k not in ("bpm", "release_date")} for t in out[:lim]]}
        if u.path == "/search/track":
            s = q.get("q", "")
            ma = re.search(r'artist:"([^"]+)"\s+track:"([^"]+)"', s)
            res = []
            for t in self.tracks.values():
                if ma:
                    if t["artist"]["name"].lower() == ma.group(1).lower() and t["title"].lower() == ma.group(2).lower():
                        res.append(t)
                elif s.lower() in ("%s %s" % (t["artist"]["name"], t["title"])).lower():
                    res.append(t)
            return {"data": res[:lim]}
        raise NetError("ruta falsa " + u.path)

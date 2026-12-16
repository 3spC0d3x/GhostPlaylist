import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ghostplaylist.contexts import interpret  # noqa: E402
from ghostplaylist.deezer import Deezer, split_query  # noqa: E402
from ghostplaylist.engine import Engine, Request, song_key, _spread_artists, Cand  # noqa: E402
from ghostplaylist.deezer import Track  # noqa: E402
from ghostplaylist import export as ex  # noqa: E402
from ghostplaylist.links import parse_spotify_page  # noqa: E402
from tests.fake import FakeFetcher  # noqa: E402

SEEDS = ["Artista 10 - Cancion 1109", "Artista 11 - Cancion 1121", "Artista 12 - Cancion 1133",
         "Artista 13 - Cancion 1145", "Artista 14 - Cancion 1157"]


def _read(paths, ext):
    with open([p for p in paths if p.endswith(ext)][0], encoding="utf-8") as f:
        return f.read()


def engine():
    return Engine(Deezer(FakeFetcher()))


class EngineTests(unittest.TestCase):
    def gen(self, **kw):
        kw.setdefault("seeds", SEEDS)
        kw.setdefault("random_seed", 1)
        return engine().generate(Request(**kw))

    def test_count_and_seeds_included(self):
        pl = self.gen(count=30, brief="bar de tapas")
        self.assertEqual(len(pl["tracks"]), 30)
        self.assertEqual(sum(1 for t in pl["tracks"] if t["is_seed"]), 5)
        self.assertEqual(pl["profile"]["key"], "bar")
        self.assertTrue(pl["tracks"][0]["is_seed"])  # abre con una semilla

    def test_no_duplicates_no_explicit_no_junk(self):
        pl = self.gen(count=40)
        keys = [song_key(Track(**{k: v for k, v in t.items() if k in Track.__dataclass_fields__})) for t in pl["tracks"]]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertFalse(any(t["explicit"] for t in pl["tracks"] if not t["is_seed"]))
        self.assertFalse(any("karaoke" in t["title"].lower() or "(live)" in t["title"].lower() for t in pl["tracks"]))

    def test_explicit_allowed(self):
        pl = self.gen(count=40, explicit=True, random_seed=3)
        self.assertTrue(pl["profile"]["explicit_ok"])

    def test_cap_per_artist(self):
        pl = self.gen(count=30, max_per_artist=1)
        seed_artists = {s["artist_id"] for s in pl["seeds"]}
        counts = {}
        for t in pl["tracks"]:
            counts[t["artist_id"]] = counts.get(t["artist_id"], 0) + 1
        relaxed = any("Faltaban artistas" in w for w in pl["warnings"])
        for a, n in counts.items():
            self.assertLessEqual(n, (2 if a in seed_artists else 1) + (2 if relaxed else 0), a)
        # con cap 2 el grafo falso tiene artistas de sobra: no debe relajar
        pl = self.gen(count=30, max_per_artist=2)
        self.assertFalse(any("Faltaban artistas" in w for w in pl["warnings"]))

    def test_no_adjacent_same_artist(self):
        pl = self.gen(count=40)
        ids = [t["artist_id"] for t in pl["tracks"]]
        adj = sum(1 for a, b in zip(ids, ids[1:]) if a == b)
        self.assertEqual(adj, 0)

    def test_minutes_mode(self):
        pl = self.gen(minutes=60, include_seeds=False)
        self.assertGreaterEqual(pl["stats"]["duration"], 60 * 60)
        self.assertLess(pl["stats"]["duration"], 60 * 60 + 400)
        self.assertFalse(any(t["is_seed"] for t in pl["tracks"]))

    def test_brief_count_used(self):
        pl = self.gen(brief="gimnasio, 25 canciones")
        self.assertEqual(len(pl["tracks"]), 25)
        self.assertEqual(pl["profile"]["flow"], "subida")

    def test_subida_is_ascending(self):
        pl = self.gen(count=30, flow="subida", include_seeds=False)
        b = [t["bpm_used"] for t in pl["tracks"] if t["bpm_used"]]
        ups = sum(1 for x, y in zip(b, b[1:]) if y >= x - 8)
        self.assertGreater(ups / max(1, len(b) - 1), 0.8)

    def test_exclude_artist(self):
        pl = self.gen(count=30, exclude_artists=["Artista 15", "Artista 9"])
        self.assertFalse(any(t["artist"] in ("Artista 15", "Artista 9") for t in pl["tracks"]))

    def test_same_random_seed_is_reproducible(self):
        a = self.gen(count=20, random_seed=42)
        b = self.gen(count=20, random_seed=42)
        self.assertEqual([t["id"] for t in a["tracks"]], [t["id"] for t in b["tracks"]])

    def test_unknown_seeds(self):
        with self.assertRaises(ValueError):
            engine().generate(Request(seeds=["Nadie - Nada que exista"]))

    def test_partial_unknown_seed_warns(self):
        pl = self.gen(seeds=SEEDS[:2] + ["Nadie - Nada"], count=15)
        self.assertTrue(any("No encontrada" in w for w in pl["warnings"]))

    def test_deezer_link_seed(self):
        pl = self.gen(seeds=["https://www.deezer.com/es/track/1109"], count=10)
        self.assertEqual(pl["seeds"][0]["id"], 1109)

    def test_no_christmas_unless_asked(self):
        pl = self.gen(count=40)
        self.assertFalse(any("Jingle" in t["title"] for t in pl["tracks"] + pl["alternates"]))
        pl = self.gen(count=40, brief="cena de Navidad en familia")
        self.assertTrue(pl["profile"]["seasonal"])
        self.assertTrue(any("Jingle" in t["title"] for t in pl["tracks"]))

    def test_hard_tempo_filter(self):
        pl = self.gen(count=25, profile="relax", include_seeds=False)
        lo, hi = pl["profile"]["bpm"]
        for t in pl["tracks"]:
            if t["bpm_used"]:
                self.assertTrue(lo - 12 <= t["bpm_used"] <= hi + 12, t)

    def test_genre_coherence(self):
        # semillas Pop (artistas 10-14): los vecinos Rap (21+) deben quedar fuera o al final
        pl = self.gen(count=20, include_seeds=False)
        rap = [t for t in pl["tracks"] if t["artist_id"] > 20]
        self.assertLessEqual(len(rap), 2)

    def test_folder_name_without_client(self):
        pl = engine().generate(Request(seeds=SEEDS, count=10, profile="gimnasio", random_seed=1))
        with tempfile.TemporaryDirectory() as d:
            folder = os.path.basename(os.path.dirname(ex.export(pl, d, ["txt"])[0]))
            self.assertTrue(folder.endswith("-Gimnasio-entrenar"), folder)

    def test_alternates_disjoint(self):
        pl = self.gen(count=20)
        ids = {t["id"] for t in pl["tracks"]}
        self.assertTrue(pl["alternates"])
        self.assertFalse(ids & {t["id"] for t in pl["alternates"]})


class ContextTests(unittest.TestCase):
    def test_interpret(self):
        b = interpret("altavoz para un bar de tapas, tranquilo, sin tacos, 2 horas")
        self.assertEqual(b.profile.key, "bar")
        self.assertEqual(b.minutes, 120)
        self.assertFalse(b.profile.explicit_ok)
        self.assertLess(b.profile.bpm[0], 92)
        b = interpret("fiesta ochentera, 50 canciones")
        self.assertEqual((b.profile.key, b.count, b.profile.era), ("fiesta", 50, (1980, 1989)))
        b = interpret("hora y media de música para cena", None)
        self.assertEqual(b.profile.key, "restaurante")
        b = interpret("algo", "relax")
        self.assertEqual(b.profile.key, "relax")

    def test_split(self):
        self.assertEqual(split_query("Queen - Bohemian Rhapsody"), ("Queen", "Bohemian Rhapsody"))
        self.assertIsNone(split_query("despechá"))


class MiscTests(unittest.TestCase):
    def test_spotify_page(self):
        page = '<meta property="og:title" content="Bohemian Rhapsody"><meta property="og:description" content="Queen · A Night At The Opera · Song · 1975">'
        self.assertEqual(parse_spotify_page(page), "Queen - Bohemian Rhapsody")
        page = "<title>DESPECH&#193; - canción y letra de ROSALÍA | Spotify</title>"
        self.assertEqual(parse_spotify_page(page), "ROSALÍA - DESPECHÁ")

    def test_spread(self):
        mk = lambda i, a: Cand(Track(i, "t%d" % i, "A%d" % a, a))
        seq = _spread_artists([mk(1, 1), mk(2, 1), mk(3, 2), mk(4, 3)])
        ids = [c.track.artist_id for c in seq]
        self.assertTrue(all(x != y for x, y in zip(ids, ids[1:])))

    def test_export_all(self):
        pl = engine().generate(Request(seeds=SEEDS, count=12, client="Bar <Paco>", random_seed=1))
        with tempfile.TemporaryDirectory() as d:
            paths = ex.export(pl, d)
            self.assertEqual(len(paths), 5)
            html = _read(paths, ".html")
            self.assertNotIn("<Paco>", html)
            txt = _read(paths, ".txt")
            self.assertEqual(len(txt.strip().splitlines()), 12)
            csvt = _read(paths, ".csv")
            self.assertIn("Artista;Título", csvt)


if __name__ == "__main__":
    unittest.main()

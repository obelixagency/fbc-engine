from fbc.reels_cleanup import pick


def test_keeps_most_viewed_then_most_engaged_then_oldest():
    c = [{"id": "a", "views": 3, "engagement": 1, "created": "2026-12-03T21:00"},
         {"id": "b", "views": 6, "engagement": 0, "created": "2026-12-03T20:20"},
         {"id": "c", "views": 6, "engagement": 2, "created": "2026-12-03T22:00"},
         {"id": "d", "views": 6, "engagement": 2, "created": "2026-12-03T19:00"}]
    keep, drop = pick(c)
    assert keep["id"] == "d" and sorted(x["id"] for x in drop) == ["a", "b", "c"]
    assert pick([]) == (None, [])

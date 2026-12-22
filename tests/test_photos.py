import photos


def page(title, lic="CC BY-SA 4.0", mime="image/jpeg", width=1600, desc="", cats="", restrictions=""):
    return {"title": title, "index": 1, "imageinfo": [{"thumburl": "https://upload.wikimedia.org/x.jpg",
            "descriptionurl": "https://commons.wikimedia.org/wiki/" + title, "mime": mime, "width": width,
            "extmetadata": {"LicenseShortName": {"value": lic}, "Artist": {"value": "<b>Jane</b> Doe"},
                            "ImageDescription": {"value": desc}, "Categories": {"value": cats},
                            "Restrictions": {"value": restrictions}}}]}


def data(*pages):
    return {"query": {"pages": {str(i): p for i, p in enumerate(pages)}}}


def test_query_must_be_named_in_article():
    art = "Boston Dynamics showed the new Atlas robot walking."
    assert photos.query_in_text("Boston Dynamics Atlas", art)
    assert not photos.query_in_text("Tesla Optimus", art)


def test_only_free_licensed_matching_photos_are_kept():
    ok = page("File:Boston Dynamics Atlas robot.jpg")
    nonfree = page("File:Boston Dynamics Atlas robot 2.jpg", lic="All rights reserved")
    logo = page("File:Boston Dynamics logo.png", mime="image/png")
    shot = page("File:Atlas screenshot.jpg")
    wrong = page("File:Unrelated sunset.jpg")
    crash = page("File:Boston Dynamics Atlas robot crash.jpg")
    small = page("File:Boston Dynamics Atlas robot small.jpg", width=300)
    got = photos.parse_commons(data(ok, nonfree, logo, shot, wrong, crash, small), "Boston Dynamics Atlas", 5)
    assert [g["license"] for g in got] == ["CC BY-SA 4.0"] and got[0]["artist"] == "Jane Doe"


def test_find_images_skips_queries_not_in_article_and_respects_switch(monkeypatch):
    seen = []
    monkeypatch.setattr(photos, "commons_search", lambda qs: seen.append(qs) or [{"url": "u"}])
    pick = {"image_queries": ["Atlas robot", "Tesla Optimus", 5]}
    assert photos.find_images(pick, "The Atlas robot is new.") == [{"url": "u"}]
    assert seen == [["Atlas robot"]]
    monkeypatch.setenv("PHOTOS", "off")
    assert photos.find_images(pick, "The Atlas robot is new.") == []


def test_caption_credits_and_labels_photos_as_illustrative():
    cap = photos.caption([{"url": "u", "page": "https://commons.wikimedia.org/wiki/F", "artist": "A<b>", "license": "CC0"}])
    assert "Illustrative" in cap and "not from the article" in cap and "A&lt;b&gt;" in cap


class Reply:
    def __init__(self, status, body):
        self.status_code, self.body = status, body

    def json(self):
        return self.body

    def raise_for_status(self):
        pass


def test_busy_commons_search_is_retried_then_given_up(monkeypatch):
    busy = Reply(200, {"error": {"code": "cirrussearch-too-busy-error"}})
    good = Reply(200, data(page("File:Atlas robot.jpg")))
    waits, replies = [], [busy, Reply(429, {}), good]
    monkeypatch.setattr(photos.time, "sleep", waits.append)
    monkeypatch.setattr(photos.requests, "get", lambda *a, **k: replies.pop(0))
    assert len(photos.commons_search(["Atlas robot"])) == 1 and waits == [5, 10]
    replies[:] = [busy] * 3
    assert photos.commons_search(["Atlas robot"]) == [] and not replies

from types import SimpleNamespace as NS

import transcript_packs as tp
from supadata.errors import SupadataError

A, B, C = (f"https://www.youtube.com/watch?v={x * 11}" for x in "abc")


class Fake:
    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def transcript(self, url, lang, mode):
        assert mode == "native"  # never the paid transcription
        self.asked.append(url)
        answer = self.answers[url]
        if isinstance(answer, str):
            raise SupadataError(error=answer, message="", details="")
        return NS(content=[NS(text=t, offset=o) for o, t in answer])


def go(client, tmp_path, urls, **kw):
    return tp.run(client, tp.read_list("\n".join(urls)), tmp_path, sleep=lambda s: None, **kw)


def test_list_skips_comments_and_repeats():
    got = tp.read_list(f"# talks\n{A} | First\n\nhttps://youtu.be/{'a' * 11}\n{B}\n")
    assert [(v["url"], v["title"]) for v in got] == [(A, "First"), (B, B)]


def test_paragraphs_and_clock_links():
    text = tp.render({"url": A, "title": "T"}, [{"text": "one\ntwo", "offset": 0}, {"text": "three", "offset": 30_000},
                                                 {"text": "four", "offset": 3_661_000}])
    assert "[0:00](https://youtu.be/aaaaaaaaaaa?t=0) one two three" in text
    assert "[1:01:01](https://youtu.be/aaaaaaaaaaa?t=3661) four" in text


def test_packs_keep_order_and_never_split_a_text():
    assert tp.make_packs(["a" * 30, "b" * 30, "c" * 100, "d"], tokens=15) == [["a" * 30, "b" * 30], ["c" * 100], ["d"]]


def test_second_run_makes_no_request(tmp_path):
    client = Fake({A: [(0, "hello")], B: "transcript-unavailable"})
    assert go(client, tmp_path, [A, B])["requested"] == 2
    again = go(client, tmp_path, [A, B])
    assert (again["requested"], again["cached"], again["no captions"], again["packs"]) == (0, 2, 1, 1)
    assert len(client.asked) == 2 and "hello" in (tmp_path / "pack_001.md").read_text(encoding="utf-8")


def test_request_limit(tmp_path):
    client = Fake({A: [(0, "x")], B: [(0, "y")], C: [(0, "z")]})
    got = go(client, tmp_path, [A, B, C], limit=2)
    assert (got["requested"], got["left"]) == (2, 1)


def test_used_up_credits_stop_the_run_and_other_errors_do_not(tmp_path):
    client = Fake({A: "not-found", B: "limit-exceeded", C: [(0, "z")]})
    got = go(client, tmp_path, [A, B, C])
    assert client.asked == [A, B] and (got["failed"], got["left"]) == (2, 1)
    assert not list((tmp_path / "cache").glob("*.json"))  # a failed video is asked again next time


def test_client_accepts_the_source_field():
    client = tp.make_client("key")
    answer = {"lang": "en", "availableLangs": ["en"], "content": [{"text": "hi", "offset": 5, "duration": 1, "lang": "en"}],
              "source": "native"}
    client.session.request = lambda *a, **k: NS(status_code=200, raise_for_status=lambda: None, json=lambda: answer)
    assert client.transcript(url=A, mode="native").content[0].text == "hi"

"""throway/helptext.py (1.99.20) — einfache Saetze fuer Menschen, Agenten bleiben unberuehrt."""
import pytest
from conftest import Server

import store
from throway import contract, helptext

AGENT = {"User-Agent": "curl/8"}
NAV = {"User-Agent": "Mozilla/5.0 (Macintosh) Chrome/130", "Accept": "text/html"}


@pytest.fixture(scope="module")
def srv(tmp_path_factory):
    s = Server(tmp_path_factory.mktemp("help"))
    yield s
    s.stop()


def test_every_topic_has_plain_words():
    assert set(helptext.PLAIN) == set(store.HELP_ORDER) == set(store.HELP)
    for key in helptext.PLAIN:
        for line in helptext.plain(key, contract.limits()):
            assert line.endswith(".") and len(line) < 190 and "{" not in line, (key, line)
            assert not any(w in line for w in ("POST", "GET ", "TTL", "ttl=", "token", "dir ")), (key, line)


def test_people_read_sentences_and_agents_the_contract(srv):
    for key in store.HELP_ORDER:
        page = srv.get(f"/help/{key}", headers=NAV)[2].decode()
        assert "<ul class=plain><li>" in page and page.index("class=plain") < page.index("<pre>"), key
        text = srv.get(f"/help/{key}", headers=AGENT)[2].decode()
        assert "class=plain" not in text and text.split() == store._render_help_body(key).split(), key

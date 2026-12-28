import io

import pytest
from test_media import wait

from backend import links


@pytest.mark.parametrize(
    "url",
    [
        "file:///c:/video",
        "http://example.org/v",
        "https://user:pass@example.org/file",
        "https://abc/v?auth=a",
        "https://x:123/v",
    ],
)
def test_reject(url):
    with pytest.raises(ValueError):
        links.parse(url)


def test_internal(monkeypatch):
    monkeypatch.setattr(
        links.socket,
        "getaddrinfo",
        lambda *a, **kw: [(0, 0, 0, 0, (ip, 443)) for ip in ("8.8.8.8", "127.0.0.1")],
    )
    with pytest.raises(ValueError):
        links.address("example.org")


def test_download(client, source, monkeypatch):
    class Fixture(io.BytesIO):
        status = 302

        def request(self, *a, **kw):
            pass

        def getresponse(self):
            return self

        def getheader(self, name, default):
            return "video/mp4" if name == "Content-Type" else str(len(source))

    monkeypatch.setattr(links, "Pinned", lambda *a, **kw: Fixture(source))

    def run():
        r = client.post("/api/v1/imports", json=dict(rights=True, url="https://example.org/test.mp4"))
        return wait(client, r.json()["id"])

    assert run()["state"] == "FAILED"
    Fixture.status = 200
    j = run()
    assert j["state"] == "COMPLETED" and not j["payload"]
    assert client.get("/api/v1/projects/" + j["project"] + "/source").content == source

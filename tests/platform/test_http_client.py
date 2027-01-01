"""Time limits, and which requests to outside services are tried again."""

import io
import urllib.error
import urllib.request

import pytest
from app.other_sites import http_client


def _failing(monkeypatch, error):
    calls = []

    def urlopen(request, timeout):
        calls.append(timeout)
        if len(calls) == 1:
            raise error
        return io.BytesIO(b"ok")

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(http_client.time, "sleep", lambda _: None)
    return calls


def _http_error(status):
    return urllib.error.HTTPError("https://service.example", status, "no", {}, io.BytesIO(b""))


@pytest.mark.parametrize("error", [urllib.error.URLError("refused"), ConnectionResetError(), _http_error(503)])
def test_a_read_is_tried_again_after_a_passing_failure(monkeypatch, error):
    calls = _failing(monkeypatch, error)
    assert http_client.vendor_urlopen(http_client.GITHUB, "https://service.example").read() == b"ok"
    assert calls == [6, 6]


@pytest.mark.parametrize("error", [_http_error(401), urllib.error.URLError(TimeoutError()), TimeoutError()])
def test_a_refusal_or_a_timeout_is_not_tried_again(monkeypatch, error):
    calls = _failing(monkeypatch, error)
    with pytest.raises(type(error)):
        http_client.vendor_urlopen(http_client.GITHUB, "https://service.example")
    assert len(calls) == 1


def test_a_post_is_sent_once(monkeypatch):
    calls = _failing(monkeypatch, urllib.error.URLError("refused"))
    request = urllib.request.Request("https://service.example", data=b"{}", method="POST")
    with pytest.raises(urllib.error.URLError):
        http_client.vendor_urlopen(http_client.MICROSOFT, request)
    assert calls == [http_client.MICROSOFT.timeout]


def test_a_configured_address_is_checked_on_every_attempt(monkeypatch):
    calls = []

    def ssrf_safe_urlopen(request, *, timeout, max_redirects):
        calls.append((timeout, max_redirects))
        raise urllib.error.URLError("refused")

    monkeypatch.setattr("app.other_sites.external_search.ssrf_safe_urlopen", ssrf_safe_urlopen)
    monkeypatch.setattr(http_client.time, "sleep", lambda _: None)
    with pytest.raises(urllib.error.URLError):
        http_client.public_urlopen(http_client.CODE_SOURCE, urllib.request.Request("https://city.example"), max_redirects=3)
    assert calls == [(10, 3), (10, 3)]

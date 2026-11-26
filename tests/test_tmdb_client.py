from typing import Any

import pytest
import requests
from requests.adapters import HTTPAdapter

from tmdb_client import BASE_URL, TMDBClient


class FakeResponse:
    """Respuesta falsa de requests: devuelve un JSON preparado o lanza un error."""

    def __init__(self, payload: dict[str, Any], error: Exception | None = None) -> None:
        self.payload = payload
        self.error = error

    def json(self) -> dict[str, Any]:
        return self.payload

    def raise_for_status(self) -> None:
        if self.error is not None:
            raise self.error


class FakeSession:
    """Sesión falsa que guarda cada llamada a get y devuelve una respuesta preparada."""

    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    def get(self, url: str, params: dict[str, Any], timeout: int) -> FakeResponse:
        self.calls.append({"url": url, "params": params, "timeout": timeout})
        return self.response


@pytest.fixture
def session() -> FakeSession:
    """Sesión falsa que por defecto responde con una lista de resultados vacía."""
    return FakeSession(FakeResponse({"results": []}))


@pytest.fixture
def client(session: FakeSession, monkeypatch: pytest.MonkeyPatch) -> TMDBClient:
    """TMDBClient que usa la sesión falsa del fixture session en vez de la real."""
    client = TMDBClient("fake-token")
    monkeypatch.setattr(client, "session", session)
    return client


def test_tmdb_client_sets_auth_header() -> None:
    client = TMDBClient("fake-token")

    assert client.session.headers["Authorization"] == "Bearer fake-token"


def test_tmdb_client_configures_retries() -> None:
    client = TMDBClient("fake-token")

    adapter = client.session.get_adapter(BASE_URL)

    assert isinstance(adapter, HTTPAdapter)
    retry = adapter.max_retries
    assert retry.total == 3
    assert retry.status_forcelist == {429, 500, 502, 503, 504}
    assert retry.backoff_factor == 1
    assert retry.raise_on_status is False
    assert retry.respect_retry_after_header is True


@pytest.mark.parametrize(
    "year, expected_params",
    [
        pytest.param(
            "2021",
            {"query": "Oslo", "primary_release_year": "2021", "language": "en-US"},
            id="with_year",
        ),
        pytest.param(
            None,
            {"query": "Oslo", "primary_release_year": None, "language": "en-US"},
            id="without_year",
        ),
    ],
)
def test_search_movies_sends_request(
    client: TMDBClient,
    session: FakeSession,
    year: str | None,
    expected_params: dict[str, Any],
) -> None:
    client.search_movies("Oslo", year)

    assert session.calls == [
        {
            "url": "https://api.themoviedb.org/3/search/movie",
            "params": expected_params,
            "timeout": 10,
        }
    ]


def test_search_movies_returns_results(
    client: TMDBClient, session: FakeSession
) -> None:
    session.response = FakeResponse({"results": [{"id": 1, "title": "Oslo"}]})

    result = client.search_movies("Oslo", "2021")

    assert result == [{"id": 1, "title": "Oslo"}]


def test_search_movies_raises_on_http_error(
    client: TMDBClient, session: FakeSession
) -> None:
    session.response = FakeResponse({}, error=requests.HTTPError("401"))

    with pytest.raises(requests.HTTPError):
        client.search_movies("Oslo", "2021")

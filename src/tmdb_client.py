"""Cliente de la API de TMDB (búsqueda de películas)."""

from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

BASE_URL = "https://api.themoviedb.org/3"
TIMEOUT = 10
LANGUAGE = "en-US"
APPEND_TO_RESPONSE = "credits,keywords,watch/providers"
MAX_RETRIES = 3
BACKOFF_FACTOR = 1
RETRY_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


class TMDBClient:
    """Cliente de la API de TMDB con una sesión HTTP autenticada."""

    def __init__(self, token: str) -> None:
        """Crea la sesión HTTP autenticada y con reintentos ante errores temporales."""
        retry = Retry(
            total=MAX_RETRIES,
            status_forcelist=RETRY_STATUS_CODES,
            backoff_factor=BACKOFF_FACTOR,
            raise_on_status=False,
        )
        self.session = requests.Session()
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        self.session.mount("https://", HTTPAdapter(max_retries=retry))

    def search_movies(self, title: str, year: str | None) -> list[dict[str, Any]]:
        """Busca películas en TMDB por título y, si se indica, por año.

        Solo devuelve la primera página de resultados (hasta 20), que suele
        bastar para encontrar la película buscada. Los textos de los
        resultados, como title y overview, llegan en inglés (LANGUAGE);
        original_title sigue en el idioma original de la película. Los
        errores temporales (429 y 5xx) y los fallos de conexión se
        reintentan hasta MAX_RETRIES veces, con una espera creciente entre
        intentos que respeta la cabecera Retry-After si TMDB la envía.

        Args:
            title: Título que se busca.
            year: Año de estreno, o None para buscar sin filtrar por año.

        Returns:
            Lista de resultados de TMDB, cada uno como diccionario con
            campos como id, title, original_title, release_date y
            vote_count. Vacía si no hay resultados.

        Raises:
            requests.HTTPError: Si TMDB responde con un código de error
                que no se reintenta, por ejemplo 401 si el token no es
                válido, o si un error temporal persiste tras los
                reintentos.
            requests.RequestException: Si falla la conexión o se supera
                el tiempo de espera de TIMEOUT segundos en todos los
                intentos.
        """
        response = self.session.get(
            f"{BASE_URL}/search/movie",
            params={"query": title, "primary_release_year": year, "language": LANGUAGE},
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        results: list[dict[str, Any]] = response.json()["results"]
        return results

    def get_movie_details(self, tmdb_id: int) -> dict[str, Any] | None:
        """Descarga los detalles de una película de TMDB.

        En una sola petición trae, además de los detalles, los créditos
        (credits), las palabras clave (keywords) y los proveedores de todos
        los países (watch/providers), y devuelve el JSON completo sin
        transformarlo. Los textos, como title y overview, llegan en inglés
        (LANGUAGE). Si la película no existe en TMDB (404), devuelve None
        en lugar de lanzar un error, porque es un caso esperado: por
        ejemplo, un tmdb_id mal escrito en el archivo manual. Los errores
        temporales se reintentan como en search_movies.

        Args:
            tmdb_id: Identificador de la película en TMDB.

        Returns:
            Respuesta de TMDB como diccionario, con los campos de la
            película (id, imdb_id, title, runtime, genres...) y las claves
            credits, keywords y watch/providers. None si la película no
            existe.

        Raises:
            requests.HTTPError: Si TMDB responde con un código de error
                distinto de 404 que no se reintenta, por ejemplo 401 si el
                token no es válido, o si un error temporal persiste tras
                los reintentos.
            requests.RequestException: Si falla la conexión o se supera
                el tiempo de espera de TIMEOUT segundos en todos los
                intentos.
        """
        response = self.session.get(
            f"{BASE_URL}/movie/{tmdb_id}",
            params={"append_to_response": APPEND_TO_RESPONSE, "language": LANGUAGE},
            timeout=TIMEOUT,
        )
        if response.status_code == 404:
            return None
        response.raise_for_status()
        movie_details: dict[str, Any] = response.json()
        return movie_details

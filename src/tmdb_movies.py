"""Descarga de los detalles de las películas y guardado en raw_tmdb_movies."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg.rows import TupleRow, class_row
from psycopg.types.json import Jsonb

GET_PENDING_MOVIES = """
    SELECT DISTINCT ON (m.tmdb_id)
        m.tmdb_id, m.letterboxd_uri
    FROM tmdb_matches AS m
    WHERE m.match_status IN ('matched', 'manual')
    AND NOT EXISTS (
        SELECT 1 FROM raw_tmdb_movies AS r
        WHERE r.tmdb_id = m.tmdb_id
    )
    ORDER BY m.tmdb_id, m.letterboxd_uri
"""
UPSERT_RAW_TMDB_MOVIES = """
    INSERT INTO raw_tmdb_movies (
        tmdb_id,
        response
    )
    VALUES (
        %(tmdb_id)s,
        %(response)s
    )
    ON CONFLICT (tmdb_id) DO UPDATE
    SET response = EXCLUDED.response,
        fetched_at = now()
"""


@dataclass(frozen=True)
class PendingMovie:
    """Película emparejada con TMDB cuyos detalles aún no están en raw_tmdb_movies."""

    tmdb_id: int
    letterboxd_uri: str


def get_pending_movies(conn: psycopg.Connection[TupleRow]) -> list[PendingMovie]:
    """Obtiene las películas pendientes de descargar sus detalles de TMDB.

    Una película está pendiente si su emparejamiento en tmdb_matches es
    matched o manual y su tmdb_id aún no aparece en raw_tmdb_movies. Las
    ambiguous no se descargan hasta revisarlas, porque su tmdb_id es solo
    una propuesta: al pasarlas a manual, se descargan en la siguiente
    ejecución. Las not_found no tienen tmdb_id. Si varias películas de la
    watchlist comparten tmdb_id, se devuelve una sola vez, junto al primero
    de sus letterboxd_uri por orden alfabético, para no descargarla dos
    veces.

    Args:
        conn: Conexión abierta a PostgreSQL, normalmente obtenida con
            open_connection.

    Returns:
        Lista de PendingMovie ordenada por tmdb_id. Vacía si no queda
        ninguna película pendiente.

    Raises:
        psycopg.Error: Si falla la consulta.
    """
    with conn.cursor(row_factory=class_row(PendingMovie)) as cur:
        result = cur.execute(GET_PENDING_MOVIES).fetchall()
    return result


def save_movie_details(
    conn: psycopg.Connection[TupleRow],
    tmdb_id: int,
    movie_details: Mapping[str, Any],
) -> None:
    """Guarda en raw_tmdb_movies los detalles de una película descargados de TMDB.

    Guarda la respuesta entera, sin transformarla, en la columna response
    (JSONB); separarla en tablas es trabajo de dbt. Si el tmdb_id ya existe
    en la tabla, sustituye su response por la nueva y actualiza
    fetched_at, de modo que también sirve para refrescar los datos. No
    hace commit: confirmar la transacción es responsabilidad de quien
    llama a la función.

    Args:
        conn: Conexión abierta a PostgreSQL, normalmente obtenida con
            open_connection.
        tmdb_id: Identificador de la película en TMDB, clave de
            raw_tmdb_movies.
        movie_details: Respuesta de TMDB, normalmente devuelta por
            TMDBClient.get_movie_details.

    Raises:
        psycopg.Error: Si falla la inserción o la actualización.
    """
    parameters = {"tmdb_id": tmdb_id, "response": Jsonb(movie_details)}
    conn.execute(UPSERT_RAW_TMDB_MOVIES, parameters)

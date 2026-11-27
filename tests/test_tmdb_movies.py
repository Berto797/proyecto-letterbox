from db import open_connection
from db_helpers import (
    OLDER_LOAD,
    SELECT_MOVIE_DETAILS,
    insert_match,
    insert_movie_details,
)
from matching import MatchStatus
from tmdb_movies import PendingMovie, get_pending_movies, save_movie_details

GET_OUT_DETAILS = {
    "id": 419430,
    "title": "Get Out",
    "credits": {"cast": [{"name": "Daniel Kaluuya", "order": 0}]},
}


def test_get_pending_movies_empty(clean_db: None) -> None:
    with open_connection() as conn:
        result = get_pending_movies(conn)

    assert result == []


def test_get_pending_movies_returns_matched_and_manual(clean_db: None) -> None:
    with open_connection() as conn:
        insert_match(conn, "https://boxd.it/aaa", 500, MatchStatus.MATCHED)
        insert_match(conn, "https://boxd.it/bbb", 100, MatchStatus.MANUAL)
        insert_match(conn, "https://boxd.it/ccc", 300, MatchStatus.AMBIGUOUS)
        insert_match(conn, "https://boxd.it/ddd", None, MatchStatus.NOT_FOUND)

        result = get_pending_movies(conn)

    assert result == [
        PendingMovie(tmdb_id=100, letterboxd_uri="https://boxd.it/bbb"),
        PendingMovie(tmdb_id=500, letterboxd_uri="https://boxd.it/aaa"),
    ]


def test_get_pending_movies_skips_downloaded(clean_db: None) -> None:
    with open_connection() as conn:
        insert_match(conn, "https://boxd.it/aaa", 100, MatchStatus.MATCHED)
        insert_match(conn, "https://boxd.it/bbb", 300, MatchStatus.MATCHED)
        insert_movie_details(conn, 100, {"id": 100})

        result = get_pending_movies(conn)

    assert result == [PendingMovie(tmdb_id=300, letterboxd_uri="https://boxd.it/bbb")]


def test_get_pending_movies_duplicate_tmdb_id(clean_db: None) -> None:
    with open_connection() as conn:
        insert_match(conn, "https://boxd.it/ccc", 500, MatchStatus.MATCHED)
        insert_match(conn, "https://boxd.it/aaa", 500, MatchStatus.MANUAL)

        result = get_pending_movies(conn)

    assert result == [PendingMovie(tmdb_id=500, letterboxd_uri="https://boxd.it/aaa")]


def test_save_movie_details_inserts(clean_db: None) -> None:
    with open_connection() as conn:
        save_movie_details(conn, 419430, GET_OUT_DETAILS)

        rows = conn.execute(SELECT_MOVIE_DETAILS).fetchall()

    assert len(rows) == 1
    tmdb_id, response, fetched_at = rows[0]
    assert (tmdb_id, response) == (419430, GET_OUT_DETAILS)
    assert fetched_at > OLDER_LOAD


def test_save_movie_details_replaces_existing(clean_db: None) -> None:
    with open_connection() as conn:
        insert_movie_details(conn, 419430, {"id": 419430, "title": "Old title"})

        save_movie_details(conn, 419430, GET_OUT_DETAILS)

        rows = conn.execute(SELECT_MOVIE_DETAILS).fetchall()

    assert len(rows) == 1
    tmdb_id, response, fetched_at = rows[0]
    assert (tmdb_id, response) == (419430, GET_OUT_DETAILS)
    assert fetched_at > OLDER_LOAD


def test_save_movie_details_removes_movie_from_pending(clean_db: None) -> None:
    with open_connection() as conn:
        insert_match(conn, "https://boxd.it/aaa", 419430, MatchStatus.MATCHED)
        insert_match(conn, "https://boxd.it/bbb", 100, MatchStatus.MATCHED)

        pending_before = get_pending_movies(conn)
        save_movie_details(conn, 419430, GET_OUT_DETAILS)
        pending_after = get_pending_movies(conn)

    assert pending_before == [
        PendingMovie(tmdb_id=100, letterboxd_uri="https://boxd.it/bbb"),
        PendingMovie(tmdb_id=419430, letterboxd_uri="https://boxd.it/aaa"),
    ]
    assert pending_after == [
        PendingMovie(tmdb_id=100, letterboxd_uri="https://boxd.it/bbb"),
    ]

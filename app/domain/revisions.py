"""
Amount revisions of a recurring transaction.

A revision states "from `effective_from` on, the amount is `amount`". The first
revision is the origin of the schedule.

Functions are generic over any object exposing `effective_from: date` -- the
ORM model as well as plain test doubles. A Protocol would say so explicitly, but
type checkers do not match it against SQLAlchemy's Mapped[] attributes.
"""
from collections.abc import Iterable
from datetime import date
from operator import attrgetter

from app.domain.errors import ConflictError

_effective_from = attrgetter("effective_from")


def sort_revisions[R](revisions: Iterable[R]) -> list[R]:
    return sorted(revisions, key=_effective_from)


def initial_revision[R](revisions: Iterable[R]) -> R:
    """The origin of the schedule. A recurring transaction always has at least one revision."""
    return sort_revisions(revisions)[0]


def revision_at[R](revisions: Iterable[R], day: date) -> R:
    """
    Revision in force on `day`: the last one whose effective_from is on or
    before it, or the initial one when `day` precedes every revision.
    """
    ordered = sort_revisions(revisions)
    applicable = ordered[0]

    for revision in ordered:
        if _effective_from(revision) > day:
            break
        applicable = revision

    return applicable


def ensure_effective_date_available[R](revisions: Iterable[R], effective_from: date, *, ignore: R | None = None) -> None:
    """Two revisions cannot start on the same day. `ignore` is the revision being corrected."""
    if any(revision is not ignore and _effective_from(revision) == effective_from for revision in revisions):
        raise ConflictError("A revision already exists for this effective date")


def ensure_revision_can_be_deleted(revisions: Iterable[object]) -> None:
    if len(list(revisions)) <= 1:
        raise ConflictError("Cannot delete the only remaining revision")

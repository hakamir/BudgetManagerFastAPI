from datetime import date
from decimal import Decimal

import pytest

from app.domain.sharing import (
    build_member_share, build_shares_with_member, covers_member, pick_unused_accepted_terms,
)
from app.models import (
    SharingPeriod, SharingPeriodStatus, SharingSplitMode, SharingTerms, SharingTermsShare, SharingTermsStatus,
)

D = Decimal


@pytest.mark.parametrize("mode, income, weight", [
    (SharingSplitMode.EQUAL, None, None),
    (SharingSplitMode.INCOME_PRORATA, D("0"), None),
    (SharingSplitMode.MANUAL, None, D("0")),
])
def test_a_new_member_starts_with_a_neutral_share(mode, income, weight):
    share = build_member_share(mode, 7)

    assert (share.member_id, share.declared_income, share.weight) == (7, income, weight)


def test_copied_shares_are_new_rows_and_never_duplicate_a_member():
    original = [SharingTermsShare(member_id=1, weight=D("100"))]

    copies = build_shares_with_member(original, SharingSplitMode.MANUAL, 2)

    assert [(copy.member_id, copy.weight) for copy in copies] == [(1, D("100")), (2, D("0"))]
    assert all(copy is not share for copy in copies for share in original)
    assert [copy.member_id for copy in build_shares_with_member(original, SharingSplitMode.MANUAL, 1)] == [1]


def test_covers_member():
    terms = SharingTerms(shares=[SharingTermsShare(member_id=1)])

    assert covers_member(terms, 1) and not covers_member(terms, 2)


def test_only_accepted_rules_no_period_uses_yet_can_change():
    latest = SharingPeriod(starts_on=date(2026, 9, 1), ends_on=date(2026, 9, 30), status=SharingPeriodStatus.OPEN)
    in_force = SharingTerms(status=SharingTermsStatus.ACCEPTED, effective_from=date(2026, 9, 1))
    upcoming = SharingTerms(status=SharingTermsStatus.ACCEPTED, effective_from=date(2026, 10, 1))
    pending = SharingTerms(status=SharingTermsStatus.PENDING, effective_from=date(2026, 10, 1))

    assert pick_unused_accepted_terms([in_force, upcoming, pending], latest) == [upcoming]

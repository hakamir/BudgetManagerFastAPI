from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import select

from app.models import (
    SharingGroupMember, SharingMemberStatus, SharingPeriod, SharingSplitMode, SharingTerms, TransactionKind,
)
from app.schemas.sharing import (
    SharingInvitationWrite, SharingInviteWrite, SharingPeriodsWrite, SharingTermsShareWrite, SharingTermsWrite,
)
from app.schemas.transaction import TransactionEntryWrite
from app.services import sharing as sharing_service
from app.services.transactions import create_transactions
from tests.factories import make_account, make_category, make_user
from tests.sharing_views import current_period_of

TODAY = date(2026, 9, 15)
NOW = datetime(2026, 9, 15, 10, 0, tzinfo=timezone.utc)


def _invite(db, owner, group, guest):
    sharing_service.invite_sharing_member(
        db, user_id=owner.id, group_public_id=group.public_id, payload=SharingInviteWrite(email=guest.email),
        today=TODAY,
    )


def _respond(db, user, group, response):
    return sharing_service.respond_to_invitation(
        db, user_id=user.id, group_public_id=group.public_id,
        payload=SharingInvitationWrite(response=response), now=NOW, today=TODAY,
    )


def _join(db, owner, group, guest):
    _invite(db, owner, group, guest)
    _respond(db, guest, group, "accept")


def _view(db, user, group):
    return sharing_service.get_sharing_group(db, user_id=user.id, public_id=group.public_id, today=TODAY)


def _terms_rows(db, group):
    return db.scalars(select(SharingTerms).where(SharingTerms.group_id == group.id)).all()


def _expense(db, user, group, amount="100", booked_on=date(2026, 9, 10)):
    [created] = create_transactions(db, user.id, [TransactionEntryWrite(
        kind=TransactionKind.EXPENSE, amount=Decimal(amount), currency="EUR", label="Groceries",
        booked_on=booked_on, account_public_id=make_account(db, user).public_id,
        category_public_id=make_category(db).public_id, sharing_group_public_id=group.public_id,
    )], "en-US")
    return created


def _period_starting(db, group, starts_on):
    return db.scalars(select(SharingPeriod).where(
        SharingPeriod.group_id == group.id, SharingPeriod.starts_on == starts_on)).one()


def _add_next_period(db, owner, group):
    """The group is created with September only: October is created the way a user does."""
    sharing_service.create_future_periods(
        db, user_id=owner.id, group_public_id=group.public_id, payload=SharingPeriodsWrite(count=1), today=TODAY,
    )


def _propose_manual(db, user, group, weights, target):
    return sharing_service.propose_sharing_terms(
        db, user_id=user.id, group_public_id=group.public_id, today=TODAY, now=NOW,
        payload=SharingTermsWrite(
            target_period_public_id=target.public_id, split_mode=SharingSplitMode.MANUAL,
            shares=[SharingTermsShareWrite(user_public_id=u.public_id, weight=Decimal(w))
                    for u, w in weights.items()],
        ),
    )


def test_a_new_member_joins_the_open_period_under_equal_rules(db, alice, bob, group):
    _expense(db, alice, group)  # 100 paid before bob arrives

    _join(db, alice, group, bob)

    view = _view(db, alice, group)
    balances = {line.user_public_id: line for line in current_period_of(view).balances}
    assert (balances[alice.public_id].net_amount, balances[bob.public_id].net_amount) == (
        Decimal("50"), Decimal("-50"))
    assert {share.user_public_id for share in view.current_terms.shares} == {alice.public_id, bob.public_id}
    assert view.current_terms.effective_from == date(2026, 9, 1)
    assert sorted(terms.status.value for terms in _terms_rows(db, group)) == ["accepted", "cancelled"]


def test_the_new_member_can_book_a_shared_expense_right_away(db, alice, bob, group):
    _join(db, alice, group, bob)

    _expense(db, bob, group)  # no 409: bob has a share


def test_a_new_member_has_a_zero_weight_under_manual_rules(db, alice, bob, group):
    _propose_manual(db, alice, group, {alice: "100"}, _period_starting(db, group, date(2026, 9, 1)))

    _join(db, alice, group, bob)

    view = _view(db, alice, group)
    weights = {share.user_public_id: share.weight for share in view.current_terms.shares}
    assert view.current_terms.split_mode is SharingSplitMode.MANUAL
    assert weights == {alice.public_id: Decimal("100"), bob.public_id: Decimal("0")}


def test_accepted_rules_to_come_get_the_share_in_place(db, alice, bob, group):
    _add_next_period(db, alice, group)
    october = _period_starting(db, group, date(2026, 10, 1))

    _propose_manual(db, alice, group, {alice: "100"}, october)  # accepted alone, starts with October

    _join(db, alice, group, bob)

    view = _view(db, alice, group)
    assert {share.user_public_id: share.weight for share in view.upcoming_terms.shares} == {
        alice.public_id: Decimal("100"), bob.public_id: Decimal("0")}
    assert view.current_terms.split_mode is SharingSplitMode.EQUAL


def test_a_pending_proposal_is_cancelled_when_a_member_joins(db, alice, bob, group):
    _join(db, alice, group, bob)
    sharing_service.propose_sharing_terms(
        db, user_id=alice.id, group_public_id=group.public_id, today=TODAY, now=NOW,
        payload=SharingTermsWrite(
            target_period_public_id=_period_starting(db, group, date(2026, 9, 1)).public_id,
            split_mode=SharingSplitMode.EQUAL),
    )
    assert _view(db, alice, group).pending_terms is not None

    _join(db, alice, group, make_user(db, "carol@example.test"))

    assert _view(db, alice, group).pending_terms is None


def test_declining_changes_no_rules(db, alice, bob, group):
    _invite(db, alice, group, bob)

    _respond(db, bob, group, "decline")

    assert len(_terms_rows(db, group)) == 1
    assert [share.user_public_id for share in _view(db, alice, group).current_terms.shares] == [alice.public_id]


def test_a_returning_member_already_covered_adds_no_rules(db, alice, bob, group):
    _join(db, alice, group, bob)
    rows_before = len(_terms_rows(db, group))
    membership = db.scalars(select(SharingGroupMember).where(
        SharingGroupMember.group_id == group.id, SharingGroupMember.user_id == bob.id)).one()
    membership.status, membership.left_at = SharingMemberStatus.LEFT, NOW
    db.flush()
    db.expire_all()

    _join(db, alice, group, bob)

    assert len(_terms_rows(db, group)) == rows_before


def test_a_new_member_is_covered_in_the_later_periods_following_the_same_rules(db, alice, bob, group):
    _add_next_period(db, alice, group)

    _join(db, alice, group, bob)

    september, october = (_period_starting(db, group, date(2026, month, 1)) for month in (9, 10))
    assert october.terms_id == september.terms_id  # both follow the rules derived for bob
    _expense(db, bob, group, booked_on=date(2026, 10, 10))  # no 409: bob has a share in October too

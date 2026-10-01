from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import select

from app.models import (
    SharingGroupMember, SharingMemberStatus, SharingPeriodUnit, SharingSplitMode, SharingTerms, TransactionKind,
)
from app.schemas.sharing import SharingInvitationWrite, SharingInviteWrite, SharingTermsShareWrite, SharingTermsWrite
from app.schemas.transaction import TransactionEntryWrite
from app.services import sharing as sharing_service
from app.services.transactions import create_transactions
from tests.factories import make_account, make_category, make_user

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
        payload=SharingInvitationWrite(response=response), now=NOW,
    )


def _join(db, owner, group, guest):
    _invite(db, owner, group, guest)
    _respond(db, guest, group, "accept")


def _view(db, user, group):
    return sharing_service.get_sharing_group(db, user_id=user.id, public_id=group.public_id, today=TODAY)


def _terms_rows(db, group):
    return db.scalars(select(SharingTerms).where(SharingTerms.group_id == group.id)).all()


def _expense(db, user, group, amount="100"):
    [created] = create_transactions(db, user.id, [TransactionEntryWrite(
        kind=TransactionKind.EXPENSE, amount=Decimal(amount), currency="EUR", label="Groceries",
        booked_on=date(2026, 9, 10), account_public_id=make_account(db, user).public_id,
        category_public_id=make_category(db).public_id, sharing_group_public_id=group.public_id,
    )], "en-US")
    return created


def _propose_manual(db, user, group, weights, *, apply_immediately=False):
    return sharing_service.propose_sharing_terms(
        db, user_id=user.id, group_public_id=group.public_id, today=TODAY, now=NOW,
        payload=SharingTermsWrite(
            split_mode=SharingSplitMode.MANUAL, period_unit=SharingPeriodUnit.MONTH, period_count=1,
            apply_immediately=apply_immediately,
            shares=[SharingTermsShareWrite(user_public_id=u.public_id, weight=Decimal(w))
                    for u, w in weights.items()],
        ),
    )


def test_a_new_member_joins_the_open_period_under_equal_rules(db, alice, bob, group):
    _expense(db, alice, group)  # 100 paid before bob arrives

    _join(db, alice, group, bob)

    view = _view(db, alice, group)
    balances = {line.user_public_id: line for line in view.current_period.balances}
    assert (balances[alice.public_id].net_amount, balances[bob.public_id].net_amount) == (
        Decimal("50"), Decimal("-50"))
    assert {share.user_public_id for share in view.current_terms.shares} == {alice.public_id, bob.public_id}
    assert view.current_terms.effective_from == date(2026, 9, 1)
    assert sorted(terms.status.value for terms in _terms_rows(db, group)) == ["accepted", "cancelled"]


def test_the_new_member_can_book_a_shared_expense_right_away(db, alice, bob, group):
    _join(db, alice, group, bob)

    _expense(db, bob, group)  # no 409: bob has a share


def test_a_new_member_has_a_zero_weight_under_manual_rules(db, alice, bob, group):
    _propose_manual(db, alice, group, {alice: "100"}, apply_immediately=True)

    _join(db, alice, group, bob)

    view = _view(db, alice, group)
    weights = {share.user_public_id: share.weight for share in view.current_terms.shares}
    assert view.current_terms.split_mode is SharingSplitMode.MANUAL
    assert weights == {alice.public_id: Decimal("100"), bob.public_id: Decimal("0")}


def test_accepted_rules_to_come_get_the_share_in_place(db, alice, bob, group):
    _propose_manual(db, alice, group, {alice: "100"})  # accepted alone, starts with the next period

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
            split_mode=SharingSplitMode.EQUAL, period_unit=SharingPeriodUnit.MONTH, period_count=1),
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

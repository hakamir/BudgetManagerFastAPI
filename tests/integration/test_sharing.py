"""
Integration tests for sharing groups: services, repository and the constraints
of the schema. They need a real PostgreSQL (see tests/conftest.py).

Sign convention used by the helpers, as in app/domain/ledger.py: the account leg
of an expense is negative (-50), the account leg of a refund is positive (+10).
"""
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select, event
from sqlalchemy.exc import IntegrityError

from app.domain.errors import NotFoundError, ConflictError, InvalidInputError, ForbiddenError
from app.models import (
    Account,
    AccountHolder,
    Posting,
    SharingGroup,
    SharingMemberStatus,
    SharingPeriod,
    SharingPeriodStatus,
    SharingSplitMode,
    SharingTerms,
    SharingTermsStatus,
    Transaction,
    TransactionKind,
    User,
    SharingTermsShare,
)
from app.repositories import sharing as sharing_repo
from app.schemas.sharing import SharingGroupOut, SharingGroupWrite, SharingInviteWrite, SharingInvitationWrite, \
    SharingTermsShareWrite, SharingTermsWrite, SharingTermsVoteWrite, SharingPeriodsWrite
from app.services import sharing as sharing_service
from tests.sharing_views import current_period_of

TODAY = date(2026, 9, 15)
NOW = datetime(2026, 9, 15, 10, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_user(db, email: str | None = None) -> User:
    user = User(email=email or f"user-{uuid.uuid4().hex[:8]}@example.test", password_hash="not-a-real-hash")
    db.add(user)
    db.flush()
    return user


def make_account(db, holder: User) -> Account:
    account = Account(label="Main", currency="EUR")
    account.holders.append(AccountHolder(user_id=holder.id))
    db.add(account)
    db.flush()
    return account


def create_group(db, owner: User, name: str = "Home") -> SharingGroupOut:
    return sharing_service.create_sharing_group(
        db=db,
        user_id=owner.id,
        payload=SharingGroupWrite(name=name, currency="EUR"),
        today=TODAY,
        now=NOW,
    )


def get_group(db, public_id) -> SharingGroup:
    """The ORM object, for the tests that need internal ids (the service only returns public ones)."""
    return db.scalars(select(SharingGroup).where(SharingGroup.public_id == public_id)).one()


def period_of(db, group: SharingGroup) -> SharingPeriod:
    return db.scalars(select(SharingPeriod).where(SharingPeriod.group_id == group.id)).one()


def add_member(db, group: SharingGroup, user: User, status: SharingMemberStatus = SharingMemberStatus.ACTIVE):
    member = sharing_repo.add_sharing_group_member(
        db,
        group_id=group.id,
        user_id=user.id,
        status=status,
        joined_at=None if status is SharingMemberStatus.INVITED else NOW,
    )
    # The group may already hold a loaded `members` collection: force a reload.
    db.expire_all()
    return member


def book_shared_leg(
        db,
        group: SharingGroup,
        period: SharingPeriod,
        payer: User,
        account_amount: str,
        kind: TransactionKind = TransactionKind.EXPENSE,
) -> Transaction:
    """
    A shared transaction with only its account leg: load_paid_totals reads nothing
    else, so the category leg (which needs a category fixture) is left out here.
    """
    transaction = Transaction(
        created_by_id=payer.id,
        kind=kind,
        label="Groceries",
        booked_on=TODAY,
        sharing_group_id=group.id,
        sharing_period_id=period.id,
    )
    transaction.postings.append(
        Posting(account_id=make_account(db, payer).id, amount=Decimal(account_amount), attributed_to_id=payer.id)
    )
    db.add(transaction)
    db.flush()
    return transaction


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def alice(db) -> User:
    return make_user(db, "alice@example.test")


@pytest.fixture
def bob(db) -> User:
    return make_user(db, "bob@example.test")


@pytest.fixture
def group(db, alice) -> SharingGroup:
    return get_group(db, create_group(db, alice).public_id)


# ---------------------------------------------------------------------------
# create_sharing_group
# ---------------------------------------------------------------------------


def test_create_makes_the_creator_an_active_member(db, alice):
    out = create_group(db, alice, name="Flat")

    assert out.name == "Flat"
    assert out.currency == "EUR"
    assert len(out.members) == 1

    member = out.members[0]
    assert member.user_public_id == alice.public_id
    assert member.status is SharingMemberStatus.ACTIVE
    assert member.joined_at == NOW
    assert member.is_me is True


def test_create_sets_default_terms_accepted_by_the_creator(db, alice):
    out = create_group(db, alice)

    terms = out.current_terms
    assert terms is not None
    assert terms.status is SharingTermsStatus.ACCEPTED
    assert terms.split_mode is SharingSplitMode.EQUAL
    assert terms.effective_from == date(2026, 9, 1)
    assert [share.user_public_id for share in terms.shares] == [alice.public_id]
    assert [(vote.user_public_id, vote.approved) for vote in terms.votes] == [(alice.public_id, True)]
    assert out.pending_terms is None


def test_create_opens_a_period_covering_today(db, alice):
    out = create_group(db, alice)

    period = current_period_of(out)
    assert period is not None
    assert period.status is SharingPeriodStatus.OPEN
    assert period.starts_on == date(2026, 9, 1)
    assert period.ends_on == date(2026, 9, 30)
    assert sum(balance.net_amount for balance in period.balances) == 0


# ---------------------------------------------------------------------------
# Access control
# ---------------------------------------------------------------------------


def test_a_stranger_cannot_get_the_group(db, alice, bob):
    out = create_group(db, alice)

    with pytest.raises(NotFoundError):
        sharing_service.get_sharing_group(db=db, user_id=bob.id, public_id=out.public_id, today=TODAY)


def test_a_member_of_another_group_sees_nothing_of_this_one(db, alice, bob):
    """
    Regression: a non-correlated EXISTS made every user with at least one group
    see all the groups. Two groups are needed to expose it.
    """
    alice_group = create_group(db, alice, name="Alice's")
    bob_group = create_group(db, bob, name="Bob's")

    alice_sees = sharing_service.list_sharing_groups(db=db, user_id=alice.id, today=TODAY)
    bob_sees = sharing_service.list_sharing_groups(db=db, user_id=bob.id, today=TODAY)

    assert [g.public_id for g in alice_sees] == [alice_group.public_id]
    assert [g.public_id for g in bob_sees] == [bob_group.public_id]

    with pytest.raises(NotFoundError):
        sharing_service.get_sharing_group(db=db, user_id=alice.id, public_id=bob_group.public_id, today=TODAY)


def test_an_invited_member_sees_the_group(db, group, bob):
    add_member(db, group, bob, SharingMemberStatus.INVITED)

    groups = sharing_service.list_sharing_groups(db=db, user_id=bob.id, today=TODAY)

    assert [g.public_id for g in groups] == [group.public_id]
    mine = [member for member in groups[0].members if member.is_me]
    assert [(m.user_public_id, m.status) for m in mine] == [(bob.public_id, SharingMemberStatus.INVITED)]
    assert mine[0].joined_at is None


def test_a_member_who_left_loses_access(db, group, bob):
    add_member(db, group, bob, SharingMemberStatus.LEFT)

    assert sharing_service.list_sharing_groups(db=db, user_id=bob.id, today=TODAY) == []
    with pytest.raises(NotFoundError):
        sharing_service.get_sharing_group(db=db, user_id=bob.id, public_id=group.public_id, today=TODAY)


# ---------------------------------------------------------------------------
# Reading: current period and live balances
# ---------------------------------------------------------------------------


def test_reading_never_creates_a_period(db, alice):
    create_group(db, alice)

    out = sharing_service.list_sharing_groups(db=db, user_id=alice.id, today=date(2026, 11, 20))[0]

    assert out.current_period_public_id is None
    assert [period.status for period in out.periods] == [SharingPeriodStatus.OPEN]  # September is still there
    assert out.current_terms is not None  # the terms are still in force


def test_open_period_balance_is_computed_live(db, group, alice):
    """A single member owes what they paid: due == paid, net == 0."""
    book_shared_leg(db, group, period_of(db, group), alice, "-50")

    out = sharing_service.list_sharing_groups(db=db, user_id=alice.id, today=TODAY)[0]

    line = next(b for b in current_period_of(out).balances if b.user_public_id == alice.public_id)
    assert line.paid_amount == Decimal("50")
    assert line.due_amount == Decimal("50")
    assert line.net_amount == Decimal("0")
    assert len(current_period_of(out).balances) == 1


def test_open_period_balances_are_split_between_members(db, group, alice, bob):
    bob_member = add_member(db, group, bob)
    terms = db.scalars(select(SharingTerms).where(SharingTerms.group_id == group.id)).one()
    db.add(SharingTermsShare(terms_id=terms.id, member_id=bob_member.id))
    db.flush()
    db.expire_all()
    book_shared_leg(db, group, period_of(db, group), alice, "-100")

    out = sharing_service.list_sharing_groups(db=db, user_id=alice.id, today=TODAY)[0]

    lines = {b.user_public_id: b for b in current_period_of(out).balances}
    assert set(lines) == {alice.public_id, bob.public_id}
    assert (lines[alice.public_id].paid_amount, lines[alice.public_id].net_amount) == (Decimal("100"), Decimal("50"))
    assert (lines[bob.public_id].paid_amount, lines[bob.public_id].net_amount) == (Decimal("0"), Decimal("-50"))


# ---------------------------------------------------------------------------
# load_paid_totals
# ---------------------------------------------------------------------------


def test_paid_totals_sum_the_account_legs_per_payer(db, group, alice, bob):
    add_member(db, group, bob)
    period = period_of(db, group)
    book_shared_leg(db, group, period, alice, "-50")
    book_shared_leg(db, group, period, alice, "-30")
    book_shared_leg(db, group, period, bob, "-20")

    totals = sharing_repo.load_paid_totals(db, [period.id])

    assert totals == {period.id: {alice.id: Decimal("80"), bob.id: Decimal("20")}}


def test_a_refund_reduces_what_was_paid(db, group, alice):
    period = period_of(db, group)
    book_shared_leg(db, group, period, alice, "-50")
    # A refund is a positive account leg. Only an expense can belong to a group (see the CHECK below).
    book_shared_leg(db, group, period, alice, "10")

    assert sharing_repo.load_paid_totals(db, [period.id]) == {period.id: {alice.id: Decimal("40")}}


def test_only_an_expense_can_belong_to_a_group(db, group, alice):
    period = period_of(db, group)

    with pytest.raises(IntegrityError), db.begin_nested():
        book_shared_leg(db, group, period, alice, "10", kind=TransactionKind.INCOME)


def test_paid_totals_ignore_unshared_transactions(db, group, alice):
    period = period_of(db, group)
    unshared = Transaction(kind=TransactionKind.EXPENSE, label="Private", booked_on=TODAY)
    unshared.postings.append(
        Posting(account_id=make_account(db, alice).id, amount=Decimal("-100"), attributed_to_id=alice.id)
    )
    db.add(unshared)
    db.flush()

    assert sharing_repo.load_paid_totals(db, [period.id]) == {}


def test_paid_totals_are_scoped_to_the_requested_periods(db, group, alice):
    first = period_of(db, group)
    second = sharing_repo.add_sharing_period(
        db, group_id=group.id, terms_id=first.terms_id, starts_on=date(2026, 10, 1), ends_on=date(2026, 10, 31),
    )
    book_shared_leg(db, group, first, alice, "-50")
    book_shared_leg(db, group, second, alice, "-70")

    assert sharing_repo.load_paid_totals(db, [first.id]) == {first.id: {alice.id: Decimal("50")}}
    assert sharing_repo.load_paid_totals(db, [first.id, second.id]) == {
        first.id: {alice.id: Decimal("50")},
        second.id: {alice.id: Decimal("70")},
    }
    assert sharing_repo.load_paid_totals(db, []) == {}


# ---------------------------------------------------------------------------
# Schema constraints (they back the rules the services rely on)
# ---------------------------------------------------------------------------


def _transaction(*, kind=TransactionKind.EXPENSE, group_id=None, period_id=None) -> Transaction:
    return Transaction(
        kind=kind, label="Test", booked_on=TODAY, sharing_group_id=group_id, sharing_period_id=period_id,
    )


def test_a_transaction_cannot_use_the_period_of_another_group(db, group, bob):
    other = sharing_service.create_sharing_group(
        db=db, user_id=bob.id, payload=SharingGroupWrite(name="Other", currency="EUR"),
        today=date(2026, 9, 15), now=datetime(2026, 9, 15, 10, 0, tzinfo=timezone.utc),
    )
    other_period_id = db.scalars(
        select(SharingPeriod.id).join(SharingGroup).where(SharingGroup.public_id == other.public_id)
    ).one()
    db.add(_transaction(group_id=group.id, period_id=other_period_id))

    with pytest.raises(IntegrityError):
        db.flush()


def test_a_transaction_may_have_a_group_without_a_period(db, group):
    db.add(_transaction(group_id=group.id, period_id=None))

    db.flush()  # a future-dated shared expense waits for its period


def test_a_transaction_cannot_have_a_period_without_a_group(db, group):
    db.add(_transaction(group_id=None, period_id=group.periods[0].id))

    with pytest.raises(IntegrityError):
        db.flush()


def test_a_transfer_cannot_be_shared(db, group):
    db.add(_transaction(kind=TransactionKind.TRANSFER, group_id=group.id, period_id=period_of(db, group).id))

    with pytest.raises(IntegrityError):
        db.flush()


def test_periods_of_a_group_cannot_overlap(db, group):
    existing = period_of(db, group)
    db.add(SharingPeriod(
        group_id=group.id, terms_id=existing.terms_id, starts_on=date(2026, 9, 15), ends_on=date(2026, 10, 14),
    ))

    with pytest.raises(IntegrityError):
        db.flush()


def test_adjacent_periods_are_allowed(db, group):
    existing = period_of(db, group)
    db.add(SharingPeriod(
        group_id=group.id, terms_id=existing.terms_id, starts_on=date(2026, 10, 1), ends_on=date(2026, 10, 31),
    ))

    db.flush()


def _terms(group: SharingGroup, status: SharingTermsStatus) -> SharingTerms:
    return SharingTerms(
        group_id=group.id,
        status=status,
        split_mode=SharingSplitMode.EQUAL,
        effective_from=date(2026, 10, 1),
        proposed_by_id=group.members[0].id,
    )


def test_only_one_terms_proposal_can_be_pending_per_group(db, group):
    db.add_all([_terms(group, SharingTermsStatus.PENDING), _terms(group, SharingTermsStatus.PENDING)])

    with pytest.raises(IntegrityError):
        db.flush()


# ---------------------------------------------------------------------------
# Invitations
# ---------------------------------------------------------------------------


def invite(db, actor, group, email):
    return sharing_service.invite_sharing_member(
        db=db, user_id=actor.id, group_public_id=group.public_id, payload=SharingInviteWrite(email=email), today=TODAY,
    )


def respond_to_invitation(db, actor, group, response: SharingInvitationWrite, now: datetime | None = None):
    return sharing_service.respond_to_invitation(db=db, user_id=actor.id, group_public_id=group.public_id,
                                                 payload=response, now=now)


def test_inviting_adds_an_invited_member_without_touching_the_terms(db, group, alice, bob):
    out = invite(db, alice, group, bob.email)

    member = next(m for m in out.members if m.user_public_id == bob.public_id)
    assert member.status is SharingMemberStatus.INVITED
    assert member.joined_at is None
    assert [share.user_public_id for share in out.current_terms.shares] == [alice.public_id]
    assert out.pending_terms is None
    assert [g.public_id for g in sharing_service.list_sharing_groups(db=db, user_id=bob.id, today=TODAY)] == [
        group.public_id]


def test_inviting_a_member_who_left_reuses_their_row(db, group, alice, bob):
    add_member(db, group, bob, SharingMemberStatus.LEFT)

    out = invite(db, alice, group, bob.email)

    assert len(out.members) == 2
    assert next(m for m in out.members if m.user_public_id == bob.public_id).status is SharingMemberStatus.INVITED


def test_accept_invitation_to_group(db, group, alice, bob):
    invite(db, alice, group, bob.email)

    payload = SharingInvitationWrite(response="accept")

    out = respond_to_invitation(db, bob, group, payload)

    assert out.status is SharingMemberStatus.ACTIVE
    assert out.joined_at is not None
    assert out.left_at is None


def test_decline_invitation_to_group(db, group, alice, bob):
    invite(db, alice, group, bob.email)

    payload = SharingInvitationWrite(response="decline")

    out = respond_to_invitation(db, bob, group, payload)

    assert out.status is SharingMemberStatus.LEFT
    assert out.joined_at is None
    assert out.left_at is not None


def test_active_member_cannot_respond_to_invitation(db, group, alice, bob):
    payload = SharingInvitationWrite(response="accept")

    with pytest.raises(ConflictError, match="Only invited members can respond to invitations"):
        respond_to_invitation(db, alice, group, payload)


def test_left_member_cannot_respond_to_invitation(db, group, alice, bob):
    invite(db, alice, group, bob.email)

    payload = SharingInvitationWrite(response="accept")

    out = respond_to_invitation(db, bob, group, SharingInvitationWrite(response="decline"))

    assert out.status is SharingMemberStatus.LEFT

    with pytest.raises(NotFoundError, match="Sharing group not found"):
        respond_to_invitation(db, bob, group, payload)


def test_cannot_respond_to_invitation_in_archived_group(db, group, alice, bob):
    invite(db, alice, group, bob.email)

    group.archived_at = datetime.now(timezone.utc)
    db.commit()

    payload = SharingInvitationWrite(response="accept")

    with pytest.raises(ConflictError, match="Sharing group is archived"):
        respond_to_invitation(db, bob, group, payload)


def test_declined_member_can_be_reinvited(db, group, alice, bob):
    invite(db, alice, group, bob.email)

    respond_to_invitation(
        db,
        bob,
        group,
        SharingInvitationWrite(response="decline"),
    )

    out = invite(db, alice, group, bob.email)

    member = next(
        member
        for member in out.members
        if member.user_public_id == bob.public_id
    )

    assert member.status is SharingMemberStatus.INVITED


def test_accept_invitation_uses_provided_timestamp(db, group, alice, bob):
    invite(db, alice, group, bob.email)

    now = datetime(2026, 9, 30, 12, 30, tzinfo=timezone.utc)

    out = respond_to_invitation(
        db,
        bob,
        group,
        SharingInvitationWrite(response="accept"),
        now=now,
    )

    assert out.status is SharingMemberStatus.ACTIVE
    assert out.joined_at == now
    assert out.left_at is None


def respond(db, user, group, answer):
    return sharing_service.respond_to_invitation(
        db=db, user_id=user.id, group_public_id=group.public_id,
        payload=SharingInvitationWrite(response=answer), now=NOW,
    )


def count_listing_queries(db, user_id: int) -> int:
    statements: list[str] = []

    def record(conn, cursor, statement, *args):
        statements.append(statement)

    db.expunge_all()  # an empty identity map makes every lazy load hit the database
    bind = db.get_bind()
    event.listen(bind, "before_cursor_execute", record)
    try:
        sharing_service.list_sharing_groups(db=db, user_id=user_id, today=TODAY)
    finally:
        event.remove(bind, "before_cursor_execute", record)
    return len(statements)


def test_listing_query_count_does_not_grow_with_groups(db, alice):
    alice_id = alice.id
    create_group(db, alice, "G1")
    before = count_listing_queries(db, alice_id)

    alice = db.get(User, alice_id)  # detached by expunge_all
    create_group(db, alice, "G2")
    create_group(db, alice, "G3")

    assert count_listing_queries(db, alice_id) == before


def test_accept_invitation_activates_member(db, group, bob):
    add_member(db, group, bob, SharingMemberStatus.INVITED)

    out = respond(db, bob, group, "accept")

    assert out.status is SharingMemberStatus.ACTIVE
    assert out.joined_at == NOW and out.left_at is None


def test_decline_invitation_marks_member_left(db, group, bob):
    add_member(db, group, bob, SharingMemberStatus.INVITED)

    out = respond(db, bob, group, "decline")

    assert out.status is SharingMemberStatus.LEFT
    assert out.joined_at is None and out.left_at == NOW


def test_active_member_cannot_respond(db, group, alice):
    with pytest.raises(ConflictError):
        respond(db, alice, group, "accept")


def test_left_member_and_outsider_get_not_found(db, group, bob):
    add_member(db, group, bob, SharingMemberStatus.LEFT)
    outsider = make_user(db)

    with pytest.raises(NotFoundError):
        respond(db, bob, group, "accept")
    with pytest.raises(NotFoundError):
        respond(db, outsider, group, "accept")


def test_cannot_respond_on_archived_group(db, group, bob):
    add_member(db, group, bob, SharingMemberStatus.INVITED)
    group.archived_at = NOW
    db.flush()

    with pytest.raises(ConflictError):
        respond(db, bob, group, "accept")


def test_response_targets_only_the_given_group(db, group, alice, bob):
    other = get_group(db, create_group(db, alice, "Other").public_id)
    add_member(db, group, bob, SharingMemberStatus.INVITED)

    with pytest.raises(NotFoundError):  # bob is not a member of `other`
        respond(db, bob, other, "accept")


NEXT_START = date(2026, 10, 1)
CURRENT_START = date(2026, 9, 1)
LATE = date(2026, 10, 5)  # October: September is over but closed


def period_starting(db, group, starts_on: date) -> SharingPeriod:
    return db.scalars(select(SharingPeriod).where(
        SharingPeriod.group_id == group.id, SharingPeriod.starts_on == starts_on)).one()


def current_period(db, group) -> SharingPeriod:
    """September: the only period of a new group."""
    return period_starting(db, group, CURRENT_START)


def add_period(db, group, starts_on: date, ends_on: date) -> SharingPeriod:
    """A period after the existing ones, on the first rules of the group."""
    terms_id = db.scalars(
        select(SharingPeriod.terms_id).where(SharingPeriod.group_id == group.id).order_by(SharingPeriod.starts_on)
    ).first()
    period = sharing_repo.add_sharing_period(
        db, group_id=group.id, terms_id=terms_id, starts_on=starts_on, ends_on=ends_on)
    db.flush()
    return period


def next_period(db, group) -> SharingPeriod:
    """October, added on first use."""
    existing = db.scalars(select(SharingPeriod).where(
        SharingPeriod.group_id == group.id, SharingPeriod.starts_on == NEXT_START)).one_or_none()
    return existing or add_period(db, group, NEXT_START, date(2026, 10, 31))


def manual_shares(*weights: tuple[User, str]) -> list[SharingTermsShareWrite]:
    return [SharingTermsShareWrite(user_public_id=user.public_id, weight=Decimal(weight)) for user, weight in weights]


def propose(db, user, group, target=None, *, today=TODAY, **overrides):
    """Rules from `target` on, October (the next period) by default."""
    target = target or next_period(db, group)
    data = {"split_mode": SharingSplitMode.EQUAL, "target_period_public_id": target.public_id}
    return sharing_service.propose_sharing_terms(
        db=db, user_id=user.id, group_public_id=group.public_id,
        payload=SharingTermsWrite(**(data | overrides)), today=today, now=NOW,
    )


def terms_from(db, group, effective_from=NEXT_START) -> SharingTerms:
    return db.scalars(select(SharingTerms).where(
        SharingTerms.group_id == group.id, SharingTerms.effective_from == effective_from)).one()


def test_single_member_proposal_is_accepted_at_once(db, group, alice):
    october = next_period(db, group)

    propose(db, alice, group, october)

    terms = terms_from(db, group)
    assert terms.status is SharingTermsStatus.ACCEPTED
    assert terms.decided_at == NOW
    assert (terms.period_only, terms.target_period_id) == (False, october.id)


def test_proposal_with_several_members_waits_for_votes(db, group, alice, bob):
    add_member(db, group, bob)

    out = propose(db, alice, group)

    assert out.pending_terms is not None
    assert out.pending_terms.status is SharingTermsStatus.PENDING
    assert out.pending_terms.effective_from == NEXT_START
    assert [(v.user_public_id, v.approved) for v in out.pending_terms.votes] == [(alice.public_id, True)]


def test_second_proposal_is_refused_while_one_is_pending(db, group, alice, bob):
    add_member(db, group, bob)
    propose(db, alice, group)

    with pytest.raises(ConflictError):
        propose(db, bob, group)


def test_pending_proposal_does_not_block_another_group(db, group, alice, bob):
    add_member(db, group, bob)
    propose(db, alice, group)
    other = get_group(db, create_group(db, alice, "Other").public_id)

    assert propose(db, alice, other).pending_terms is None  # accepted at once: alone in `other`


def test_invited_member_cannot_propose_and_outsider_gets_not_found(db, group, bob):
    add_member(db, group, bob, SharingMemberStatus.INVITED)
    outsider = make_user(db)

    with pytest.raises(ConflictError):
        propose(db, bob, group)
    with pytest.raises(NotFoundError):
        propose(db, outsider, group)


def test_bad_manual_shares_are_refused(db, group, alice, bob):
    add_member(db, group, bob)

    with pytest.raises(InvalidInputError):  # bob has no share
        propose(db, alice, group, split_mode=SharingSplitMode.MANUAL, shares=manual_shares((alice, "100")))
    with pytest.raises(InvalidInputError):  # does not add up to 100
        propose(db, alice, group, split_mode=SharingSplitMode.MANUAL, shares=manual_shares((alice, "60"), (bob, "30")))


def test_rules_need_a_period_of_the_group_as_target(db, group, alice):
    other = get_group(db, create_group(db, alice, "Other").public_id)

    with pytest.raises(NotFoundError):  # unknown
        propose(db, alice, group, target_period_public_id=uuid.uuid4())
    with pytest.raises(NotFoundError):  # a period of another group
        propose(db, alice, group, period_of(db, other))


def test_second_solo_proposal_supersedes_the_first(db, group, alice):
    propose(db, alice, group, split_mode=SharingSplitMode.MANUAL, shares=manual_shares((alice, "100")))
    propose(db, alice, group)

    rows = db.scalars(
        select(SharingTerms)
        .where(SharingTerms.group_id == group.id, SharingTerms.effective_from == NEXT_START)
        .order_by(SharingTerms.id)
    ).all()
    assert [(t.split_mode, t.status) for t in rows] == [
        (SharingSplitMode.MANUAL, SharingTermsStatus.CANCELLED),
        (SharingSplitMode.EQUAL, SharingTermsStatus.ACCEPTED),
    ]


def vote(db, user, group, terms_public_id, approved=True, today=TODAY):
    return sharing_service.vote_on_sharing_terms(
        db=db, user_id=user.id, group_public_id=group.public_id, terms_public_id=terms_public_id,
        payload=SharingTermsVoteWrite(approved=approved), today=today, now=NOW,
    )


def test_unanimous_approval_accepts_the_terms(db, group, alice, bob):
    add_member(db, group, bob)
    pending_id = propose(db, alice, group).pending_terms.public_id

    out = vote(db, bob, group, pending_id)

    assert out.pending_terms is None
    assert out.upcoming_terms.public_id == pending_id
    assert out.upcoming_terms.status is SharingTermsStatus.ACCEPTED
    assert out.upcoming_terms.decided_at == NOW
    with pytest.raises(ConflictError):  # no longer pending
        vote(db, bob, group, pending_id)


def test_a_single_refusal_rejects_and_frees_the_slot(db, group, alice, bob):
    add_member(db, group, bob)
    pending_id = propose(db, alice, group).pending_terms.public_id

    out = vote(db, bob, group, pending_id, approved=False)

    assert out.pending_terms is None and out.upcoming_terms is None
    assert terms_from(db, group).status is SharingTermsStatus.REJECTED
    again = propose(db, alice, group, split_mode=SharingSplitMode.MANUAL, shares=manual_shares((alice, "60"), (bob, "40")))
    assert again.pending_terms is not None


def test_proposer_and_invited_members_cannot_vote(db, group, alice, bob):
    carol = make_user(db)
    add_member(db, group, bob)
    add_member(db, group, carol, SharingMemberStatus.INVITED)
    pending_id = propose(db, alice, group).pending_terms.public_id

    with pytest.raises(ConflictError):  # alice voted when proposing
        vote(db, alice, group, pending_id)
    with pytest.raises(ConflictError):
        vote(db, carol, group, pending_id)


def test_terms_of_another_group_are_not_found(db, group, alice, bob):
    other = get_group(db, create_group(db, alice, "Other").public_id)
    add_member(db, group, bob)
    add_member(db, other, bob)
    other_terms_id = propose(db, alice, other).pending_terms.public_id

    with pytest.raises(NotFoundError):
        vote(db, bob, group, other_terms_id)


def test_accepted_terms_supersede_the_previous_ones(db, group, alice, bob):
    propose(db, alice, group, split_mode=SharingSplitMode.MANUAL, shares=manual_shares((alice, "100")))  # alone
    add_member(db, group, bob)
    pending_id = propose(db, alice, group).pending_terms.public_id

    vote(db, bob, group, pending_id)

    rows = db.scalars(
        select(SharingTerms)
        .where(SharingTerms.group_id == group.id, SharingTerms.effective_from == NEXT_START)
        .order_by(SharingTerms.id)
    ).all()
    assert [(t.split_mode, t.status) for t in rows] == [
        (SharingSplitMode.MANUAL, SharingTermsStatus.CANCELLED),
        (SharingSplitMode.EQUAL, SharingTermsStatus.ACCEPTED),
    ]


def test_membership_change_makes_the_proposal_stale_and_a_new_one_replaces_it(db, group, alice, bob):
    add_member(db, group, bob)
    stale_id = propose(db, alice, group).pending_terms.public_id
    add_member(db, group, make_user(db))  # a third member joins: the shares no longer cover everybody

    with pytest.raises(ConflictError):
        vote(db, bob, group, stale_id)

    out = propose(db, alice, group)

    assert out.pending_terms.public_id != stale_id
    statuses = {t.public_id: t.status for t in get_group(db, group.public_id).terms}
    assert statuses[stale_id] is SharingTermsStatus.CANCELLED


def test_a_proposal_from_a_period_that_has_since_ended_is_outdated(db, group, alice, bob):
    add_member(db, group, bob)
    pending_id = propose(db, alice, group, current_period(db, group)).pending_terms.public_id

    with pytest.raises(ConflictError):  # in October, rules "from September" no longer mean the same
        vote(db, bob, group, pending_id, today=LATE)


def test_accepted_rules_are_followed_by_the_target_and_every_later_period(db, group, alice, bob):
    add_member(db, group, bob)
    october = next_period(db, group)
    add_period(db, group, date(2026, 11, 1), date(2026, 11, 30))
    initial_terms_id = current_period(db, group).terms_id
    pending_id = propose(db, alice, group, october).pending_terms.public_id

    vote(db, bob, group, pending_id)

    accepted = db.scalars(select(SharingTerms).where(SharingTerms.public_id == pending_id)).one()
    periods = db.scalars(select(SharingPeriod).where(SharingPeriod.group_id == group.id)
                         .order_by(SharingPeriod.starts_on)).all()
    assert [period.terms_id for period in periods] == [initial_terms_id, accepted.id, accepted.id]


def test_rules_accepted_later_replace_the_group_rules_starting_with_or_after_them(db, group, alice):
    october = next_period(db, group)
    november = add_period(db, group, date(2026, 11, 1), date(2026, 11, 30))
    initial_terms_id = current_period(db, group).terms_id

    propose(db, alice, group, november, split_mode=SharingSplitMode.MANUAL, shares=manual_shares((alice, "100")))
    propose(db, alice, group, october)

    by_start = {t.effective_from: t for t in db.scalars(select(SharingTerms).where(SharingTerms.group_id == group.id))}
    assert {start: t.status for start, t in by_start.items()} == {
        CURRENT_START: SharingTermsStatus.ACCEPTED,
        NEXT_START: SharingTermsStatus.ACCEPTED,
        date(2026, 11, 1): SharingTermsStatus.CANCELLED,  # replaced by the rules from October
    }
    periods = db.scalars(select(SharingPeriod).where(SharingPeriod.group_id == group.id)
                         .order_by(SharingPeriod.starts_on)).all()
    assert [period.terms_id for period in periods] == [initial_terms_id, by_start[NEXT_START].id,
                                                       by_start[NEXT_START].id]


def test_rules_aimed_at_a_past_period_govern_it_alone(db, group, alice):
    september = current_period(db, group)
    next_period(db, group)  # today is LATE: October is the current period and September is over, not closed
    initial = db.get(SharingTerms, september.terms_id)
    initial_public_id, initial_terms_id = initial.public_id, initial.id

    out = propose(db, alice, group, september, today=LATE,
                  split_mode=SharingSplitMode.MANUAL, shares=manual_shares((alice, "100")))

    retro = db.scalars(select(SharingTerms).where(
        SharingTerms.group_id == group.id, SharingTerms.period_only.is_(True))).one()
    assert (retro.status, retro.effective_from) == (SharingTermsStatus.ACCEPTED, CURRENT_START)
    assert retro.target_period_id == september.id
    assert period_starting(db, group, CURRENT_START).terms_id == retro.id
    assert period_starting(db, group, NEXT_START).terms_id == initial_terms_id  # October keeps the group rules
    assert db.get(SharingTerms, initial_terms_id).status is SharingTermsStatus.ACCEPTED  # same date, not replaced
    assert out.current_terms.public_id == initial_public_id  # period-only rules are never the group's rules

    sharing_service.create_future_periods(
        db=db, user_id=alice.id, group_public_id=group.public_id, payload=SharingPeriodsWrite(count=1), today=LATE)
    assert period_starting(db, group, date(2026, 11, 1)).terms_id == initial_terms_id  # nor a new period's rules


def test_rules_aimed_at_a_closed_period_are_refused(db, group, alice):
    period_of(db, group).status = SharingPeriodStatus.CLOSED
    db.flush()

    with pytest.raises(ConflictError):
        propose(db, alice, group, period_of(db, group))


def test_rules_aimed_at_the_current_period_re_split_it_once_accepted(db, group, alice, bob):
    add_member(db, group, bob)
    book_shared_leg(db, group, period_of(db, group), alice, "-100")

    pending = propose(
        db, alice, group, period_of(db, group),
        split_mode=SharingSplitMode.MANUAL, shares=manual_shares((alice, "70"), (bob, "30")),
    ).pending_terms
    assert pending.effective_from == CURRENT_START  # the start of the open period

    out = vote(db, bob, group, pending.public_id)

    assert out.current_terms.public_id == pending.public_id
    assert {b.user_public_id: b.due_amount for b in current_period_of(out).balances} == {
        alice.public_id: Decimal("70"), bob.public_id: Decimal("30"),
    }
    terms = db.scalars(select(SharingTerms).where(SharingTerms.public_id == pending.public_id)).one()
    assert period_of(db, group).terms_id == terms.id  # the period now follows the new rules


def test_solo_rules_aimed_at_the_current_period_replace_the_initial_terms(db, group, alice):
    initial_id = period_of(db, group).terms_id

    out = propose(db, alice, group, period_of(db, group),
                  split_mode=SharingSplitMode.MANUAL, shares=manual_shares((alice, "100")))

    assert out.current_terms.split_mode is SharingSplitMode.MANUAL
    assert out.pending_terms is None and out.upcoming_terms is None
    assert period_of(db, group).terms_id != initial_id
    assert db.get(SharingTerms, initial_id).status is SharingTermsStatus.CANCELLED


def test_rules_are_refused_when_a_former_member_paid_in_the_target(db, group, alice, bob):
    add_member(db, group, bob, SharingMemberStatus.LEFT)
    book_shared_leg(db, group, period_of(db, group), bob, "-40")

    with pytest.raises(ConflictError):
        propose(db, alice, group, period_of(db, group))


def test_rules_are_refused_when_a_former_member_paid_in_a_later_period(db, group, alice, bob):
    add_member(db, group, bob, SharingMemberStatus.LEFT)
    book_shared_leg(db, group, next_period(db, group), bob, "-40")

    with pytest.raises(ConflictError):  # from September on, October is governed too
        propose(db, alice, group, current_period(db, group))


def test_proposing_and_voting_default_today_to_the_current_date(db, group, alice, bob):
    """The router passes no `today`: the services settle it themselves."""
    add_member(db, group, bob)
    target = current_period(db, group)

    out = sharing_service.propose_sharing_terms(
        db=db, user_id=alice.id, group_public_id=group.public_id, now=NOW,
        payload=SharingTermsWrite(split_mode=SharingSplitMode.EQUAL, target_period_public_id=target.public_id),
    )
    pending_id = out.pending_terms.public_id
    sharing_service.vote_on_sharing_terms(
        db=db, user_id=bob.id, group_public_id=group.public_id, terms_public_id=pending_id,
        payload=SharingTermsVoteWrite(approved=True), now=NOW,
    )

    accepted = db.scalars(select(SharingTerms).where(SharingTerms.public_id == pending_id)).one()
    assert accepted.status is SharingTermsStatus.ACCEPTED


def test_delete_group_by_creator(db, alice, group):
    sharing_service.delete_sharing_group(db=db, user_id=alice.id, public_id=group.public_id)

    assert db.scalars(select(SharingGroup).where(SharingGroup.public_id == group.public_id)).first() is None


def test_delete_group_by_non_creator_member_is_forbidden(db, alice, bob, group):
    add_member(db, group, bob, SharingMemberStatus.ACTIVE)
    with pytest.raises(ForbiddenError):
        sharing_service.delete_sharing_group( db=db, user_id=bob.id, public_id=group.public_id)

    assert db.scalars(select(SharingGroup).where(SharingGroup.public_id == group.public_id)).one()


def test_delete_non_existing_group_returns_not_found(db, alice):
    public_id = uuid.uuid4()

    with pytest.raises(NotFoundError):
        sharing_service.delete_sharing_group(db=db, user_id=alice.id, public_id=public_id)


def test_delete_group_by_non_member_returns_not_found(db, alice, bob, group):
    with pytest.raises(NotFoundError):
        sharing_service.delete_sharing_group( db=db, user_id=bob.id, public_id=group.public_id)

    assert db.scalars(
        select(SharingGroup).where(SharingGroup.public_id == group.public_id)
    ).one()


def test_listing_reads_each_group_with_the_payments_of_its_own_periods(db, alice, bob, group):
    flat = get_group(db, create_group(db, alice, name="Flat").public_id)
    sharing_service.invite_sharing_member(
        db, user_id=alice.id, group_public_id=flat.public_id, payload=SharingInviteWrite(email=bob.email), today=TODAY)
    sharing_service.respond_to_invitation(
        db, user_id=bob.id, group_public_id=flat.public_id, payload=SharingInvitationWrite(response="accept"),
        now=NOW, today=TODAY)
    db.expire_all()
    book_shared_leg(db, flat, period_of(db, flat), bob, "-30")  # Bob pays in Flat; he is no member of Home

    groups = {out.name: out for out in sharing_service.list_sharing_groups(db, alice.id, today=TODAY)}

    [home_period] = groups["Home"].periods
    assert {line.user_public_id for line in home_period.balances} == {alice.public_id}
    [flat_period] = groups["Flat"].periods
    paid = {line.user_public_id: line.paid_amount for line in flat_period.balances}
    assert paid[bob.public_id] == Decimal("30")

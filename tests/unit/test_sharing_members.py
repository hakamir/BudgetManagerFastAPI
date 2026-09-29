import pytest

from app.domain.errors import ConflictError
from app.domain.sharing import ensure_can_be_invited, ensure_can_invite_members
from app.models import SharingMemberStatus


def test_an_active_member_can_invite():
    ensure_can_invite_members(SharingMemberStatus.ACTIVE, archived=False)


@pytest.mark.parametrize("status", [SharingMemberStatus.INVITED, SharingMemberStatus.LEFT])
def test_only_active_members_can_invite(status):
    with pytest.raises(ConflictError):
        ensure_can_invite_members(status, archived=False)


def test_nobody_can_invite_into_an_archived_group():
    with pytest.raises(ConflictError, match="archived"):
        ensure_can_invite_members(SharingMemberStatus.ACTIVE, archived=True)


@pytest.mark.parametrize("status", [None, SharingMemberStatus.LEFT])
def test_a_newcomer_or_a_former_member_can_be_invited(status):
    ensure_can_be_invited(status)


@pytest.mark.parametrize("status", [SharingMemberStatus.ACTIVE, SharingMemberStatus.INVITED])
def test_a_current_or_pending_member_cannot_be_invited_again(status):
    with pytest.raises(ConflictError):
        ensure_can_be_invited(status)
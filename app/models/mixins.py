"""
Mixins transverses.

Regroupés pour qu'une évolution transverse (ajout d'un `deleted_at`, passage des
horodatages en UTC explicite) soit une modification en un point et non un
passage sur trente fichiers.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, UUID, func
from sqlalchemy.orm import Mapped, mapped_column


class PublicIdMixin:
    """
    Identifiant exposé à l'extérieur, distinct de la clé primaire.

    La PK reste un entier : index compact, jointures rapides, et c'est ce que
    référencent les FK. Le `public_id` est ce qui circule en URL et en API, pour
    ne pas divulguer un compteur séquentiel (nombre d'utilisateurs, volume de
    transactions) ni permettre l'énumération.
    """

    public_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False
    )


class TimestampMixin:
    """Horodatages techniques. À ne pas confondre avec les dates métier
    (`operation_date`, `booked_on`, `value_date`) : `created_at` dit quand la
    ligne a été saisie, jamais quand l'opération a eu lieu."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class SoftDeleteMixin:
    """
    Suppression logique.

    En finance une écriture ne disparaît pas : elle est annulée (`CANCELLED`) ou
    contre-passée par une écriture inverse. Un DELETE physique fausse
    rétroactivement tout solde dérivé, casse le rapprochement avec les relevés
    déjà réconciliés et, sur un compte joint, détruit l'historique visible par
    l'autre titulaire — qui n'a rien demandé.

    Toute requête de lecture doit filtrer `deleted_at IS NULL`. Les index qui
    servent des listes ajoutent donc `postgresql_where=deleted_at IS NULL` pour
    rester utilisables.
    """

    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

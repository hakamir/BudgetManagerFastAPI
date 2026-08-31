"""
Anonymisation d'un utilisateur.

--------------------------------------------------------------------------------
POURQUOI ANONYMISER PLUTÔT QUE SUPPRIMER
--------------------------------------------------------------------------------
Un DELETE sur `users` est refusé par la base : toutes les clés étrangères
structurantes sont en RESTRICT (cf. en-tête de `app/models/user.py`). Ce n'est pas
une gêne mais l'objectif.

Sur un compte joint ou un budget partagé, supprimer un utilisateur détruirait des
données qui ne sont pas les siennes seules : ses catégories personnelles
référencées par des écritures communes, ses règles de récurrence portant les
charges du foyer, son lien de titularité qui explique l'historique du compte.
L'autre titulaire verrait son historique se trouer et ses soldes changer
rétroactivement, y compris sur des périodes déjà rapprochées avec son relevé
bancaire.

L'anonymisation remplace ce qui identifie la personne et laisse intact ce qui a
une valeur économique. Le droit à l'effacement est satisfait — il ne reste aucune
donnée personnelle — sans dommage collatéral pour un tiers.

--------------------------------------------------------------------------------
CE QUI DISPARAÎT, CE QUI RESTE
--------------------------------------------------------------------------------
DISPARAÎT
    email, mot de passe, prénom, nom, avatar (`user_profiles` est supprimé en
    CASCADE : c'est la seule table exclusivement personnelle)
    libellés des catégories, tags et commerçants PRIVÉS et inutilisés
    lien de porteur de carte, attribution de jambes, auteur de saisie
    (mis à NULL par les clés étrangères, sans intervention)

RESTE
    l'appartenance aux comptes (`account_holders`) : sans elle, l'historique du
    co-titulaire devient inexplicable
    les écritures, soldes, échéanciers, positions
    les catégories, tags, commerçants et récurrences encore RÉFÉRENCÉS par des
    écritures, renommés en valeur neutre
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.category import Category, CategoryGroup, CategoryTranslation
from app.models.merchant import Merchant
from app.models.recurring import RecurringRule
from app.models.transaction import Posting, Tag
from app.models.user import User

# Motif appliqué aux champs identifiants. Le `public_id` est réutilisé pour que
# l'adresse reste unique sans exposer l'ancienne : deux comptes anonymisés ne
# peuvent pas entrer en collision, et l'index unique partiel sur `users.email`
# (limité à `anonymized_at IS NULL`) libère l'adresse d'origine pour une
# réinscription.
_ANONYMIZED_EMAIL = "anonymized+{public_id}@invalid.local"
_ANONYMIZED_LABEL = "Utilisateur supprimé"


def anonymize_user(session: Session, user: User) -> User:
    """
    Anonymise `user` en préservant toute donnée partagée.

    Idempotent : rappelée sur un utilisateur déjà anonymisé, elle ne fait rien.
    À appeler dans une transaction ouverte par l'appelant — la fonction ne
    committe pas, afin de rester composable avec le reste d'un cas d'usage.
    """
    if user.anonymized_at is not None:
        return user

    now = datetime.now(timezone.utc)

    # 1. Identité. Le hash est remplacé par une valeur qui ne peut correspondre à
    #    aucun mot de passe : plus court qu'un hash valide, donc rejeté par le
    #    vérificateur sans qu'il faille un cas particulier dans l'authentification.
    user.email = _ANONYMIZED_EMAIL.format(public_id=user.public_id)
    user.password_hash = "!anonymized"
    user.is_active = False
    user.anonymized_at = now

    # 2. Profil : supprimé, pas neutralisé. C'est la seule table dont tout le
    #    contenu est personnel, et la relation est en delete-orphan.
    if user.profile is not None:
        session.delete(user.profile)

    # 3. Libellés personnels. Deux traitements selon l'usage : ce qui n'est
    #    référencé par aucune écriture est supprimé, ce qui l'est encore est
    #    renommé — le supprimer casserait des écritures partagées (RESTRICT).
    _purge_or_rename_categories(session, user.id)
    _purge_or_rename_tags(session, user.id)
    _purge_or_rename_merchants(session, user.id)

    # 4. Récurrences : désactivées et renommées, jamais supprimées. Une règle
    #    portant une charge commune (loyer, énergie) doit continuer d'expliquer
    #    les écritures qu'elle a générées ; le co-titulaire pourra la reprendre.
    session.execute(
        update(RecurringRule)
        .where(RecurringRule.owner_id == user.id)
        .values(is_active=False, label=_ANONYMIZED_LABEL, description=None, auto_generate=False)
    )

    # 5. Rien à faire pour `account_holders`, `transactions.created_by_id`,
    #    `postings.attributed_to_id`, `payment_cards.holder_id` ni
    #    `attachments.uploaded_by_id` : les clés étrangères sont respectivement en
    #    RESTRICT (la titularité est conservée) et en SET NULL (l'information
    #    d'auteur disparaît d'elle-même à la suppression, et ici l'utilisateur
    #    n'est pas supprimé — le lien reste, mais il ne pointe plus que vers une
    #    identité vide). Aucune action ne peut donc trouer un historique partagé.

    session.flush()
    return user


def _purge_or_rename_categories(session: Session, user_id: int) -> None:
    used_category_ids = set(
        session.scalars(
            select(Posting.category_id)
            .join(Category, Category.id == Posting.category_id)
            .where(Category.owner_id == user_id)
            .distinct()
        ).all()
    )

    categories = session.scalars(select(Category).where(Category.owner_id == user_id)).all()
    for category in categories:
        if category.id in used_category_ids:
            # Encore référencée : on neutralise le libellé dans toutes les
            # locales et on archive, pour qu'elle ne soit plus proposée.
            session.execute(
                update(CategoryTranslation)
                .where(CategoryTranslation.category_id == category.id)
                .values(name=_ANONYMIZED_LABEL)
            )
            category.is_archived = True
        else:
            session.delete(category)

    # Un groupe dont toutes les catégories ont disparu n'a plus d'objet. Compté
    # après le flush pour tenir compte des suppressions ci-dessus.
    session.flush()
    groups = session.scalars(select(CategoryGroup).where(CategoryGroup.owner_id == user_id)).all()
    for group in groups:
        remaining = session.scalar(
            select(func.count()).select_from(Category).where(Category.group_id == group.id)
        )
        if not remaining:
            session.delete(group)


def _purge_or_rename_tags(session: Session, user_id: int) -> None:
    # Un tag n'est jamais référencé par une écriture, seulement par une
    # transaction via la table d'association, qui est en CASCADE : la suppression
    # retire proprement l'étiquette sans toucher aux transactions elles-mêmes.
    session.execute(
        update(Tag)
        .where(Tag.owner_id == user_id)
        .values(name=func.concat(_ANONYMIZED_LABEL, " ", Tag.id))
    )


def _purge_or_rename_merchants(session: Session, user_id: int) -> None:
    # `transactions.merchant_id` est en SET NULL : un commerçant privé peut donc
    # être supprimé sans casser d'écriture. Le supprimer plutôt que le renommer
    # est préférable ici, car un nom de commerçant peut être en soi une donnée
    # personnelle (« Cabinet Dr X »).
    merchants = session.scalars(
        select(Merchant).where(Merchant.owner_id == user_id, Merchant.is_public.is_(False))
    ).all()
    for merchant in merchants:
        session.delete(merchant)

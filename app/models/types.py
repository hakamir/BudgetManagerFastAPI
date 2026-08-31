"""
Types et aides partagés par tous les modèles.

Existe pour deux raisons :

1. `sql_enum()` : SQLAlchemy persiste par défaut le *nom* d'un membre d'enum
   Python (`REVOLVING`), pas sa *valeur* (`revolving`). Toute CheckConstraint
   écrite en SQL compare donc à une chaîne différente de celle attendue, et la
   contrainte se retourne silencieusement. Passer `values_callable` partout est
   obligatoire ; le centraliser ici évite de l'oublier sur un enum sur vingt.

2. Les alias `Money` / `Rate` / `Quantity` / `Share` : un `Numeric` mal
   dimensionné ne se voit qu'en production, à la première troncature. Un alias
   nommé rend la précision explicite au point d'usage et uniforme dans tout le
   schéma.
"""

from __future__ import annotations

import enum
from typing import TypeVar

from sqlalchemy import Enum as SqlEnum, Numeric

_E = TypeVar("_E", bound=enum.Enum)


def sql_enum(enum_cls: type[_E], name: str) -> SqlEnum:
    """
    Construit un type ENUM PostgreSQL persistant les *valeurs* de l'enum Python.

    Sans `values_callable`, SQLAlchemy stocke `member.name`. Avec, il stocke
    `member.value` — ce que lisent les CheckConstraint SQL, les exports et le
    frontend. À utiliser systématiquement, sans exception.
    """
    return SqlEnum(
        enum_cls,
        name=name,
        values_callable=lambda cls: [member.value for member in cls],
    )


# Montants monétaires. 4 décimales et non 2 : une conversion de devise exacte
# (100.00 USD -> 94.2137 EUR), un prix unitaire de titre et une devise à 3
# décimales (BHD, KWD) ne tiennent pas sur 2. L'arrondi à l'unité mineure de la
# devise est une décision de présentation, pas de stockage — arrondir en base
# rendrait l'invariant de partie double (somme des jambes = 0) infaisable dès
# qu'une transaction est libellée dans une autre devise.
Money = Numeric(18, 4)

# Taux annuels et pourcentages exprimés en décimal (0.017000 = 1,70 %).
# Décimal et non pourcentage entier : évite la division par 100 partout, et un
# taux d'usure ou un TAEG se compare directement.
Rate = Numeric(9, 6)

# Quantités de titres. 8 décimales pour couvrir les fractions d'UC en
# assurance-vie et les cryptoactifs ; 24 chiffres au total pour ne jamais
# tronquer une position exprimée en unités de compte à faible valeur.
Quantity = Numeric(24, 8)

# Parts et quotités (0.5 = 50 %). 5 décimales : une quotité d'assurance
# emprunteur ou une part d'indivision se fixe au centième de pourcent près.
Share = Numeric(6, 5)

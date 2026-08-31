# Modèle de données

Carte du domaine et liste des invariants. Les justifications de conception sont
dans les docstrings de chaque module — ce fichier ne les répète pas, il dit où
regarder.

## Organisation

| Module | Tables | Rôle |
|---|---|---|
| `types.py` | — | `sql_enum()` et alias `Numeric` (`Money`, `Rate`, `Quantity`, `Share`) |
| `mixins.py` | — | `PublicIdMixin`, `TimestampMixin`, `SoftDeleteMixin` |
| `institution.py` | `institutions` | Établissements financiers |
| `account.py` | `accounts`, `account_holders`, `account_overdrafts`, `account_balance_snapshots` | Comptes, titularité, découvert, arrêtés de solde |
| `interest.py` | `interest_terms`, `account_interest_rates` | Conventions de calcul, historique des taux, régime fiscal |
| `card.py` | `payment_cards`, `card_limits` | Cartes et plafonds à fenêtres glissantes |
| `loan.py` | `loans`, `loan_tranches`, `loan_insurances`, `loan_schedule_entries` | Prêts multi-lignes, assurance, échéancier |
| `investment.py` | `instruments`, `instrument_prices`, `holdings`, `trades`, `distributions` | Titres, positions, opérations, revenus |
| `transaction.py` | `transactions`, `postings`, `tags`, `transaction_tags`, `attachments` | Partie double, dates, statuts |
| `merchant.py` | `merchants` | Commerçants normalisés |
| `recurring.py` | `recurring_rules`, `recurring_posting_templates` | Récurrences et échéanciers prévisionnels |
| `fx.py` | `exchange_rates` | Taux de change de référence |
| `category.py` | `categories`, `category_groups` + traductions | Plan de classement |
| `user.py`, `profile.py`, `icon.py` | `users`, `user_profiles`, `icons` | Utilisateurs et référentiel d'icônes |

## Les trois règles à ne pas enfreindre

### 1. Un solde n'est jamais une colonne

Le solde d'un compte est la somme des `Posting.amount` qui le visent. Il n'existe
aucune colonne `balance` sur `Account`, et le capital restant dû d'un prêt est le
solde de son compte — pas un champ mis à jour à la main.

`AccountBalanceSnapshot` sert de point de reprise (performance) et de point de
rapprochement (valeur déclarée par l'utilisateur), pas de cache.

### 2. Une valeur dénormalisée est soit contrainte, soit datée

Aucun champ « mis à jour à la main à chaque opération ». Les seules
dénormalisations admises :

| Champ | Garantie |
|---|---|
| `transactions.gross_amount` | Recalculé par le trigger `trg_postings_balanced` |
| `holdings.quantity`, `holdings.average_cost` | Datés par `positions_as_of` |
| `recurring_rules.last_generated_on`, `next_occurrence_on` | Curseur explicite du moteur |
| `account_balance_snapshots.derived_gap` | Daté par `as_of_date` (trace de ce que l'utilisateur a vu) |

### 3. La somme des jambes d'une transaction vaut zéro

Convention : **débit positif, crédit négatif**. Le tableau complet et les
exemples sont en tête de `transaction.py`. Une jambe vise **exactement une**
cible parmi `account_id`, `category_id`, `holding_id`.

## Invariants et où ils sont appliqués

| Invariant | Mécanisme | Où |
|---|---|---|
| Somme des jambes = 0, ≥ 2 jambes | Trigger différé | `invariants.sql` §2 |
| Une seule cible par jambe | `CheckConstraint` (`num_nonnulls`) | `transaction.py` |
| Devise de la jambe = devise de la cible | Trigger différé | `invariants.sql` §4 |
| Catégorie privée réservée aux titulaires du compte | Trigger différé | `invariants.sql` §3 |
| Un seul rôle actif par (compte, utilisateur) | Index unique partiel | `account.py` |
| Périodes de validité sans chevauchement | `EXCLUDE USING gist` | `invariants.sql` §1 |
| Parts d'indivision totalisant 1 | Trigger différé | `invariants.sql` §5 |
| Valeurs d'enum persistées (pas les noms) | `sql_enum()` | `types.py` |

## Migrations

`alembic revision --autogenerate` produit les tables, colonnes,
`CheckConstraint`, `UniqueConstraint` et index — **y compris** les index partiels
déclarés avec `postgresql_where`.

Il ne produit **pas** les triggers, les contraintes `EXCLUDE` ni l'extension
`btree_gist`. Coller les blocs de **`migrations/sql/invariants.sql`** dans
`upgrade()` via `op.execute(...)`, et la section commentée en fin de fichier dans
`downgrade()`.

Les triggers sont `DEFERRABLE INITIALLY DEFERRED` : indispensable, puisqu'une
transaction s'écrit jambe par jambe et n'est équilibrée qu'à la dernière.

## Produits nationaux

`app/domain/products/` — catalogue déclaratif par pays. Les modèles ne
contiennent aucun `if country == "FR"` : la spécificité nationale est portée par
`country_code` + `product_code` et par des enums de convention qui listent les
cas français et étrangers côte à côte.

Un `product_code` inconnu du catalogue **ne bloque rien** : le compte porte
simplement ses propres `InterestTerms` et `AccountInterestRate`.

## Suppression d'un utilisateur

Refusée par la base (clés étrangères en `RESTRICT`), volontairement. La voie
normale est `app/services/user_anonymization.py`, qui vide les données
personnelles sans détruire l'historique d'un compte joint.

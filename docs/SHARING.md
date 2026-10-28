# Sharing Groups : architecture et décisions

> Source de vérité pour la construction des groupes de partage. `CONVENTIONS.md` reste la référence
> pour l'organisation générale du code ; ce document la complète pour le périmètre `sharing`
> (voir §3 pour les écarts à corriger dans `CONVENTIONS.md`).
>
> Dernière mise à jour : 28 octobre 2026 (lot 6 implémenté : départ d'un groupe à la fin du mois, règles dérivées sans
> le membre, clôture qui le fait passer `left`, `SETTLED` retiré ; décisions 55 à 63 intégrées).
> Ce qui est marqué 🎯, 🔶 ou ⛔ n'est pas implémenté.

**Légende**

| Marque | Sens                                            |
|--------|-------------------------------------------------|
| ✅     | Décidé **et** implémenté (commité, tests verts) |
| 🎯     | Décidé, **pas encore implémenté**               |
| 🔶     | Proposition de ma part, **à confirmer**         |
| ⛔     | Trou connu, à traiter                           |

---

## 1. Besoin fonctionnel

Un groupe de personnes (typiquement un couple sans compte joint) partage certaines dépenses.

- Chaque transaction appartient à **au plus un** groupe.
- Répartition : égalitaire (défaut), au prorata des revenus, ou manuelle (pourcentages).
- Tout changement de règles exige l' **unanimité des membres actifs**.
- Périodes de remboursement **mensuelles** : un mois calendaire, du 1er au dernier jour (années bissextiles incluses).
  La durée n'est pas configurable.
- Une période passée se **clôt à plusieurs** : les membres se remboursent hors de l'application (virement réel, de
  montant libre), le déclarent, puis tous confirment la clôture. Le reste dû est reporté à la période suivante ou
  abandonnée (§6.6).
- Les comptes personnels restent privés : un membre ne voit jamais les comptes d'un autre.

## 2. Principe directeur : la date d'une transaction décide de sa période

Toute transaction est datée. C'est la date qui détermine où elle se range.

1. Une dépense datée dans une période **non close** y est imputée.
2. Une dépense datée dans une période **déjà close** est imputée à la **première période non close**,
   en gardant sa date.
3. Une dépense datée **après toutes les périodes existantes** est acceptée, liée au groupe **sans période**, et
   comptabilisée quand la période qui la couvre est créée. Le front avertit l'utilisateur. 🎯
4. Une période close verrouille ses transactions **et** les allocations de revenu qu'elle compte (modification,
   suppression, déliage : 409 ; une allocation dans une période close ne peut être ni remplacée ni supprimée, et son
   revenu non plus).
5. Une période passée non close se **clôt dans l'ordre chronologique**, avec ses voisines, et seulement si elle est
   terminée (§6.6). Une dépense oubliée dans une période close est imputée à la première période non close.

Exemple de référence (scénario des utilisateurs A et B) :

- Août n'est pas clos, on est mi-septembre. Les dépenses et salaires datés d'août s'ajoutent à août,
  et changent son calcul.
- Les dépenses datées de septembre vont dans septembre.
- A et B se remboursent, puis closent août ensemble.
- Début octobre, A retrouve une dépense d'août : août est clos, elle est imputée à septembre (première période non
  close), avec sa date d'août.

## 3. Code : couches, nommage, écarts avec `CONVENTIONS.md`

### 3.1 Couches (inchangé)

`routers → services → repositories → models`, plus `domain` (pur) et `serializers`.

- Routers : HTTP uniquement, un appel de service.
- Services : orchestration, **seuls à `commit`**, un appel égale une transaction, renvoient des modèles Pydantic.
- Repositories : SQL, prédicats d'accès, options de chargement ; jamais de `commit` ni d'`HTTPException` ; `flush`
  autorisé.
- Domain : aucune I/O, n'importe ni `Session` ni `fastapi`.
- Heure injectée : `today: date` / `now: datetime`, valeur par défaut posée à la frontière du service.
- Pour le module sharing, le service importe le domaine sous `import app.domain.sharing as sharing_domain`.

### 3.2 Nommage observé dans le code sharing (à ajouter à `CONVENTIONS.md` §3)

| Préfixe / forme                                                               | Sens                                                                           | Exemples                                                               |
|-------------------------------------------------------------------------------|--------------------------------------------------------------------------------|------------------------------------------------------------------------|
| `add_*` (repository)                                                          | Crée l'entité, `db.add` + `flush`, la renvoie                                  | `add_sharing_group`, `add_income_allocation`                           |
| `pick_*` (domain)                                                             | Choisit un élément dans une collection en mémoire                              | `pick_current_terms`, `pick_booking_period`                            |
| `is_*` (domain)                                                               | Prédicat booléen en mémoire                                                    | `is_terms_stale`, `is_prorata_unavailable`                             |
| `covers_*` (domain)                                                           | Prédicat de couverture                                                         | `covers_member`                                                        |
| `resolve_*` (domain)                                                          | Applique un défaut ou une règle de résolution                                  | `resolve_zero_income_policy`                                           |
| `detach_*` (repository)                                                       | Retire une liaison en masse                                                    | `detach_group_transactions`                                            |
| `lock_*` (repository)                                                         | Prend un verrou `FOR UPDATE`                                                   | `lock_sharing_group`                                                   |
| `get_accessible_*` pluriel                                                    | Lot, tout ou rien (404 si un seul manque)                                      | `get_accessible_sharing_groups`                                        |
| `link_*` / `unlink_*` (services)                                              | Lie ou délie des transactions à un groupe                                      | `link_transactions_to_group`                                           |
| `suspend_*` / `cancel_*` / `release_*` (repository)                           | Change l'état d'une clôture ou libère ses périodes, sans `commit`              | `suspend_pending_closure`, `cancel_closure`, `release_closure_periods` |
| `confirm_*` / `declare_*` / `accept_*` / `withdraw_*` / `resume_*` (services) | Verbes de la clôture : chacun est une transaction et renvoie `SharingGroupOut` | `confirm_closure`, `declare_transfer`, `accept_transfer`               |

Autres règles confirmées :

- Un `PUT` remplace entièrement la ressource (`update_*`).
- Les ids publics (`public_id: UUID`) sortent seuls ; les membres sont identifiés par le `public_id` de leur **user**.
- Les schémas d'entrée portent `extra="forbid"`.
- Un champ requis ajouté à un schéma `*Out` doit être renseigné par son serializer : vérifier le point de construction.

### 3.3 Erreurs

| Exception           | HTTP | Usage dans sharing                                                                                                                                                                                                               |
|---------------------|------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `NotFoundError`     | 404  | Groupe, transaction ou allocation absents **ou inaccessibles**                                                                                                                                                                   |
| `ConflictError`     | 409  | État interdisant l'opération (groupe archivé, période close, pas de part, etc.)                                                                                                                                                  |
| `InvalidInputError` | 422  | Entrée bien formée mais contraire à une règle (devise, somme des poids, etc.)                                                                                                                                                    |
| `ForbiddenError`    | 403  | **Absent de `CONVENTIONS.md` §2** : utilisé quand le membre voit déjà le groupe (suppression réservée au créateur). Pas de fuite d'existence.                                                                                    |
| `LeaveBlockedError` | 409  | Sous-classe de `ConflictError` : départ refusé, des transactions datées après le mois du départ sont encore partagées. Le corps ajoute `expense_public_ids` et `income_public_ids` (gestionnaire dédié dans `app/api/errors.py`) |

### 3.4 Écarts constatés avec `CONVENTIONS.md`

| Point                                                                                                                                                                                                         | État                                                                                                          | Correction à faire                                                                              |
|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------|
| §2 : `ForbiddenError`                                                                                                                                                                                         | Utilisé, non documenté                                                                                        | L'ajouter avec la restriction ci-dessus                                                         |
| §3 : préfixes `add_`, `pick_`, `is_`, `covers_`, `resolve_`, `detach_`, `lock_`, `suspend_`, `cancel_`, `release_`, `confirm_`, `declare_`, `accept_`, `withdraw_`, `resume_`, `list_`, `remove_`, `request_` | Utilisés, non documentés                                                                                      | Ajouter le tableau §3.2                                                                         |
| §4 : accès                                                                                                                                                                                                    | Seul `can_access_sharing_group` est mentionné par l'esprit du doc                                             | Ajouter `can_view_group_transaction` et préciser qu'il **n'étend pas** `can_access_transaction` |
| §4 : « une transaction est accessible via ses jambes de compte »                                                                                                                                              | Vrai, mais une dépense partagée est **visible** (pas modifiable) par les membres actifs via `?sharing_group=` | Documenter la distinction *accès* / *vue de groupe*                                             |
| §1 : « time is injected »                                                                                                                                                                                     | Respecté                                                                                                      | Rien                                                                                            |
| Docstring de `access.py`                                                                                                                                                                                      | Renvoie à `docs/CONVENTIONS.md`                                                                               | Vérifier le chemin réel                                                                         |

Aucune décision de ce document ne contredit les règles de couches ni la règle « seuls les services commitent ».

## 4. Modèle de données

### 4.1 État actuel ✅

| Table                           | Rôle                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
|---------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `sharing_groups`                | public_id, name, currency, created_by_id (SET NULL), archived_at                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `sharing_group_members`         | Jamais supprimés. Statuts `invited` / `active` / `left`. Unique (group, user). `leaves_on` (date, nullable) : dernier jour du mois après lequel le membre part ; CHECK `ck_sharing_members_leaves_on_active` (renseigné seulement pour un membre `active`) ; vidé au passage à `left` (migration `4e8a1c6d9b53`)                                                                                                                                                                                                                                                                                                              |
| `sharing_terms`                 | Règles : status, split_mode, `zero_income_policy`, effective_from, `period_only`, `target_period_id`, proposed_by_id, decided_at. FK composite `fk_sharing_terms_target_period` `(group_id, target_period_id)` → `sharing_periods(group_id, id)`, `MATCH SIMPLE`, `ON DELETE SET NULL (target_period_id)`. Index partiels : un seul `pending` par groupe ; un seul `accepted` par (groupe, effective_from) parmi les règles de groupe (`NOT period_only`) ; un seul `accepted` par (groupe, effective_from) parmi les règles `period_only`                                                                                    |
| `sharing_terms_shares`          | Une ligne par membre : `weight` (manuel uniquement). `declared_income` a été **supprimée** (migration `e816f09e7640`) : une part `equal` ou `income_prorata` ne porte aucune valeur                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| `sharing_terms_votes`           | Un vote par (règles, membre)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `sharing_periods`               | starts_on / ends_on inclusifs, status `open` / `closed` / `settled` (**`settled` n'est plus écrit**, décision 54), `terms_id` (RESTRICT), `closure_id` (la clôture qui a réclamé la période : FK composite `fk_sharing_periods_closure` `(group_id, closure_id)` → `sharing_closures(group_id, id)`, `MATCH SIMPLE`, `ON DELETE SET NULL (closure_id)`, index partiel), exclusion anti-chevauchement (gist), unique (group, starts_on), unique (group, id)                                                                                                                                                                    |
| `sharing_period_balances`       | Snapshot de clôture, une ligne par membre : `paid`, `due`, `carried_in`, `settled` (reçu − envoyé), `carried_out_amount` (reporté), `waived_amount` (abandonné). Montants signés : > 0 = à recevoir. CHECK `ck_sharing_period_balances_residual` : `paid − due + carried_in − settled = carried_out + waived` ; CHECK `ck_sharing_period_balances_one_outcome` : `carried_out = 0 OR waived = 0`                                                                                                                                                                                                                              |
| `sharing_closures`              | La décision de clore un lot de périodes : public_id, group_id (CASCADE), status `pending` / `suspended` / `completed` / `cancelled`, `remainder_policy` `carry` / `waive`, created_by_id (membre, RESTRICT), created_at, decided_at. Unique (group, id). Index unique partiel `uq_sharing_closures_one_active` : **une seule clôture en cours** (`pending` ou `suspended`) par groupe                                                                                                                                                                                                                                         |
| `sharing_closure_confirmations` | Une ligne par (clôture, membre). Unique (closure, member)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| `sharing_settlements`           | Un virement déclaré par un débiteur pour une clôture : `closure_id` (CASCADE), membre source et cible, `suggested_amount`, `amount` (libre), `transferred_on` (date réelle sur les comptes bancaires), statuts `requested` / `awaiting_confirmation` / `confirmed` / `cancelled`, `from_account_id`, `to_account_id` (après acceptation), `transaction_id` (`ON DELETE SET NULL`, unique), CHECK `ck_sharing_settlements_account_when_active`. **Plusieurs virements par paire sont permis** : l'index unique par paire a disparu. `sharing_settlement_confirmations` a disparu : les confirmations sont celles de la clôture |
| `sharing_income_allocations`    | (groupe, membre, transaction de revenu, montant). Unique (groupe, transaction). `period_id` nullable, FK composite `fk_sharing_income_alloc_period` `(group_id, period_id)` → `sharing_periods(group_id, id)`, `MATCH SIMPLE`, `ON DELETE SET NULL (period_id)`, index partiel. **Renseigné à l'écriture** ✅ (`pick_booking_period` sur la date du revenu ; `NULL` après la dernière période, rattaché à la création d'une période)                                                                                                                                                                                          |
| `transactions`                  | `sharing_group_id` + `sharing_period_id` nullable. FK composite `fk_transactions_sharing_period` en `MATCH SIMPLE`, `ON DELETE SET NULL (sharing_period_id)`. CHECK `ck_transactions_sharing_expense_only` et `ck_transactions_sharing_period_needs_group` (pas de période sans groupe)                                                                                                                                                                                                                                                                                                                                       |
| `recurring_transactions`        | `sharing_group_id` (RESTRICT)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| `postings.attributed_to_id`     | **Source unique du payeur**, sur la jambe compte uniquement                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |

Migration `a6867d6f0175` ✅ (écrite à la main). Son downgrade est destructif : il détache (groupe et payeur) les dépenses
sans période.

Migration `e816f09e7640` ✅ (écrite à la main) : supprime `sharing_terms_shares.declared_income` et la CHECK
`ck_sharing_terms_shares_income`. Son downgrade est destructif : il recrée une colonne vide (les revenus figés sont
perdus ; l'ancien code lisait une règle `income_prorata` sans revenu comme un partage égal).

Migration « sharing terms target period » (`9ee8b990725f`) ✅ (écrite à la main) : ajoute `sharing_terms.period_only` et
`target_period_id` (FK composite `SET NULL (target_period_id)`), scinde l'index unique des règles acceptées en deux
(règles de groupe, règles `period_only`) et vise chaque proposition en attente sur la période ouverte qu'elle
commençait. Son downgrade annule les règles `period_only` (les périodes qui les utilisent continuent de les lire).

Migration « drop period length from sharing terms » (`9feedf9d0d7e`) ✅ : supprime `sharing_terms.period_unit`,
`period_count`, la CHECK `ck_sharing_terms_period_max_one_year` et le type enum `sharing_period_unit`. Son downgrade
les recrée et remet toutes les lignes au mois (seule valeur possible depuis la durée fixe).

Migration `044ef317e542` ✅ : supprime `sharing_periods.merged_count` (et sa CHECK). Son downgrade les recrée.

Migration `5b0e8c7a2d14` ✅ (écrite à la main) : crée `sharing_closures` et `sharing_closure_confirmations`, ajoute
`sharing_periods.closure_id` et `sharing_period_balances.carried_out_amount` / `waived_amount` (avec leurs deux CHECK),
rattache `sharing_settlements` à une clôture (`closure_id` remplace `period_id`), supprime
`sharing_settlement_confirmations` et l'index unique par paire. Elle **refuse de s'exécuter**, en upgrade comme en
downgrade, si `sharing_settlements` contient des lignes (c'était un modèle sans logique). Son downgrade est destructif
(clôtures et confirmations perdues).

Migration `7d2f4a9c1e38` ✅ (écrite à la main) : ajoute `sharing_settlements.transferred_on` (rempli depuis `created_at`
pour une ligne existante) et passe `transaction_id` en `ON DELETE SET NULL` : un règlement annulé laisse une transaction
ordinaire que ses titulaires peuvent supprimer. Son downgrade remet `RESTRICT` et supprime la colonne.

### 4.2 Évolutions

1. ❌ **Périodes fusionnées** : abandonné au lot 3 (`merged_count` supprimée, voir §6.5, décision 26).
2. ✅ **Période nullable** : `transactions.sharing_period_id` et `sharing_income_allocations.period_id` (voir §4.3).
3. ✅ **Revenus par période** : `period_id` renseigné à l'écriture ; le prorata se calcule sur les allocations de la
   période ; `declared_income` supprimée (voir §6.4).
4. ✅ **Règles par période** : `period_only`, `target_period_id` (voir §6.3).
5. ✅ **Règlements** : rattachés à une clôture (décision 41), l'index unique par paire est supprimé.
6. ⛔ **Option de départ** dans les règles : 🔶 forme exacte à définir (voir §6.8).

### 4.3 Période nullable ✅

Une dépense peut porter un groupe **sans** période : dépense datée après toutes les périodes, ou période future
supprimée (§6.5).

- FK composite en `MATCH SIMPLE` + CHECK « pas de période sans groupe » ✅.
- Suppression d'une période : `ON DELETE SET NULL (sharing_period_id)` (PostgreSQL ≥ 15, le projet est en **18.4**)
  remet la période à `NULL` **en base**, sans toucher au groupe. Un `SET NULL` sans liste de colonnes viderait aussi le
  groupe : à ne jamais utiliser ici. Vérifié sur PostgreSQL 16 et rendu correct par SQLAlchemy.
- Allocations de revenu : même FK, avec `period_id`. Le groupe y est `NOT NULL`, aucun CHECK nécessaire.
- Détachement d'un groupe (`detach_group_transactions`) : remet groupe, période et payeur à `NULL`.
- Lecture : une dépense sans période n'entre dans aucun solde ni dans aucune période. Elle reste visible dans
  `?sharing_group=`. 🔶 Le front l'affiche comme « en attente de période ».
- Rattachement : à la création d'une période, par la synchronisation (§6.5).
- Inchangés : exclusion gist, unique `(group, starts_on)`, unique `(group, id)`.
- Toujours ouvert : la contrainte « un seul `pending` par groupe » (§6.3).

## 5. Rôles et visibilité

- **Accès au groupe** : tout membre non `LEFT` (invités compris) voit le groupe. Un non-membre obtient 404.
- **Vue des dépenses du groupe** (`GET /api/transactions?sharing_group=`) : membres `ACTIVE` uniquement. Un invité
  obtient une liste vide ✅.
- `can_access_transaction` n'est **jamais étendu** : il alimente les analytics. Une dépense partagée n'apparaît donc pas
  dans la liste générale d'un non-titulaire ✅.
- **Masquage** ✅ : le compte d'une dépense partagée est masqué (`account = null`) pour un membre qui ne le détient pas.
  `paid_by_user_public_id` indique le payeur.
- **Virement de règlement** ✅ : chaque membre ne voit que son propre compte (`account` ou `counterparty_account` à
  `null` pour celui de l'autre), dans les transactions comme dans `closure.transfers`. `get_transaction`,
  `update_transaction` et `search_transactions` passent le spectateur au serializer : avant le lot 4-5, ils ne
  masquaient
  rien, même pour une dépense partagée.
- **Édition et suppression** : réservées aux titulaires du compte (404 sinon) ✅. Le virement d'un règlement non annulé
  est en plus **verrouillé** (409, §6.7).
- **Départ** ✅ : un membre `LEFT` n'a plus accès au groupe (404, décision 63). Un membre en départ (`leaves_on`) garde
  tous ses droits jusqu'à la clôture qui atteint son mois. Une opération qui fait partir son appelant (confirmation de
  clôture, acceptation du dernier virement) répond **204** : il ne peut plus lire le groupe.

## 6. Règles métier

### 6.1 Membres et invitations ✅

- Seuls les membres `ACTIVE` d'un groupe non archivé invitent.
- Un ancien membre (`LEFT`) peut être réinvité.
- À l'acceptation (étape 4) : le nouveau membre est couvert immédiatement.
    - Nouvelles règles **dérivées** (jamais modifiées en place : une ligne de règles peut servir à plusieurs périodes) :
      copie du mode, de la cadence, de la politique de revenu nul et des parts, plus une part neutre (equal et prorata :
      une part sans valeur ; manuel : poids 0).
    - Elles s'appliquent dès le début de la période ouverte, qui est rebasculée dessus.
    - Les règles acceptées à venir (qu'aucune période n'utilise) reçoivent la part neutre en place.
    - La proposition en attente est annulée (périmée).
- Un membre déjà couvert qui revient n'ajoute aucune règle.
- 🎯 Avec les périodes futures (§6.5), les règles dérivées doivent aussi être appliquées à **toutes les périodes
  futures** (voir « Propagation des règles »).
- Nouvelles règles **dérivées** (jamais modifiées en place : une ligne de règles peut servir à plusieurs périodes) :
  copie du mode, de la politique de revenu nul et des parts, plus une part neutre (equal et prorata : une part sans
  valeur ; manuel : poids 0).
- Elles s'appliquent dès le début de la période ouverte, et aussi aux **périodes ouvertes suivantes qui suivaient
  les mêmes règles** ✅ (sinon le nouveau membre n'aurait pas de part dans une période future déjà créée).

### 6.2 Répartition (`split_mode`)

| Mode             | Parts envoyées par le client                       | Calcul                                                        |
|------------------|----------------------------------------------------|---------------------------------------------------------------|
| `equal`          | Aucune (le serveur crée une part par membre actif) | Poids égaux                                                   |
| `income_prorata` | Aucune                                             | Proportionnel aux revenus alloués dans la période (voir §6.4) |
| `manual`         | `weight` par membre, somme = 100                   | Poids saisis                                                  |

- Les parts couvrent **exactement** les membres actifs.
- Plus-fort-reste (`allocate_total`) : les parts additionnent toujours le total, départage par id de membre.
- `declared_income` n'existe plus (colonne supprimée, migration `e816f09e7640`) ✅.

### 6.3 Règles (terms) : proposition, vote, application ✅

- Proposition par un membre `ACTIVE` d'un groupe non archivé ; le proposant vote `True` d'office.
- Un seul refus rejette ; tous les actifs d'accord acceptent ; les votes d'anciens membres sont ignorés.
- Verrou `FOR UPDATE` sur le groupe pour proposer, voter, répondre à une invitation, supprimer le groupe.
- Les services posent `today = today or date.today()` à leur frontière (bug corrigé : le router ne le passait pas).

**Les règles ciblent une période ✅ (lot 3).**

- `POST /groups/{id}/terms` : `target_period_public_id` (obligatoire), `split_mode`, `zero_income_policy` (prorata
  uniquement), `shares` (manuel uniquement). `apply_immediately` n'existe plus. La durée des périodes n'est pas une
  règle (§6.5).
- Cible inconnue ou d'un autre groupe : 404. Cible **close** : 409.
- Le type de règles est fixé à la proposition, d'après la date du jour :

| Cible                      | Type                          | Valent pour                                                        | `effective_from` |
|----------------------------|-------------------------------|--------------------------------------------------------------------|------------------|
| Période en cours ou future | Règles de groupe « depuis P » | P et **toutes les périodes ouvertes suivantes**, créées ou à venir | début de P       |
| Période passée non close   | `period_only`                 | cette période **seule** ; jamais les règles de référence du groupe | début de P       |

- Exemple (règles T1 depuis septembre ; périodes septembre, octobre, novembre) : T2 « depuis novembre » est acceptée,
  puis T3 « depuis octobre » : T2 est annulée ; septembre reste sur T1, octobre et novembre passent sur T3.
- **Remplacement** (décision 31) : à l'acceptation, des règles de groupe annulent les règles de groupe acceptées dont
  `effective_from` leur est **supérieur ou égal** ; des règles `period_only` annulent celles de la même période. Les
  deux
  familles ne se remplacent jamais entre elles (une règle `period_only` peut avoir la même date qu'une règle de groupe).
- **Un seul `pending` par groupe**, toutes cibles confondues (décision 29).
- **Proposition périmée** (annulée à la proposition suivante, refusée au vote : 409) quand sa cible a disparu (SET
  NULL),
  est close ou, pour des règles « depuis P », est terminée ; quand les parts ne couvrent plus les membres actifs ; ou
  quand un membre qui a payé dans une période gouvernée n'a pas de part. Ce dernier contrôle vaut aussi à la
  proposition (409), y compris pour une cible future.
- Lecture : `current_terms` = règles de groupe en vigueur aujourd'hui (jamais `period_only`) ; `upcoming_terms` =
  prochaines règles de groupe acceptées ; `pending_terms` ; chaque période se lit avec **ses** règles (`period.terms`).
- **Règles en vigueur à une date** : `pick_current_terms(terms, date)`. Elle sert aussi aux périodes créées (règles en
  vigueur à leur premier jour) et aux dépenses sans période (règles en vigueur à leur date) : décision 32.
- **Période de référence** de l'arrivée d'un membre : la période **courante** (`find_current_sharing_period`).
- ⛔ Un payeur `LEFT` sans part bloque les propositions qui gouvernent sa période : levé par le chantier de départ
  (§6.8).

### 6.4 Revenus et prorata ✅

Principe : **le prorata se calcule sur les revenus alloués dans chaque période**
(`sharing_income_allocations.period_id`),
jamais sur un instantané figé à la proposition.

- Une allocation relie (groupe, membre, transaction de revenu, montant). Un membre peut allouer zéro, un ou plusieurs
  revenus
  à un groupe (salaire, autres revenus) ; une seule allocation par (groupe, revenu). Le revenu est une transaction
  `INCOME`
  d'un compte du titulaire, dans la devise du groupe.
- **Plafond partagé** : la somme des allocations d'un revenu, **tous groupes et tous membres confondus**, ne dépasse pas
  le
  montant du revenu (422 à l'écriture). Un revenu alloué ne peut ni changer de `kind` ni descendre sous cette somme
  (409).
  Sa suppression supprime ses allocations (cascade).
- Co-titulaires d'un compte joint : un seul membre peut allouer un revenu à un groupe donné ; l'autre obtient 409.
- **Période d'une allocation** : `pick_booking_period` sur la date du revenu, comme une dépense (§6.5). Aucune période
  ouverte : 409. Revenu daté après la dernière période : `NULL`, il n'est compté nulle part et se rattache à la création
  de
  la période (`attach_orphan_income_allocations`).
- **Modifier la date d'un revenu** recalcule la période de **chacune** de ses allocations (tous les groupes). Si une
  allocation est dans une période close : 409 (remplacement ou suppression de l'allocation, modification ou suppression
  du
  revenu).
- Un revenu saisi après la fin d'une période non close compte dans cette période et **change son calcul**.
- **Parts `income_prorata`** : une ligne par membre actif, sans valeur. Les poids viennent des allocations de la
  période, à la
  lecture (`build_split_weights`). Le revenu d'un membre qui n'a pas de part est ignoré (chantier de départ, §6.8).
- **Aucun revenu dans la période** : proposer `income_prorata` reste permis ; les soldes sont ceux d'un partage égal et
  `prorata_unavailable = true`, **par période** ✅. Les membres choisissent alors : se rembourser à parts égales, ou ne
  pas se
  rembourser (§6.6).
- **`zero_income_policy`** (votée avec les règles ; `income_prorata` uniquement, 422 sinon), appliquée **par période**
  avec ses
  propres règles ✅ :
    - `reimburse` (défaut) : un membre sans revenu dans la période doit 0 ; ce qu'il paie est remboursé par les autres.
    - `exclude` : ce qu'il paie n'est pas compté dans le partage.
    - N'a d'effet que si le total des revenus de la période est > 0.
- **Concurrence** : les verrous se prennent toujours dans le même ordre, **groupe (s) par `group_id` croissant, puis
  ligne du revenu**. Deux allocations simultanées d'un même revenu vers deux groupes, ou une modification du revenu
  pendant une allocation, se sérialisent donc sans interblocage. ⛔ Risque résiduel inchangé : une allocation découverte
  sous verrou vers un groupe non verrouillé par l'édition du revenu (fenêtre minuscule, §10.2 point 9). La suspension
  d'une clôture (§6.6) le subit comme les autres écritures.
- **Remboursements déjà effectués entre membres** ✅ : ils sont déduits à la clôture (`settled`, §6.6). Les soldes d'une
  période **ouverte** ne les déduisent pas : le virement n'existe qu'une fois déclaré dans une clôture.

### 6.5 Périodes ✅

**Durée fixe ✅ (décision 25).** Une période est un **mois calendaire** (du 1er au dernier jour, années bissextiles
incluses). Première période : le 1er du mois de création du groupe. Il n'existe plus ni `period_unit`, ni
`period_count`, ni changement de durée.

**Pas de fusion ✅ (décision 26).** Les périodes passées non closes restent **ouvertes** jusqu'à leur clôture (§6.6) ;
il peut y en avoir plusieurs. Chacune a ses soldes calculés en direct et peut avoir ses propres règles (`period_only`,
§6.3). La fusion (`merged_count`, `plan_period_merge`, `merge_planned_on`) est abandonnée.

**Création automatique par Celery ✅.**

- Tâche planifiée `sharing.dispatch_period_sync` à **00:20 Europe/Paris** (après `recurrences.dispatch_due` à 00:10).
  Elle sélectionne les groupes non archivés dont aucune période ne couvre plus le jour, puis envoie une tâche
  `sharing.sync_periods` par groupe avec le même `today_iso`.
- `sync_sharing_periods` (service, sous le verrou du groupe) : crée les périodes manquantes, chacune avec les règles en
  vigueur à son premier jour, et rattache ce qui attendait. Idempotent : un rejeu, un retry (`OperationalError`) ou un
  jour manqué sont sans danger. Il ne **ferme** et ne **règle** jamais rien.
- Après une longue panne, toutes les périodes manquantes sont créées d'un coup (une par mois).

**Création manuelle ✅.** `POST /groups/{id}/periods` `{count}` : membre `ACTIVE` d'un groupe non archivé, 1 à **24**
périodes à la fois. Rattrape d'abord les périodes manquantes. Mêmes règles qu'une période automatique.

**Rattachement ✅.** À la création d'une période, les dépenses du groupe sans période et les allocations sans période
dont la date est couverte par une période ouverte lui sont rattachées (une mise à jour par table).

**Suppression d'une période future ✅.** `DELETE /groups/{id}/periods/{period_public_id}` : possible **si et seulement
si** `starts_on > today`. Le statut et les règlements n'interdisent rien (une période qui n'a pas commencé ne peut être
ni close ni réglée). Les transactions et allocations liées restent dans le groupe, leur période repasse à `NULL` en
base ; elles se rattachent de nouveau si une période les couvre. Suppression par `delete()` Core (l'ORM tenterait de
mettre à `NULL` le `period_id` des règlements, colonne `NOT NULL`). La réponse est le groupe.

**Statistiques et clôture d'une période future.** Une période future affiche ses statistiques. Sa **clôture est
impossible** tant qu'elle n'est pas au moins **en cours** (ou antérieure) : une clôture suppose une date de fin passée.

**Imputation d'une dépense ✅** (`pick_booking_period`) :

| Date de la dépense                                      | Résultat                                                                                                        |
|---------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------|
| Dans une période non close (passée, en cours ou future) | Cette période                                                                                                   |
| Antérieure à la plus ancienne période non close         | La plus ancienne non close, date conservée                                                                      |
| Postérieure à toutes les périodes, ou dans un trou      | `None` : liée au **groupe**, période `NULL`, rattachée à la création de la période                              |
| Aucune période ouverte                                  | `ConflictError`. Impossible en régime normal : toute clôture crée d'abord les périodes manquantes (décision 51) |

Le payeur doit avoir une part dans les règles de la période, ou, sans période, dans les règles de groupe en vigueur à
la date de la dépense (`pick_current_terms(group.terms, booked_on)`). Ces règles couvrent toujours exactement les
membres actifs (§6.2). Non bloquant ; le seul risque résiduel est un payeur devenu `LEFT` avant le rattachement (§6.8).

**Lecture ✅.**

- `SharingGroupOut.periods` : **toutes** les périodes du groupe (ouvertes et closes), de la plus ancienne à la plus
  lointaine. Le statut est dans `SharingPeriodOut`. Le front en déduit les périodes à clore (`status = open` et
  `ends_on < today`) ; il n'y a plus de `periods_awaiting_closure`.
- `current_period_public_id` : la période qui couvre aujourd'hui (`null` si aucune, jamais d'objet). `current_period` et
  `open_periods` n'existent plus.
- Une période **ouverte** est lue avec **ses** règles, ses revenus et ses paiements en direct, plus le report
  (`carried_in`) de la période close qui la précède. Une période **close** est lue dans son **snapshot** (`due`
  compris) :
  plus rien n'est recalculé.
- `closure_public_id` sur chaque période réclamée par une clôture ; `closure` : la clôture en cours (§6.6) ;
  `GET /closures` : l'historique (§7.4).
- Le coût d'une lecture est constant en nombre de requêtes : 23 pour un groupe d'une période comme pour 49 (mesuré
  dans un banc d'essai sans authentification, donc à titre indicatif).

### 6.6 Clôture ✅

**Principe.** Une période passée se clôt quand les membres se sont remboursés, ou ont décidé de ne pas le faire, **et**
décident de la clore. Jamais d'office, jamais unilatéralement. La clôture se fait **après** le virement réel :
l'application retranscrit un acte déjà fait (décisions 36 et 38).

**Une clôture** (`sharing_closures`) porte un **lot de périodes** et une politique du reste. Elle est **unanime** : elle
se termine quand tous les membres actifs ont confirmé et que chaque virement déclaré a le compte qui l'a reçu. Il n'y
en a qu'une en cours par groupe (index unique partiel).

**Lot de périodes** (décision 37). Les plus anciennes périodes ouvertes du groupe, **sans trou**, chacune **terminée**
(`ends_on < today` : le jour de fin n'est pas « terminé »). Les périodes closes forment donc toujours un préfixe, ce
qui garde `pick_booking_period` juste (sinon une dépense datée dans une période close au milieu n'aurait plus de
période et attendrait indéfiniment). Exemple : juin, juillet et août ouverts, on est le 15 septembre. Demander {août}
seul est refusé (409) ; {juin}, {juin, juillet} ou {juin, juillet, août} sont acceptés. La période en cours et les
périodes futures ne se closent jamais. Une période déjà close ou d'un autre groupe : 409 ou 404.

**Clôture et départ** ✅ (décisions 62 et 63). Avec `carry`, une clôture entièrement confirmée n'aboutit pas tant qu'un
membre dont le départ est atteint (`leaves_on` ≤ dernier jour du lot) a un résiduel non nul après les virements (aucune
tolérance, décision 53). `waive` ne bloque rien. `SharingClosureOut.unsettled_departure_user_public_ids` nomme
ces membres tant que la clôture est en cours. À l'achèvement, ils passent `left` (`left_at` = `now`, `leaves_on`
vidé). Un lot qui couvre aussi des mois après son départ le fait partir quand même : il n'y a pas de part, son
résiduel suit la chaîne.

**Cycle de vie.**

| Statut      | Sens                                                                                                        |
|-------------|-------------------------------------------------------------------------------------------------------------|
| `pending`   | En attente des confirmations et des comptes cibles                                                          |
| `suspended` | Une écriture a changé le solde d'une période du lot : plus aucune confirmation ; un membre actif la reprend |
| `completed` | Périodes closes, snapshot écrit                                                                             |
| `cancelled` | Abandonnée : périodes libérées, virements annulés                                                           |

- **Création** (`create_closure`) : périodes, `remainder_policy` (`carry` par défaut ou `waive`), virements du créateur
  (§6.7). Le créateur confirme d'office : un groupe d'un seul membre est clos immédiatement. Confirmer deux fois ne
  change rien. Un membre non `ACTIVE` obtient 409 ; un étranger au groupe, 404.
- **Politique du reste** (décision 39) : choisie à la création, non modifiable (on annule et on recrée), couverte par
  l'unanimité. Elle s'applique au résiduel de la dernière période, même sans aucun virement.

**Calcul : chaînage** (décision 40). Montants signés (> 0 : à recevoir). Pour chaque période du lot, de la plus ancienne
à la plus récente : `net = paid − due + carried_in`, `residual = net − settled`. Le résiduel de chaque période alimente
le `carried_in` de la suivante. Les virements s'attachent à la **dernière** période. Le résiduel de la dernière est
**reporté** (`carry` : `carried_out`, qui devient le `carried_in` de la période suivante) ou **abandonné** (`waive` :
`waived`). L'abandon ne s'applique jamais aux périodes intermédiaires. La somme des résiduels est toujours nulle.

Exemples :

- Bob doit 50, 120 et 30 sur trois périodes et vire 200 pour les trois : résiduels 50, 170, puis 200 − 200 = 0.
- Décision 35 : Alice doit 30 en juin, Bob 10 en juillet, Alice 20 en août, Bob 30 en septembre. La chaîne donne
  −30, −20, −40, −10 pour Alice ; un seul virement de 10 d'Alice à Bob ramène la dernière période à 0.
- Fraction : Bob doit 100 et vire 50. En `carry`, −50 est reporté (Bob doit encore 50 en septembre). En `waive`,
  les 50 sont abandonnés et septembre repart à zéro.
- Trop-versé : Bob doit 49,67 et vire 50. Résiduel +0,33 pour Bob : en `carry`, report positif ; en `waive`, abandonné.
- Sans virement : tout le solde est reporté ou abandonné par décision unanime (par exemple 10 € que personne ne veut
  virer).

**Finalisation** (sous le verrou du groupe) :

1. crée les périodes manquantes (décision 51) et rattache ce qui attendait ;
2. vérifie que le lot est toujours les plus anciennes périodes ouvertes, sans trou, terminées ;
3. écrit un snapshot par période et par membre (`paid`, `due`, `carried_in`, `settled`, `carried_out`, `waived`) ;
4. passe les périodes à `closed` (`closed_at`) ;
5. passe les règlements acceptés à `confirmed` ;
6. passe la clôture à `completed` (`decided_at`) ;
7. annule les règles en attente dont la cible est close.

Les dépenses et allocations des périodes closes sont verrouillées (409, déjà en place). Une dépense oubliée datée d'une
période close est imputée à la première période ouverte. Le report s'affiche en direct dans la période suivante.

**Suspension** (décision 46). Quand la clôture est `pending`, toute écriture qui change le solde d'une période du lot la
suspend et efface les confirmations ; les virements déjà acceptés restent, leurs transactions restent verrouillées.
Écritures concernées : dépense créée, supprimée, liée ou déliée ; dépense modifiée **si** son groupe, sa période, sa
nature, son payeur ou ses montants changent (un libellé ou une catégorie ne suspendent pas) ; allocation de revenu
créée, modifiée (montant ou période) ou retirée, même hors prorata ; règles acceptées pour une période du lot. Une
écriture dans une période non couverte ne change rien. Le front lit `closure.status` et `closure.period_public_ids` pour
**avertir avant l'envoi** qu'une transaction datée dans le lot suspendra la clôture.

**Reprise** (`POST …/resume`). Tout membre actif remet une clôture suspendue en `pending`, sur les soldes recalculés.
Elle **ne vaut pas confirmation** : tous confirment à nouveau.

**Annulation.** Tout membre actif, tant que la clôture n'est pas décidée (`pending` ou `suspended`) : les périodes sont
libérées et les virements `cancelled` (décision 48).

**Nouveau membre** (décision 47). Accepter une invitation annule la clôture en cours : elle avait été décidée sans lui.
Refuser une invitation ne change rien.

**Hors périmètre.** Une tolérance sous laquelle aucun virement n'est suggéré (décision 53) ; la suppression de `SETTLED`
(décision 54).

### 6.7 Virements de règlement ✅

Un virement est **déclaré** par un débiteur, dans une clôture, après l'avoir fait hors de l'application.

- **Déclaration** (`POST …/transfers`, ou `transfers` à la création de la clôture) : membre destinataire
  (`to_user_public_id`), compte source du débiteur (`from_account_public_id`, un compte qu'il détient), `amount`
  (> 0, 2 décimales au plus, **libre**), `transferred_on` (la date réelle sur les comptes bancaires, jamais dans le
  futur : 422).
    - Seul un membre qui **doit** (résiduel < 0 après les virements déjà déclarés) déclare, vers un membre à qui l'on
      doit (résiduel > 0) : 409 sinon. Un débiteur qui a déjà trop versé ne déclare plus.
    - `suggested_amount` = le plus petit de ce que le débiteur doit et de ce que le créditeur doit recevoir, au moment
      de
      la déclaration. Le montant déclaré peut s'en écarter (arrondi, fraction, trop-versé).
    - Plusieurs virements d'une même paire sont permis.
    - Les confirmations des autres membres sont effacées ; le déclarant, qui sait ce qu'il déclare, confirme (décision
      45).
- **Acceptation** (`POST …/transfers/{id}/accept`) : seul le destinataire, avec un compte qu'il détient et qui diffère
  du
  compte source (409). Elle crée une transaction `TRANSFER` **non partagée** : libellé `Settlement – {nom du groupe}`,
  description `Periods 2026-09, 2026-10`, date `transferred_on`, devise du groupe, deux jambes (source négative, cible
  positive). Statut `awaiting_confirmation`. Elle vaut sa confirmation de la clôture.
- **Retrait** (`DELETE …/transfers/{id}`) : le déclarant seul, tant que le compte cible n'est pas choisi (`requested`).
  Les confirmations sont effacées.
- **Un virement couvre toutes les périodes du lot** : une seule transaction pour le lot, le suivi se fait par la clôture
  (ses `period_public_ids`) (décision 41).
- **Finalisation** : les virements acceptés passent à `confirmed` (`confirmed_at`).
- **Annulation de la clôture** : tous les virements passent à `cancelled`. Un virement déjà accepté **reste une
  transaction
  ordinaire** : c'est un acte réel. Le lien reste tant que la transaction existe et se vide à sa suppression
  (`SET NULL`).
- **Verrou** : un virement dont le règlement n'est pas `cancelled` ne se modifie ni ne se supprime : 409, même après la
  clôture. `TransactionOut.sharing_settlement_public_id` l'indique.
- **Masquage** : chaque membre ne voit que son compte (§5). Dans `closure.transfers`, `from_account` n'est vu que par
  le débiteur et `to_account` que par le créditeur.
- **Trois membres ou plus** (décision 43) : `build_suggested_transfers` apparie le plus gros débiteur avec le plus gros
  créditeur, départage par id de membre (au plus n − 1 virements, résultat stable). Tests de propriété sur 200 cas :
  somme nulle, au plus n − 1 virements, déterminisme. La clôture exige que chaque débiteur déclare son virement (ou
  que tous décident de reporter ou d'abandonner) et que tous reconfirment après chaque déclaration.
- ⛔ Non vérifié, comme pour toutes les transactions existantes : que les comptes soient actifs et de la devise du
  groupe.

### 6.8 Départ d'un membre ✅

Principe (décision 55) : un membre ne part pas sur-le-champ. Il **demande** à partir et reste `active`, avec tous ses
droits, jusqu'à la clôture qui atteint le dernier jour du mois de sa demande (`leaves_on`). Les périodes **suivantes**
tournent déjà sans lui. Il n'y a donc ni membre sorti avec un solde ouvert, ni payeur `left` dans une période ouverte.

Exemple. A, B et C en `equal`. Le 17 octobre, C demande à partir : `leaves_on = 2026-10-31`. Septembre et octobre
gardent
C (parts, clôture, virements). Les règles dérivées sans C commencent le 1er novembre. Quand la clôture d'octobre
aboutit, C passe `left` et le groupe disparaît pour lui (404).

**Demande** (`POST /groups/{id}/leave`, corps `{"successor_user_public_id": ...}` optionnel), sous verrou du groupe :

1. Contrôles : groupe non archivé, membre actif, pas déjà en départ, au moins un autre membre actif qui reste (hors
   membres déjà en départ, décision 60).
2. **Créateur** (décision 59) : il doit nommer un successeur, même s'il ne reste qu'un autre membre. Le successeur est
   un
   autre membre actif qui ne part pas (422 sinon). Un autre membre ne nomme personne (422). Le passage de flambeau
   (`created_by_id`) se fait **à la demande** ; annuler la demande ne rend pas le rôle.
3. **Bloquants** (décision 57) : 409 `LeaveBlockedError` s'il a des dépenses payées ou des revenus alloués au groupe
   datés après le dernier jour du mois, avec leurs `public_id` (`expense_public_ids`, `income_public_ids`) pour que le
   client propose de les délier (`POST /transactions/unlink`, `DELETE /income-allocations/{id}`).
4. La proposition de règles en attente est annulée.
5. **Règles** (décision 56) : les règles acceptées à effet futur que nulle période n'utilise perdent sa part **sur
   place** ; sinon des règles dérivées sans lui, effectives le lendemain de `leaves_on`, sont créées et les périodes
   suivantes sont rattachées. En `manual`, son poids est redistribué au prorata, au centime, pour que la somme reste
   100 ; 409 si les autres n'ont plus aucun poids (il faut d'abord proposer de nouvelles règles).
6. `leaves_on` est posé ; la réponse est la vue du groupe.

**Effets pendant le mois** : aucune proposition de règles (décision 58, 409) ; ses dépenses et allocations après le
mois sont refusées (409, pas de part dans ces périodes) ; ce qui touche aux périodes du lot ne change pas.

**Annulation** (`DELETE /groups/{id}/leave`, décision 61) : possible jusqu'au dernier jour du mois de la demande
(inclus). Il revient avec une **part neutre** dans les règles qui suivent (en `manual`, poids 0 : le groupe doit
re-proposer des poids). Passé le mois, 409 : les périodes suivantes ont déjà tourné sans lui.

**Sortie** : voir §6.6 « Clôture et départ ». `SharingMemberOut.leaves_on` informe les autres membres.

Limite connue : modifier la date d'un revenu déjà alloué par le sortant pour la passer après son mois déplace
l'allocation dans une période où il n'a pas de part ; le prorata l'ignore, rien n'est bloqué.

### 6.9 Suppression et archivage d'un groupe

- Suppression ✅ : réservée au créateur (403 pour un autre membre actif, 404 pour un non-membre). Refusée (409) dès
  qu'une période est `CLOSED` : il faut alors **archiver**.
- Avant la suppression : allocations de revenu supprimées, transactions détachées (groupe, période **et payeur** remis à
  `NULL`), règles récurrentes détachées. Verrou `FOR UPDATE` sur le groupe.
- ⛔ Archivage : à implémenter. Un groupe archivé refuse invitations, propositions, votes, saisies et allocations. La
  tâche Celery des périodes ignore les groupes archivés. 🔶
- ⛔ Anonymisation d'un utilisateur : service à écrire (suggestion : `users.anonymized_at`).
- **Groupe avec une clôture en cours** ✅ : la suppression l'emporte avec ses règlements (`CASCADE`). Les transactions de
  virement déjà acceptées restent dans les comptes, comme des transactions ordinaires. Refusée (409) dès qu'une période
  est `closed`, comme avant.

### 6.10 Transactions partagées (écriture) ✅

- Seule une **dépense** (`EXPENSE`) porte un groupe (CHECK en base, 422 dans le schéma).
- Le payeur est l'utilisateur qui crée la dépense, écrit sur la jambe **compte** (`attributed_to_id`). La jambe
  catégorie n'en porte jamais.
- Garde-fous : membre `ACTIVE` d'un groupe non archivé, payeur ayant une part dans les règles de la période, devise du
  groupe.
- À la modification, le payeur est **conservé** si la dépense reste dans son groupe (un co-titulaire qui édite ne
  devient pas payeur).
- Lien en lot : `POST /groups/{id}/transactions` et `POST /groups/{id}/transactions/unlink` (100 ids max, tout ou rien,
  idempotent ; une dépense d'un **autre** groupe est un 409). Déliage refusé si la période est close.
- Une dépense liée l'est à un seul groupe ; la déplacer exige de la délier d'abord.
- ⛔ Récurrences : `scheduling.py::_instantiate_transaction` doit copier groupe et période, et remplir
  `attributed_to_id`. Aujourd'hui il copie `attributed_to_id` des `RecurringPosting` mais **pas** `sharing_group_id` ni
  `sharing_period_id` (vérifié dans le fichier fourni). À faire après le modèle de périodes.
- **Clôture** ✅ : écrire une dépense dans une période réclamée par une clôture en attente la suspend (§6.6). Une dépense
  datée dans une période close est imputée à la première période ouverte. Le virement d'un règlement est verrouillé
  (§6.7).

## 7. API

### 7.1 Existant ✅ (préfixe `/api/sharing`)

| Méthode      | Route                                                               | Rôle                                                                             |
|--------------|---------------------------------------------------------------------|----------------------------------------------------------------------------------|
| GET          | `/groups`                                                           | Liste                                                                            |
| POST         | `/groups`                                                           | Création                                                                         |
| GET          | `/groups/{id}`                                                      | Détail                                                                           |
| DELETE       | `/groups/{id}`                                                      | Suppression (créateur)                                                           |
| POST         | `/groups/{id}/members`                                              | Invitation                                                                       |
| PATCH        | `/groups/{id}/members/me`                                           | Accepter ou refuser                                                              |
| POST         | `/groups/{id}/terms`                                                | Proposer des règles                                                              |
| POST         | `/groups/{id}/terms/{terms_id}/votes`                               | Voter                                                                            |
| GET          | `/groups/{id}/income-allocations`                                   | Mes allocations                                                                  |
| PUT / DELETE | `/groups/{id}/income-allocations/{transaction_id}`                  | Créer/remplacer, retirer                                                         |
| POST         | `/groups/{id}/transactions`                                         | Lier des dépenses                                                                |
| POST         | `/groups/{id}/transactions/unlink`                                  | Délier                                                                           |
| POST         | `/groups/{id}/periods`                                              | Créer 1 à 24 périodes futures (membre actif)                                     |
| DELETE       | `/groups/{id}/periods/{period_id}`                                  | Supprimer une période qui n'a pas commencé (renvoie le groupe)                   |
| GET          | `/groups/{id}/closures`                                             | Historique des clôtures (en cours, terminées, annulées), la plus récente d'abord |
| POST         | `/groups/{id}/closures`                                             | Créer une clôture (201, renvoie le groupe)                                       |
| POST         | `/groups/{id}/closures/{closure_id}/confirmations`                  | Confirmer (201, sans effet si déjà confirmé)                                     |
| DELETE       | `/groups/{id}/closures/{closure_id}`                                | Annuler                                                                          |
| POST         | `/groups/{id}/closures/{closure_id}/resume`                         | Reprendre une clôture suspendue                                                  |
| POST         | `/groups/{id}/closures/{closure_id}/transfers`                      | Déclarer un virement (201)                                                       |
| POST         | `/groups/{id}/closures/{closure_id}/transfers/{transfer_id}/accept` | Accepter un virement : choisir son compte                                        |
| DELETE       | `/groups/{id}/closures/{closure_id}/transfers/{transfer_id}`        | Retirer un virement non accepté                                                  |

- `POST /groups/{id}/leave` ✅ (corps optionnel `{successor_user_public_id}`) : demande de départ ; renvoie
  `SharingGroupOut`. 409 `LeaveBlockedError` avec `expense_public_ids` et `income_public_ids`.
- `DELETE /groups/{id}/leave` ✅ : annule la demande, jusqu'à la fin du mois.
- `POST .../closures/{id}/confirmations` et `POST .../transfers/{id}/accept` ✅ : **204 sans corps** quand l'appel
  achève une clôture qui fait partir l'appelant.
- `SharingMemberOut.leaves_on` et `SharingClosureOut.unsettled_departure_user_public_ids` ✅.

Côté transactions : `sharing_group_public_id` à la création et au remplacement,
`GET /api/transactions?sharing_group=<uuid>`.

### 7.2 Contrat de `POST /groups/{id}/terms`

- `target_period_public_id` : obligatoire (période du groupe, non close).
- `equal` et `income_prorata` : aucune part ; `manual` : `shares = [{user_public_id, weight}]`.
- `zero_income_policy` : optionnel, `income_prorata` uniquement.
- Champs refusés (422, `extra: forbid`) : `period_unit`, `period_count`, `apply_immediately`.
- Sortie : `SharingTermsOut` n'expose plus `period_unit` ni `period_count`.

### 7.3 Prévu 🎯

Départ d'un groupe ; archivage.

### 7.4 Contrat des clôtures ✅

Tous les endpoints d'écriture renvoient `SharingGroupOut` (relu), sauf `GET /closures`.

- `POST /closures` : `period_public_ids` (au moins 1), `remainder_policy` (`carry` par défaut ou `waive`), `transfers`
  (optionnel : les virements **du créateur**, même forme que `POST …/transfers`). `extra: forbid`. 404 période inconnue
  ou d'un autre groupe ; 409 clôture déjà en cours, période non éligible (déjà close, non terminée, pas la plus
  ancienne), membre non actif ; 422 corps invalide, date de virement future. Tout ou rien : un virement refusé n'écrit
  aucune clôture.
- `POST …/transfers` : `to_user_public_id`, `from_account_public_id`, `amount`, `transferred_on`.
- `POST …/accept` : `to_account_public_id`.
- Sortie : `SharingGroupOut.closure` (la clôture en cours, ou `null`) et `GET /closures` (toutes) : `public_id`,
  `status`, `remainder_policy`, `created_by_public_id`, `created_at`, `decided_at`, `period_public_ids` (vide après
  annulation), `confirmations`, `residuals` (ce qui sera reporté ou abandonné : en direct tant que la clôture est en
  cours, lu dans le snapshot une fois terminée), `suggested_transfers` (en cours seulement), `transfers`.
- `SharingBalanceOut` porte `carried_out_amount` et `waived_amount` ; `SharingPeriodOut` porte `closure_public_id`.
- Une dépense ou un transfert dans `TransactionOut` : `sharing_settlement_public_id`.

## 8. Tests

- `tests/unit` (sans base), `tests/integration` (PostgreSQL réel, rollback par test), `tests/api` (TestClient).
- Fixtures `alice`, `bob`, `group` centralisées dans `tests/conftest.py` (`today = date(2026, 9, 15)`). Les copies
  locales des anciens fichiers sont à supprimer. Les helpers `make_user` / `make_account` dupliqués dans
  `test_sharing.py` sont à unifier avec `tests/factories.py`.
- Le schéma de test est créé par `Base.metadata.create_all` (pas par Alembic) : les contraintes ajoutées par migration à
  la main (CHECK, `MATCH SIMPLE`, `ON DELETE SET NULL (colonne)`) doivent **aussi** être déclarées dans les modèles,
  sinon les tests d'intégration ne les voient pas. ⛔ à garder en tête au lot 1.
- Toute règle d'accès se teste avec **deux groupes**.
- Chaque bug corrigé apporte son test.
- Les tests d'API (contrat HTTP de `sharing_group_public_id`, codes d'erreur des endpoints sharing) sont **à écrire** ⛔.
- Les tests de propriété (somme des parts, somme nulle des virements) sont à ajouter avec le calcul à trois membres ou
  plus.
- Lot 1 : tests de la suppression d'une période future (période repassée à `NULL`, groupe conservé), du rattachement
  à la création et de la propagation des règles.
- Fichiers du lot 1 : `tests/unit/test_sharing_periods.py` (domaine) et `tests/integration/test_sharing_periods.py`
  (création, suppression, rattachement, sélection et dispatch Celery). Toute date « courante » est **injectée**
  (`today=...`) : avec `date.today()` (octobre 2026), les périodes de septembre ne seraient plus « courantes ».
- Lot 2 : `tests/integration/test_sharing_income_allocations.py` couvre le plafond partagé entre groupes, la période des
  allocations (date, revenu oublié, revenu en attente puis rattaché, changement de date), le verrou d'une période close,
  et les soldes du prorata (poids asymétriques, revenu alloué plus tard, politique `exclude`).
  `tests/unit/test_sharing_income_shares.py`, `test_sharing_terms.py` et `test_sharing_member_cover.py` suivent le
  nouveau contrat (parts sans valeur, revenus injectés en paramètre).
- Un test hors du bundle peut figer l'ancien comportement (cas vécu : `test_sharing_member_cover.py`). Avant de retirer
  un champ ou une fonction, lancer un `git grep` sur `app` et `tests`.
- Lot 3 : `tests/unit/test_sharing_terms_targets.py` (fonctions de domaine des cibles) ; dans
  `tests/integration/test_sharing.py`, règles « depuis P », `period_only`, remplacement, péremption, payeurs ;
  `tests/unit/test_sharing_periods.py` : mois calendaire (février 2027, février 2028 bissextile).
- Un test qui appelle un service sans `today` utilise la vraie date : l'écrire de façon indépendante du jour.
- Lots 4 et 5 : `tests/unit/test_sharing_closures.py` (chaînage, résiduels, éligibilité des périodes, plan de virements,
  règles de statut et de direction ; la propriété « somme nulle, au plus n − 1 virements, déterministe » tourne sur 200
  graines) ; `tests/integration/test_sharing_closures.py` (création, confirmation, report, abandon, ordre, historique),
  `test_sharing_settlements.py` (virements : fraction, trop-versé, multi-périodes, trois membres, comptes, masquage,
  verrou, annulation) et `test_sharing_closure_suspension.py` (suspension, reprise, nouveau membre, suppression de
  groupe) ; `tests/sharing_views.py` (`current_period_of`, qui lit la période courante dans `periods`).
- Test de mutation : les tests ont été éprouvés en cassant volontairement des points clés (garde, signe, statut,
  masquage, point d'accroche de la suspension). Les mutants qui ont survécu ont chacun donné un test.
- Les tests de suspension doivent inclure le **déplacement d'une dépense vers** une période du lot, pas seulement hors
  d'elle.

## 9. Pièges connus (à ne pas reproduire)

- `EXISTS` non corrélé dans un prédicat d'accès : tout le monde voit tout. Utiliser `Relation.any(...)` ou corréler
  explicitement.
- Confusion **user id / member id** : les paiements sont groupés par user, les parts par membre. Convertir avant
  `build_balance_lines`.
- FK composite : aujourd'hui `MATCH FULL` (groupe et période toujours ensemble). Après la migration de §4.3
  (`MATCH SIMPLE` + CHECK), le groupe peut être seul, mais jamais la période seule. Pour **détacher**, remettre les deux
  à `NULL`.
- Pydantic v2 : un `datetime` non nul n'est pas accepté dans un champ `date`.
- Alembic autogenerate : ne détecte pas les CHECK ajoutés, ne crée pas `btree_gist`, ne supprime pas les types enum au
  downgrade, laisse des noms de FK à `None`. Migrations écrites à la main, avec noms explicites.
- Tests : `db.expire_all()` après ajout d'un membre ; les séquences ne sont pas annulées par le rollback.
- Remplacements de code : relire les vestiges (anciennes fonctions, `parametrize` perdu).
- Modifier une ligne de règles en place alors qu'une période l'utilise change son calcul : **dériver** de nouvelles
  règles.
- Supprimer une période avec `db.delete(period)` : l'ORM tenterait de mettre `period_id` à `NULL` sur ses règlements.
  Utiliser `delete_sharing_periods` (Core), puis `db.expunge` sur l'objet.
- `SET NULL` sans liste de colonnes sur la FK composite viderait aussi le groupe.
- Un test qui suppose « la dernière période » comme référence des règles figeait l'ancien comportement : la référence
  est la période courante.
- Verrous : toujours groupe (s) par `group_id` croissant, **puis** la ligne du revenu (`get_accessible_transactions(...,
  for_update=True)`), et relire sous verrou ce qui a pu changer
  (`db.expire(transaction, ["sharing_income_allocations"])`).
  Un ordre différent ouvre un risque d'interblocage.
- Retirer une colonne : d'abord retirer tout le code qui la lit ou l'écrit (chaque commit reste vert), la migration en
  dernier.
  Les tests créent le schéma par `create_all` : le modèle doit suivre la migration.
- Un `git grep` avec une regex à `lookahead` peut remonter des faux positifs : lire chaque ligne avant de conclure.
- Une FK **cyclique** (`sharing_terms.target_period_id` ↔ `sharing_periods.terms_id`) se déclare avec `use_alter=True`.
  Sur une base de test **persistante** dont le schéma est ancien, `drop_all` émet `DROP CONSTRAINT` et échoue : un reset
  du schéma de test (`DROP SCHEMA public CASCADE; CREATE SCHEMA public;`, base `*_test` uniquement) règle le problème.
- Deux FK entre les mêmes tables rendent `relationship()` ambiguë : `SharingPeriod.terms` porte
  `foreign_keys=[terms_id]`.
- Des règles `period_only` ont la date d'une règle de groupe : ne jamais les passer dans `pick_current_terms`,
  `pick_upcoming_terms` ni dans les remplacements de règles de groupe.
- Un diff avec des lignes sautées est source d'erreurs d'application : donner des fonctions entières.
- Une clôture **libre** casse `pick_booking_period` : une dépense datée dans une période close au milieu n'est ni dans
  une
  période ouverte ni antérieure à la première, donc `None`, et n'attendrait plus jamais. Le lot est un préfixe.
- Vider une collection puis y rajouter le même membre dans **le même flush** viole l'unicité (l'ORM insère avant de
  supprimer) : vider, `flush`, puis ajouter (`_reset_confirmations`).
- Une FK `RESTRICT` du règlement vers sa transaction faisait échouer la suppression du transfert d'un règlement annulé
  (500) : `ON DELETE SET NULL`, le verrou applicatif protégeant les règlements actifs.
- Une relation `viewonly` qui filtre un statut (`Transaction.sharing_settlement`) se déclare avec un `primaryjoin`
  callable et le membre d'enum, jamais un littéral de chaîne.
- Un ancien schéma de test contenant `sharing_settlement_confirmations` (supprimée des modèles) fait échouer
  `drop_all` :
  reset du schéma de test (`DROP SCHEMA public CASCADE; CREATE SCHEMA public;`, base `*_test` uniquement).
- Les écritures qui changent un solde appellent la suspension **après** le verrou du groupe que leur chemin prenait
  déjà ;
  ne pas la placer avant, sous peine de changer l'ordre des verrous.
- `get_transaction`, `update_transaction` et `search_transactions` doivent passer le spectateur au serializer, sans quoi
  le masquage des comptes ne s'applique pas.
- Un service qui renvoie le groupe après une écriture doit relire par `get_sharing_group` (pas de réutilisation d'objets
  expirés par le `commit`).
- Les poids `manual` sont des pourcentages de somme 100 : retirer une part exige de redistribuer (`allocate_total`),
  sinon la somme dérive.
- Remplacer les lignes de parts d'une règle par des copies des mêmes membres insère avant de supprimer et viole
  l'unicité (règle, membre) : modifier les lignes en place, ne supprimer que celle du sortant.
- Une opération qui achève une clôture peut faire passer **son appelant** à `left` : `get_accessible_sharing_group`
  l'exclut alors, et relire le groupe pour lui lèverait un 404 après un commit réussi. Le service renvoie `None` et la
  route répond 204 (`_group_view_unless_left`).
- Des règles qu'une période utilise ne se modifient jamais ; celles qu'aucune période n'utilise (`effective_from`
  après la période en cours) se modifient sur place.

## 10. Décisions

### 10.1 Tranchées ✅

| #  | Décision                                                                                                                                                                                                                                                                     | Où         |
|----|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|------------|
| 1  | Période **nullable** pour une dépense future                                                                                                                                                                                                                                 | §4.3       |
| 2  | ❌ Règles d'une période fusionnée (la fusion est abandonnée, décision 26)                                                                                                                                                                                                    | §6.5       |
| 3  | Création des périodes : tâche **Celery** basée sur la date, règles en vigueur au premier jour de chaque période                                                                                                                                                              | §6.5       |
| 4  | Création de périodes **futures** par l'utilisateur, en lot ; rattachement automatique des dépenses ; suppression possible sans perdre les liens                                                                                                                              | §6.5       |
| 5  | Suppression d'une période : possible **si et seulement si** `starts_on > today` (n'importe quelle période future) ; statut et règlement n'interdisent rien ; les transactions repassent à `period = NULL`                                                                    | §6.5       |
| 6  | ❌ Fusion des périodes passées non closes (abandonnée, décision 26)                                                                                                                                                                                                          | §6.5       |
| 7  | PostgreSQL **18.4** : `ON DELETE SET NULL (colonne)` disponible, détachement fait en base                                                                                                                                                                                    | §4.3       |
| 8  | ❌ Fusion et règlements (abandonnée avec la fusion ; le règlement multi-périodes est la décision 35)                                                                                                                                                                         | §6.7       |
| 9  | Remplacée par la décision 28 : des règles « depuis P » valent pour P et les périodes ouvertes suivantes                                                                                                                                                                      | §6.3       |
| 10 | Payeur d'une dépense sans période : **non bloquant** ; risque résiduel limité au départ d'un membre                                                                                                                                                                          | §6.5, §6.8 |
| 11 | ❌ Index unique des règlements restreint aux statuts non confirmés (supprimé avec la décision 41 : plusieurs virements par paire sont permis)                                                                                                                                | §4.1, §6.7 |
| 12 | ❌ À la fusion : demandes non confirmées annulées (abandonnée)                                                                                                                                                                                                               | §6.5       |
| 13 | `sharing_income_allocations.period_id` : FK composite `(group_id, period_id)`, `MATCH SIMPLE`, `SET NULL (period_id)`                                                                                                                                                        | §4.3       |
| 14 | Lot manuel de périodes : 1 à 24 à la fois                                                                                                                                                                                                                                    | §6.5       |
| 15 | Remplacée par la décision 31                                                                                                                                                                                                                                                 | §6.3       |
| 16 | Les règles se proposent contre une **période cible** ; la période courante reste la référence de l'arrivée d'un membre                                                                                                                                                       | §6.3       |
| 17 | Tâche des périodes à 00:20 Europe/Paris, groupes sélectionnés par requête, une tâche par groupe, idempotente                                                                                                                                                                 | §6.5       |
| 18 | `declared_income` **supprimée** de `sharing_terms_shares` (migration `e816f09e7640`) ; les parts `income_prorata` ne portent aucune valeur                                                                                                                                   | §4.1, §6.4 |
| 19 | Le prorata se calcule **par période**, sur les allocations de la période (`period_id`), avec les règles de la période                                                                                                                                                        | §6.4       |
| 20 | Plafond d'un revenu : la **somme** de ses allocations (tous groupes, tous membres) ne dépasse pas son montant ; un revenu ne peut descendre sous cette somme                                                                                                                 | §6.4       |
| 21 | Période d'une allocation : `pick_booking_period` sur la date du revenu ; `NULL` après la dernière période, rattachée à la création d'une période ; aucune période ouverte : 409                                                                                              | §6.4       |
| 22 | Une période close verrouille ses allocations et leur revenu (409) ; changer la date d'un revenu recalcule la période de chacune de ses allocations                                                                                                                           | §2, §6.4   |
| 23 | Ordre des verrous : groupe(s) croissants, puis ligne du revenu                                                                                                                                                                                                               | §6.4, §9   |
| 24 | `zero_income_policy` et `prorata_unavailable` se calculent par période, avec les règles propres à la période                                                                                                                                                                 | §6.4       |
| 25 | **Durée fixe** : une période est un mois calendaire (années bissextiles incluses) ; plus de `period_unit` ni `period_count`, migration `9feedf9d0d7e`                                                                                                                        | §6.5       |
| 26 | **Fusion abandonnée** : les périodes passées non closes restent ouvertes jusqu'à leur clôture ; `merged_count` supprimée, migration `044ef317e542`                                                                                                                           | §6.5       |
| 27 | Une proposition de règles **cible obligatoirement une période** (`target_period_public_id`) ; `apply_immediately` supprimé                                                                                                                                                   | §6.3       |
| 28 | Cible en cours ou future : règles de groupe « depuis P » (P et les périodes ouvertes suivantes) ; cible passée non close : règles `period_only` (cette période seule)                                                                                                        | §6.3       |
| 29 | Un seul `pending` par groupe, toutes cibles confondues                                                                                                                                                                                                                       | §6.3       |
| 30 | Proposition périmée : cible disparue, close ou terminée (« depuis P »), membres différents des parts, ou payeur d'une période gouvernée sans part                                                                                                                            | §6.3       |
| 31 | Des règles acceptées annulent les règles de groupe de date d'effet ≥ la leur ; des règles `period_only` annulent celles de la même période                                                                                                                                   | §6.3       |
| 32 | Une période créée et une dépense sans période suivent les règles de groupe en vigueur à leur date (`pick_current_terms(terms, date)`)                                                                                                                                        | §6.3, §6.5 |
| 33 | Les règles dérivées à l'arrivée d'un membre gouvernent aussi les périodes ouvertes suivantes qui suivaient les mêmes règles                                                                                                                                                  | §6.1       |
| 34 | Les services posent `today` par défaut à leur frontière (le router ne le passe pas)                                                                                                                                                                                          | §6.3       |
| 35 | ✅ Un règlement couvre **plusieurs périodes** : une clôture porte un lot de périodes, le virement s'attache à la dernière, les résiduels se chaînent (net par paire sur la somme des soldes, un seul virement)                                                               | §6.6, §6.7 |
| 36 | **Clôture = une demande portant un lot de périodes**, confirmée par **tous** les membres actifs ; le créateur confirme d'office ; une seule clôture en cours par groupe (index unique partiel)                                                                               | §6.6       |
| 37 | **Ordre chronologique obligatoire** : le lot est les plus anciennes périodes ouvertes, sans trou, chacune terminée (`ends_on < today`) ; la période en cours et les futures ne se closent jamais (garde `pick_booking_period` juste)                                         | §6.6       |
| 38 | La clôture **suit un virement réel** : le débiteur le déclare (compte source, montant libre, date réelle), le créditeur choisit son compte cible ; finalisée quand tous ont confirmé et que chaque virement a son compte ; une clôture sans virement est possible            | §6.6, §6.7 |
| 39 | **Politique du reste** choisie à la création et couverte par l'unanimité : `carry` (reporté) ou `waive` (abandonné), pour une fraction comme pour un trop-versé ; un report sans aucun virement est possible                                                                 | §6.6       |
| 40 | **Chaînage** : le résiduel de chaque période du lot alimente la suivante, les virements s'attachent à la dernière, seule la dernière subit la politique ; le snapshot porte `carried_out_amount`, `waived_amount` et la CHECK d'identité                                     | §4.1, §6.6 |
| 41 | Les règlements se rattachent à une **clôture** (`closure_id`) ; plusieurs virements par paire ; `sharing_settlement_confirmations` supprimée (confirmations au niveau de la clôture)                                                                                         | §4.1, §6.7 |
| 42 | La date du virement est celle **des comptes bancaires**, donnée à la déclaration (`transferred_on`)                                                                                                                                                                          | §6.7       |
| 43 | Direction : un débiteur vers un créditeur ; montant suggéré = le plus petit des deux ; plan glouton déterministe à trois membres ou plus                                                                                                                                     | §6.7       |
| 44 | Libellé `Settlement – {nom du groupe}`, description `Periods 2026-09, 2026-10`, sans traduction                                                                                                                                                                              | §6.7       |
| 45 | Déclarer ou retirer un virement efface les confirmations des autres ; le déclarant confirme ; l'acceptation par le créditeur vaut sa confirmation                                                                                                                            | §6.7       |
| 46 | **Suspension** : toute écriture qui change le solde d'une période du lot suspend la clôture en attente et efface les confirmations ; **reprise** par tout membre actif, qui ne vaut pas confirmation ; annulation possible en suspendu                                       | §6.6       |
| 47 | Un **nouveau membre** qui accepte annule la clôture en cours ; un refus d'invitation ne change rien                                                                                                                                                                          | §6.6       |
| 48 | **Annulation** : virements `cancelled`, périodes libérées ; un virement accepté reste une transaction ordinaire (lien conservé, `SET NULL` à sa suppression)                                                                                                                 | §6.6, §6.7 |
| 49 | Le virement d'un règlement non annulé est **verrouillé** (409) ; `sharing_settlement_public_id` dans `TransactionOut`                                                                                                                                                        | §6.7       |
| 50 | **Masquage** du compte de l'autre membre sur un virement de règlement ; le spectateur est passé à `get`, `update` et `search`                                                                                                                                                | §5         |
| 51 | **Aucune période ouverte** : la clôture crée d'abord les périodes manquantes, une période couvrant aujourd'hui existe donc toujours après une clôture ; aucune règle nouvelle                                                                                                | §6.5, §6.6 |
| 52 | **Lecture refondue** : `periods` (toutes), `current_period_public_id`, `closure`, `closure_public_id` par période, `GET /closures` ; une période close se lit dans son snapshot                                                                                              | §6.5, §7.4 |
| 53 | **Tolérance** (seuil sous lequel aucun virement n'est suggéré) : hors périmètre, idée gardée pour plus tard                                                                                                                                                                  | §6.6       |
| 54 | `SETTLED` retiré : valeur d'enum et `settled_at` supprimées, le type enum est recréé (migration `3c9e5b1d7a42`)                                                                                                                                                              | §4.1       |
| 55 | **Départ à la fin du mois** : `leaves_on` = dernier jour du mois de la demande ; le membre reste `active`, avec tous ses droits, jusqu'à la clôture qui atteint ce jour ; il passe alors `left` (`left_at`, `leaves_on` vidé)                                                | §6.8       |
| 56 | À la demande : règles dérivées sans lui dès le lendemain (règles à effet futur modifiées sur place, périodes suivantes rattachées) ; en `manual`, poids redistribué au prorata à 100 (409 s'il ne reste aucun poids) ; proposition en attente annulée                        | §6.8       |
| 57 | **Bloquants** : 409 `LeaveBlockedError` avec les ids des dépenses payées et des revenus alloués datés après le mois ; ses allocations de revenu après le mois sont refusées                                                                                                  | §6.8       |
| 58 | **Règles gelées** : aucune proposition tant qu'un membre est en départ                                                                                                                                                                                                       | §6.3, §6.8 |
| 59 | **Créateur** : il nomme un successeur à la demande (`successor_user_public_id`, même avec un seul autre membre) ; interdit aux autres ; le rôle ne revient pas si la demande est annulée                                                                                     | §6.8       |
| 60 | **Dernier membre** : demande refusée s'il ne reste aucun membre actif hors lui et hors membres déjà en départ                                                                                                                                                                | §6.8       |
| 61 | **Annulation** jusqu'au dernier jour du mois (inclus), part neutre dans les règles qui suivent (en `manual`, poids 0)                                                                                                                                                        | §6.8       |
| 62 | **Clôture et départ** : avec `carry`, une clôture entièrement confirmée attend tant qu'un membre dont le départ est atteint a un résiduel non nul (aucune tolérance) ; `waive` ne bloque rien ; à l'achèvement il passe `left` ; champ `unsettled_departure_user_public_ids` | §6.6, §6.8 |
| 63 | Après `left` : 404 sur le groupe ; l'opération qui le fait partir (confirmation, acceptation de virement) répond 204                                                                                                                                                         | §5, §6.8   |

### 10.2 Encore ouvertes 🔶

1. **`income_amount`** : ajouter le revenu alloué de chaque membre dans la période à `SharingBalanceOut` pour le
   front ? (§6.4)
2. **Indicateur d'automatisme** (`is_automatic`) sur les règles dérivées à l'acceptation d'une invitation et au
   départ d'un membre (§6.1, §6.8).
3. **Fusion** : à rediscuter, la décision 26 pouvant être revue (accumulation de périodes passées non closes). (§6.5)
4. **Tolérance** sur les virements suggérés (décision 53), qui servirait aussi à la condition « résiduel nul » d'un
   départ avec `carry` (décision 62).
5. **Comptes d'un virement** : vérifier qu'ils sont actifs et de la devise du groupe ? Aujourd'hui, comme partout dans
   l'application, non. (§6.7)
6. **Confirmations à trois membres ou plus** : déclarer un virement efface les confirmations de **tous** les autres. Les
   limiter aux membres concernés serait plus léger. (§6.7, décision 45)
7. **Risque résiduel de l'ordre des verrous** : une allocation de revenu découverte sous verrou vers un groupe que
   l'édition du revenu n'avait pas verrouillé. (§6.4)
8. **Départ et récurrences** (lot 7) : un modèle récurrent partagé du membre sortant doit entrer dans la liste des
   bloquants d'un départ. (§6.8)

## 11. Feuille de route révisée

| Lot | Contenu                                                                                                                                                                                                                                                                                                   | Dépend de   |
|-----|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-------------|
| 0   | Corrections : ✅ lecture sur `period.terms` ; ✅ `income_missing` = `prorata_unavailable` par période ; ⛔ payeur `LEFT` sans part (lot 6)                                                                                                                                                                | Rien        |
| 1   | ✅ **Modèle de périodes** : migration, création Celery et en lot, suppression d'une période future, rattachement, `pick_booking_period`. Reste hors lot : récurrences (lot 7)                                                                                                                             | Fait        |
| 2   | ✅ **Revenus par période et prorata recalculé** : `period_id` des allocations, plafond partagé, verrous, `declared_income` supprimée, `prorata_unavailable` et `exclude` par période                                                                                                                      | Lot 1       |
| 3   | ✅ **Règles par période** : cible obligatoire, règles « depuis P » et `period_only` ; ✅ durée fixe (mois calendaire) ; ✅ fusion abandonnée                                                                                                                                                              | Fait        |
| 4+5 | ✅ **Clôture manuelle avec snapshot et report, et virements** (lots fusionnés) : clôture unanime d'un lot chronologique, chaînage des résiduels, `carry` / `waive`, virements déclarés avec leur date réelle, calcul à trois membres ou plus, masquage du compte, verrou du virement, suspension, reprise | Fait        |
| 6   | ✅ **Départ d'un groupe** : `leaves_on`, règles dérivées sans le membre, bloquants nommés, passage de flambeau du créateur, annulation, clôture qui le fait passer `left`, 204 pour celui qui part                                                                                                        | Lot 4 et 5  |
| 7   | Récurrences partagées                                                                                                                                                                                                                                                                                     | Lot 1       |
| 8   | Archivage, anonymisation                                                                                                                                                                                                                                                                                  | Indépendant |
| 9   | Tests d'API, nettoyage des fixtures                                                                                                                                                                                                                                                                       | En continu  |

Découpage du lot 3 : (a) migration et modèle ; (b) domaine (cibles, péremption, remplacement) ; (c) services et
contrat ; fix de l'arrivée d'un membre ; durée fixe (3 commits) ; retrait de la fusion (2 commits).

## 12. Impact sur le code déjà livré

| Élément                                                                                                                                                                                                                             | État                                                                                                                                               |
|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------|
| `pick_booking_period`, `_resolve_shared_bookings`, `link_transactions_to_group`, `unlink_transactions_from_group`                                                                                                                   | ✅ adaptés (période `NULL`, règles de référence)                                                                                                   |
| `propose_sharing_terms`, `vote_on_sharing_terms`, `_cover_new_member`, `_settle_terms`                                                                                                                                              | ✅ période courante, propagation aux périodes futures                                                                                              |
| `serialize_sharing_period`, `serialize_sharing_group`                                                                                                                                                                               | ✅ règles et revenus propres à la période                                                                                                          |
| `load_income_totals`, `build_split_weights`, `build_excluded_member_ids`, `is_prorata_unavailable`                                                                                                                                  | ✅ revenus de la période en paramètre ; `income_reference_window` et `build_requested_shares` supprimées                                           |
| `resolve_terms_effective_from`, `allowed_terms_start_dates`, `is_terms_stale`, `cancel_stale_pending_terms`, `rebase_open_period`, `rebase_future_periods`, `pick_terms_for_new_period`, `supersede_upcoming_terms`                 | ✅ supprimées (remplacées par `is_terms_outdated`, `supersede_terms_from`, `rebase_governed_periods`, `pick_current_terms(terms, date)`)           |
| `update_income_allocation`, `delete_income_allocation`                                                                                                                                                                              | ✅ `period_id`, plafond partagé, verrou de période close, verrous                                                                                  |
| `scheduling.py::_instantiate_transaction`                                                                                                                                                                                           | ⛔ copier groupe, période et payeur (lot 7)                                                                                                        |
| Contrat `POST /terms`                                                                                                                                                                                                               | ✅ cible obligatoire, plus de durée ni `apply_immediately`                                                                                         |
| `plan_period_merge`, `_apply_period_merge`, `cancel_unconfirmed_settlements`, `move_period_content`                                                                                                                                 | ✅ supprimées avec la fusion                                                                                                                       |
| `serialize_sharing_period`, `serialize_sharing_group`                                                                                                                                                                               | ✅ lisent une période close dans son snapshot, le report en direct, `closure` ; `serialize_sharing_closures`, `serialize_sharing_transfer` ajoutés |
| `_serialize_groups`, `list_periods`                                                                                                                                                                                                 | ✅ chargent toutes les périodes et les clôtures ; `load_current_periods` supprimée                                                                 |
| `get_transaction`, `update_transaction`, `search_transactions`, `serialize_transaction`, `serialize_search_result`                                                                                                                  | ✅ passent le spectateur ; masquent les comptes d'un virement de règlement ; verrouillent le virement                                              |
| `create_transactions`, `update_transaction`, `delete_transaction`, `link_transactions_to_group`, `unlink_transactions_from_group`, `update_income_allocation`, `delete_income_allocation`, `_settle_terms`, `respond_to_invitation` | ✅ suspendent ou annulent la clôture concernée                                                                                                     |
| `SharingSettlementConfirmation`, `sharing_settlements.period_id`, `uq_sharing_settlements_active_pair`                                                                                                                              | ✅ supprimés (décision 41)                                                                                                                         |
| `app/worker/tasks.py::sync_group_periods`                                                                                                                                                                                           | ⛔ le message de log a trois placeholders pour deux arguments (reste de la fusion) : à corriger                                                    |

## 13. Bugs et nettoyages en suspens

- `find_latest_sharing_period` (plus grand `ends_on`) ne sert plus qu'à la création des périodes suivantes. Un
  `find_current_sharing_period` sert de référence aux règles. `load_current_periods` ne filtre pas le statut.
- Vérifier par `git grep` que l'option `periods` n'est plus utilisée dans `SHARING_GROUPS_DISPLAY_OPTIONS`.
- Commentaire de `SharingPeriodBalance` : un caractère accentué s'affiche mal dans l'export du bundle (probablement
  l'encodage PowerShell) : à confirmer sur le fichier source.
- `_complete_closure` reçoit `active_ids` sans le lire : paramètre à retirer.
- `update_transaction` est le seul chemin qui ne reçoit pas toujours le spectateur côté appelant : vérifier les
  appelants hors sharing.
- **Front** (géré par le propriétaire du projet) : lire le contrat des lots 4 à 6 — `current_period_public_id` et
  `periods` à la place de `current_period` et `open_periods` ; `closure` (statut, `period_public_ids`, confirmations,
  résiduels, virements suggérés, `transfers`, `unsettled_departure_user_public_ids`) ; `closure_public_id`,
  `carried_out_amount`, `waived_amount` ; `sharing_settlement_public_id` et comptes masqués dans les transactions ;
  `leaves_on` des membres ; `POST` et `DELETE /groups/{id}/leave` (409 avec ids bloquants) ; **204** sur
  `.../confirmations` et `.../accept` quand l'appelant a quitté le groupe ; plus de `settled_at` ni de statut
  `settled` ; ne plus lire `declared_income`, `period_unit`, `period_count`, `merged_count`, `merge_planned_on` ;
  le contrat de `POST /terms` (`target_period_public_id`, plus de `apply_immediately`).

Restent :

- `load_current_periods` ne filtre pas le statut ; `find_latest_sharing_period` (plus grand `ends_on`) ne sert plus qu'à
  la création des périodes suivantes. Un `find_current_sharing_period` sert de référence aux règles.
- Vérifier par `git grep` que l'option `periods` n'est plus utilisée dans `SHARING_GROUPS_DISPLAY_OPTIONS`.
- Commentaire de `SharingPeriodBalance` : un caractère accentué s'affiche mal dans l'export du bundle (probablement
  l'encodage PowerShell) : à confirmer sur le fichier source.
- Front : retirer `declared_income` ; remplacer le contrat de `POST /terms` (`target_period_public_id`, plus de
  `period_unit`, `period_count` ni `apply_immediately`) ; ne plus lire `period_unit`/`period_count` des règles, ni
  `merged_count`, `merge_planned_on` ; ajouter `prorata_unavailable`, `paid_by_user_public_id`,
  `sharing_income_allocations`, `open_periods` (plusieurs périodes passées non closes possibles), les endpoints de
  liaison et de périodes ; afficher la période réelle d'imputation et l'état « en attente de période » (dépense ou
  revenu) ; avertir qu'un changement de date d'un revenu peut changer le calcul du groupe.
- Nettoyage : `today` n'est plus lu dans `link_transactions_to_group`, `_resolve_shared_bookings`,
  `create_transactions` et `update_transaction` (paramètres à retirer après grep des appelants).
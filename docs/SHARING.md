# Sharing Groups : architecture et décisions

> Source de vérité pour la construction des groupes de partage. `CONVENTIONS.md` reste la référence
> pour l'organisation générale du code ; ce document la complète pour le périmètre `sharing`
> (voir §3 pour les écarts à corriger dans `CONVENTIONS.md`).
>
> Dernière mise à jour : 6 octobre 2026 (lot 3 implémenté : règles ciblées sur une période, durée de période fixée à
> un mois calendaire, fusion des périodes passées abandonnée ; décisions 25 à 35 intégrées).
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
- À la fin d'une période, les membres se remboursent par un virement d'équilibrage (montant libre,
  écart d'arrondi reporté, toutes les parties confirment).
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

| Préfixe / forme                  | Sens                                              | Exemples                                     |
|----------------------------------|---------------------------------------------------|----------------------------------------------|
| `add_*` (repository)             | Crée l'entité, `db.add` + `flush`, la renvoie     | `add_sharing_group`, `add_income_allocation` |
| `pick_*` (domain)                | Choisit un élément dans une collection en mémoire | `pick_current_terms`, `pick_booking_period`  |
| `is_*` (domain)                  | Prédicat booléen en mémoire                       | `is_terms_stale`, `is_prorata_unavailable`   |
| `covers_*` (domain)              | Prédicat de couverture                            | `covers_member`                              |
| `resolve_*` (domain)             | Applique un défaut ou une règle de résolution     | `resolve_zero_income_policy`                 |
| `detach_*` (repository)          | Retire une liaison en masse                       | `detach_group_transactions`                  |
| `lock_*` (repository)            | Prend un verrou `FOR UPDATE`                      | `lock_sharing_group`                         |
| `get_accessible_*` pluriel       | Lot, tout ou rien (404 si un seul manque)         | `get_accessible_sharing_groups`              |
| `link_*` / `unlink_*` (services) | Lie ou délie des transactions à un groupe         | `link_transactions_to_group`                 |

Autres règles confirmées :

- Un `PUT` remplace entièrement la ressource (`update_*`).
- Les ids publics (`public_id: UUID`) sortent seuls ; les membres sont identifiés par le `public_id` de leur **user**.
- Les schémas d'entrée portent `extra="forbid"`.
- Un champ requis ajouté à un schéma `*Out` doit être renseigné par son serializer : vérifier le point de construction.

### 3.3 Erreurs

| Exception           | HTTP | Usage dans sharing                                                                                                                            |
|---------------------|------|-----------------------------------------------------------------------------------------------------------------------------------------------|
| `NotFoundError`     | 404  | Groupe, transaction ou allocation absents **ou inaccessibles**                                                                                |
| `ConflictError`     | 409  | État interdisant l'opération (groupe archivé, période close, pas de part, etc.)                                                               |
| `InvalidInputError` | 422  | Entrée bien formée mais contraire à une règle (devise, somme des poids, etc.)                                                                 |
| `ForbiddenError`    | 403  | **Absent de `CONVENTIONS.md` §2** : utilisé quand le membre voit déjà le groupe (suppression réservée au créateur). Pas de fuite d'existence. |

### 3.4 Écarts constatés avec `CONVENTIONS.md`

| Point                                                                           | État                                                                                                          | Correction à faire                                                                              |
|---------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------|
| §2 : `ForbiddenError`                                                           | Utilisé, non documenté                                                                                        | L'ajouter avec la restriction ci-dessus                                                         |
| §3 : préfixes `add_`, `pick_`, `is_`, `covers_`, `resolve_`, `detach_`, `lock_` | Utilisés, non documentés                                                                                      | Ajouter le tableau §3.2                                                                         |
| §4 : accès                                                                      | Seul `can_access_sharing_group` est mentionné par l'esprit du doc                                             | Ajouter `can_view_group_transaction` et préciser qu'il **n'étend pas** `can_access_transaction` |
| §4 : « une transaction est accessible via ses jambes de compte »                | Vrai, mais une dépense partagée est **visible** (pas modifiable) par les membres actifs via `?sharing_group=` | Documenter la distinction *accès* / *vue de groupe*                                             |
| §1 : « time is injected »                                                       | Respecté                                                                                                      | Rien                                                                                            |
| Docstring de `access.py`                                                        | Renvoie à `docs/CONVENTIONS.md`                                                                               | Vérifier le chemin réel                                                                         |

Aucune décision de ce document ne contredit les règles de couches ni la règle « seuls les services commitent ».

## 4. Modèle de données

### 4.1 État actuel ✅

| Table                                   | Rôle                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
|-----------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `sharing_groups`                        | public_id, name, currency, created_by_id (SET NULL), archived_at                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| `sharing_group_members`                 | Jamais supprimés. Statuts `invited` / `active` / `left`. Unique (group, user)                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `sharing_terms`                         | Règles : status, split_mode, `zero_income_policy`, effective_from, `period_only`, `target_period_id`, proposed_by_id, decided_at. FK composite `fk_sharing_terms_target_period` `(group_id, target_period_id)` → `sharing_periods(group_id, id)`, `MATCH SIMPLE`, `ON DELETE SET NULL (target_period_id)`. Index partiels : un seul `pending` par groupe ; un seul `accepted` par (groupe, effective_from) parmi les règles de groupe (`NOT period_only`) ; un seul `accepted` par (groupe, effective_from) parmi les règles `period_only` |
| `sharing_terms_shares`                  | Une ligne par membre : `weight` (manuel uniquement). `declared_income` a été **supprimée** (migration `e816f09e7640`) : une part `equal` ou `income_prorata` ne porte aucune valeur                                                                                                                                                                                                                                                                                                                                                        |
| `sharing_terms_votes`                   | Un vote par (règles, membre)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| `sharing_periods`                       | starts_on / ends_on inclusifs, status `open` / `closed` / `settled`, `terms_id` (RESTRICT), exclusion anti-chevauchement (gist), unique (group, starts_on), unique (group, id)                                                                                                                                                                                                                                                                                                                                                             |
| `sharing_period_balances`               | Snapshot de clôture : paid, due, carried_in, settled                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| `sharing_settlements` (+ confirmations) | Modèle seul, aucune logique. `period_id` en RESTRICT. Statuts `requested` / `awaiting_confirmation` / `confirmed` / `cancelled`. Index unique partiel `uq_sharing_settlements_active_pair` sur (period, débiteur, créditeur), **restreint aux statuts non confirmés** (`requested`, `awaiting_confirmation`) : les règlements `confirmed` s'additionnent                                                                                                                                                                                   |
| `sharing_income_allocations`            | (groupe, membre, transaction de revenu, montant). Unique (groupe, transaction). `period_id` nullable, FK composite `fk_sharing_income_alloc_period` `(group_id, period_id)` → `sharing_periods(group_id, id)`, `MATCH SIMPLE`, `ON DELETE SET NULL (period_id)`, index partiel. **Renseigné à l'écriture** ✅ (`pick_booking_period` sur la date du revenu ; `NULL` après la dernière période, rattaché à la création d'une période)                                                                                                       |
| `transactions`                          | `sharing_group_id` + `sharing_period_id` nullable. FK composite `fk_transactions_sharing_period` en `MATCH SIMPLE`, `ON DELETE SET NULL (sharing_period_id)`. CHECK `ck_transactions_sharing_expense_only` et `ck_transactions_sharing_period_needs_group` (pas de période sans groupe)                                                                                                                                                                                                                                                    |
| `recurring_transactions`                | `sharing_group_id` (RESTRICT)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `postings.attributed_to_id`             | **Source unique du payeur**, sur la jambe compte uniquement                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |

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

### 4.2 Évolutions

1. ❌ **Périodes fusionnées** : abandonné au lot 3 (`merged_count` supprimée, voir §6.5, décision 26).
2. ✅ **Période nullable** : `transactions.sharing_period_id` et `sharing_income_allocations.period_id` (voir §4.3).
3. ✅ **Revenus par période** : `period_id` renseigné à l'écriture ; le prorata se calcule sur les allocations de la
   période ; `declared_income` supprimée (voir §6.4).
4. ✅ **Règles par période** : `period_only`, `target_period_id` (voir §6.3).
5. ✅ **Règlements** : l'index unique des règlements est restreint aux statuts non confirmés. Sa pertinence est à
   revoir avec le règlement multi-périodes (§6.7, lot 5).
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
- **Masquage** : le compte d'une dépense partagée est masqué (`account = null`) pour un membre qui ne le détient pas.
  `paid_by_user_public_id` indique le payeur ✅.
- **Édition et suppression** : réservées aux titulaires du compte (404 sinon) ✅.
- **Compte de contrepartie d'un virement de règlement** : à masquer aussi pour le non-titulaire ⛔ (voir §6.7).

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
  ligne du
  revenu**. Deux allocations simultanées d'un même revenu vers deux groupes, ou une modification du revenu pendant une
  allocation, se sérialisent donc sans interblocage. Risque résiduel : une allocation découverte sous verrou vers un
  groupe
  non verrouillé par l'édition du revenu (fenêtre minuscule, à revoir au lot 4).
- **Remboursements déjà effectués entre membres** : leur déduction dans les soldes d'une période non close relève du lot
  5 (`settled_by_member` est encore vide pour une période ouverte).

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

| Date de la dépense                                      | Résultat                                                                           |
|---------------------------------------------------------|------------------------------------------------------------------------------------|
| Dans une période non close (passée, en cours ou future) | Cette période                                                                      |
| Antérieure à la plus ancienne période non close         | La plus ancienne non close, date conservée                                         |
| Postérieure à toutes les périodes, ou dans un trou      | `None` : liée au **groupe**, période `NULL`, rattachée à la création de la période |
| Aucune période ouverte                                  | `ConflictError` (ne devrait plus arriver avec la tâche)                            |

Le payeur doit avoir une part dans les règles de la période, ou, sans période, dans les règles de groupe en vigueur à
la date de la dépense (`pick_current_terms(group.terms, booked_on)`). Ces règles couvrent toujours exactement les
membres actifs (§6.2). Non bloquant ; le seul risque résiduel est un payeur devenu `LEFT` avant le rattachement (§6.8).

**Lecture ✅.**

- `current_period` est lue avec **ses propres règles** (`period.terms`).
- `SharingGroupOut.open_periods` : les périodes non closes, de la plus ancienne à la plus lointaine. Le front en
  déduit les périodes à clore (celles dont `ends_on < today`).
- Le report (`carried_in`) d'une période close s'affiche dans la période suivante, en direct (lot 4).
- 🔶 `periods_awaiting_closure` dans `SharingGroupOut` : les périodes passées non closes, que le front affiche comme
  notification. Pas de notification côté serveur.

### 6.6 Clôture 🎯

- **Manuelle**, jamais planifiée.
- Une période se clôt lorsque les membres **se sont remboursés ET décident de la clore**. Pas de clôture unilatérale.
- 🔶 Mécanisme : une demande de clôture que **tous les membres actifs** confirment (même schéma que les confirmations de
  règlement). La demande n'est possible que si la période est échue et réglée.
- 🔶 « Réglée » : tous les soldes sont à zéro au résiduel d'arrondi près (écart reporté), ou les membres ont
  explicitement décidé de ne pas se rembourser (voir ci-dessous).
- À la clôture :
    1. snapshot dans `sharing_period_balances` (avec `period.terms`, politique `exclude` incluse) ;
    2. statut `CLOSED`, puis `SETTLED` quand tous les règlements sont confirmés ;
    3. l'écart d'arrondi (`net - settled`) devient le `carried_in` de la période suivante ;
    4. la proposition en attente ciblant la période est annulée ;
    5. les dépenses de la période sont verrouillées.
- **« Ne pas se rembourser »** : ce n'est pas un mode de partage. C'est une décision de règlement à l'échéance (« solder
  sans virement »), confirmée par tous, qui met les résiduels à zéro sans écrire de transaction. 🔶 à confirmer.
- Plusieurs périodes passées peuvent rester ouvertes en même temps (la fusion n'existe plus). 🔶 L'ordre de clôture
  (chronologique obligatoire ou libre) et son lien avec un règlement qui couvre plusieurs périodes (§6.7) sont à
  décider au lot 4 (décisions ouvertes).

### 6.7 Règlements (virements d'équilibrage) 🎯

- Le **débiteur** crée la demande avec son compte source (`from_account_id`).
- Le **créditeur** choisit son compte cible (`to_account_id`). Cela génère un virement `TRANSFER` **non partagé**.
- Le montant est libre (`amount` peut différer de `suggested_amount`). Les écarts sont reportés.
- **Tous les membres actifs confirment.**
- **Un règlement peut couvrir plusieurs périodes non closes** 🎯 (décision 35). Exemple : Alice doit 30 à Bob en juin,
  Bob doit 10 à Alice en juillet, Alice doit 20 à Bob en août, Bob doit 30 à Alice en septembre. Aucun virement réel
  n'a eu lieu. Au total, Alice doit 50 et Bob doit 40 : Alice doit **10** à Bob. Un seul virement de 10, noté comme
  transféré, règle les quatre périodes ; Bob choisit ensuite, dans l'application, le compte sur lequel il l'a reçu. Le
  montant se calcule comme un **net par paire sur la somme des soldes des périodes choisies** (jamais période par
  période).
- ⛔ À modéliser (lot 5) : aujourd'hui `sharing_settlements.period_id` est unique (RESTRICT) et un index unique porte sur
  (période, débiteur, créditeur) hors `cancelled`. Un règlement multi-périodes demande une liaison règlement ↔
  périodes (ou un règlement par période avec un seul virement) et une règle d'unicité adaptée.
- Une demande de règlement exige une période **échue** (pas de règlement sur une période future ou en cours). 🔶
- Le compte de contrepartie du virement est **masqué** pour qui ne le détient pas (A ne voit pas le compte de B).
  `serialize_transaction` expose aujourd'hui `counterparty_account` sans masque ⛔.
- Le virement lié à un règlement est **verrouillé** en modification et suppression : 409, pas 500 (`transaction_id` est
  `RESTRICT`) ⛔.
- ⛔ **Trois membres ou plus** : le calcul des virements suggérés doit être défini et déterministe. 🔶 Proposition :
  appariement glouton du plus gros débiteur avec le plus gros créditeur, départage par id de membre, ce qui minimise le
  nombre de virements dans la plupart des cas et garantit un résultat stable. À valider avec des tests de propriété
  (somme nulle, nombre de virements ≤ n − 1).

### 6.8 Départ d'un membre ⛔ (chantier complexe, assumé)

Décisions de principe :

- Un **verrou** protège le départ d'un membre qui a un solde non réglé. 🔶 Je propose de **refuser** le départ (409) tant
  que le membre a un solde non nul dans une période **passée** non réglée. Il règle ou solde d'abord.
- Dans la **période en cours**, le départ est autorisé selon une option des règles (votée) :
    - **garder les dépenses** du membre sortant dans la période en cours ;
    - **ses revenus ne sont plus comptabilisés**.
- Quand un **nouveau membre** arrive dans une période où un ancien membre a des dépenses, ces dépenses sont **réparties
  aussi sur le nouveau membre** (option des règles).
- Ces options ajoutent des choix aux règles : complexité réelle, à réaliser **après** les règlements.
- ⛔ Trou existant : en `equal`, les parts d'un ancien membre comptent encore dans le partage. À corriger avec ce
  chantier.
- ⛔ Risque connu : un payeur `LEFT` sans part fait lever `ValueError` dans `build_balance_lines` à la lecture du groupe
  (500).
- ⛔ Lié aux dépenses sans période (§6.5) : un payeur `LEFT` avant le rattachement n'a plus de part garantie.

### 6.9 Suppression et archivage d'un groupe

- Suppression ✅ : réservée au créateur (403 pour un autre membre actif, 404 pour un non-membre). Refusée (409) dès
  qu'une période est `CLOSED` ou `SETTLED` : il faut alors **archiver**.
- Avant la suppression : allocations de revenu supprimées, transactions détachées (groupe, période **et payeur** remis à
  `NULL`), règles récurrentes détachées. Verrou `FOR UPDATE` sur le groupe.
- ⛔ Archivage : à implémenter. Un groupe archivé refuse invitations, propositions, votes, saisies et allocations. La
  tâche Celery des périodes ignore les groupes archivés. 🔶
- ⛔ Anonymisation d'un utilisateur : service à écrire (suggestion : `users.anonymized_at`).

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

## 7. API

### 7.1 Existant ✅ (préfixe `/api/sharing`)

| Méthode      | Route                                              | Rôle                                                           |
|--------------|----------------------------------------------------|----------------------------------------------------------------|
| GET          | `/groups`                                          | Liste                                                          |
| POST         | `/groups`                                          | Création                                                       |
| GET          | `/groups/{id}`                                     | Détail                                                         |
| DELETE       | `/groups/{id}`                                     | Suppression (créateur)                                         |
| POST         | `/groups/{id}/members`                             | Invitation                                                     |
| PATCH        | `/groups/{id}/members/me`                          | Accepter ou refuser                                            |
| POST         | `/groups/{id}/terms`                               | Proposer des règles                                            |
| POST         | `/groups/{id}/terms/{terms_id}/votes`              | Voter                                                          |
| GET          | `/groups/{id}/income-allocations`                  | Mes allocations                                                |
| PUT / DELETE | `/groups/{id}/income-allocations/{transaction_id}` | Créer/remplacer, retirer                                       |
| POST         | `/groups/{id}/transactions`                        | Lier des dépenses                                              |
| POST         | `/groups/{id}/transactions/unlink`                 | Délier                                                         |
| POST         | `/groups/{id}/periods`                             | Créer 1 à 24 périodes futures (membre actif)                   |
| DELETE       | `/groups/{id}/periods/{period_id}`                 | Supprimer une période qui n'a pas commencé (renvoie le groupe) |

Côté transactions : `sharing_group_public_id` à la création et au remplacement,
`GET /api/transactions?sharing_group=<uuid>`.

### 7.2 Contrat de `POST /groups/{id}/terms`

- `target_period_public_id` : obligatoire (période du groupe, non close).
- `equal` et `income_prorata` : aucune part ; `manual` : `shares = [{user_public_id, weight}]`.
- `zero_income_policy` : optionnel, `income_prorata` uniquement.
- Champs refusés (422, `extra: forbid`) : `period_unit`, `period_count`, `apply_immediately`.
- Sortie : `SharingTermsOut` n'expose plus `period_unit` ni `period_count`.

### 7.3 Prévu 🎯

Demande et confirmation de clôture ; règlements (création, choix du compte cible, confirmation, annulation) ; départ
d'un groupe ; archivage.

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

## 10. Décisions

### 10.1 Tranchées ✅

| #  | Décision                                                                                                                                                                                                  | Où         |
|----|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|------------|
| 1  | Période **nullable** pour une dépense future                                                                                                                                                              | §4.3       |
| 2  | ❌ Règles d'une période fusionnée (la fusion est abandonnée, décision 26)                                                                                                                                 | §6.5       |
| 3  | Création des périodes : tâche **Celery** basée sur la date, règles en vigueur au premier jour de chaque période                                                                                           | §6.5       |
| 4  | Création de périodes **futures** par l'utilisateur, en lot ; rattachement automatique des dépenses ; suppression possible sans perdre les liens                                                           | §6.5       |
| 5  | Suppression d'une période : possible **si et seulement si** `starts_on > today` (n'importe quelle période future) ; statut et règlement n'interdisent rien ; les transactions repassent à `period = NULL` | §6.5       |
| 6  | ❌ Fusion des périodes passées non closes (abandonnée, décision 26)                                                                                                                                       | §6.5       |
| 7  | PostgreSQL **18.4** : `ON DELETE SET NULL (colonne)` disponible, détachement fait en base                                                                                                                 | §4.3       |
| 8  | ❌ Fusion et règlements (abandonnée avec la fusion ; le règlement multi-périodes est la décision 35)                                                                                                      | §6.7       |
| 9  | Remplacée par la décision 28 : des règles « depuis P » valent pour P et les périodes ouvertes suivantes                                                                                                   | §6.3       |
| 10 | Payeur d'une dépense sans période : **non bloquant** ; risque résiduel limité au départ d'un membre                                                                                                       | §6.5, §6.8 |
| 11 | Index unique des règlements restreint aux statuts non confirmés ; les règlements `confirmed` s'additionnent                                                                                               | §6.5       |
| 12 | ❌ À la fusion : demandes non confirmées annulées (abandonnée)                                                                                                                                            | §6.5       |
| 13 | `sharing_income_allocations.period_id` : FK composite `(group_id, period_id)`, `MATCH SIMPLE`, `SET NULL (period_id)`                                                                                     | §4.3       |
| 14 | Lot manuel de périodes : 1 à 24 à la fois                                                                                                                                                                 | §6.5       |
| 15 | Remplacée par la décision 31                                                                                                                                                                              | §6.3       |
| 16 | Les règles se proposent contre une **période cible** ; la période courante reste la référence de l'arrivée d'un membre                                                                                    | §6.3       |
| 17 | Tâche des périodes à 00:20 Europe/Paris, groupes sélectionnés par requête, une tâche par groupe, idempotente                                                                                              | §6.5       |
| 18 | `declared_income` **supprimée** de `sharing_terms_shares` (migration `e816f09e7640`) ; les parts `income_prorata` ne portent aucune valeur                                                                | §4.1, §6.4 |
| 19 | Le prorata se calcule **par période**, sur les allocations de la période (`period_id`), avec les règles de la période                                                                                     | §6.4       |
| 20 | Plafond d'un revenu : la **somme** de ses allocations (tous groupes, tous membres) ne dépasse pas son montant ; un revenu ne peut descendre sous cette somme                                              | §6.4       |
| 21 | Période d'une allocation : `pick_booking_period` sur la date du revenu ; `NULL` après la dernière période, rattachée à la création d'une période ; aucune période ouverte : 409                           | §6.4       |
| 22 | Une période close verrouille ses allocations et leur revenu (409) ; changer la date d'un revenu recalcule la période de chacune de ses allocations                                                        | §2, §6.4   |
| 23 | Ordre des verrous : groupe(s) croissants, puis ligne du revenu                                                                                                                                            | §6.4, §9   |
| 24 | `zero_income_policy` et `prorata_unavailable` se calculent par période, avec les règles propres à la période                                                                                              | §6.4       |
| 25 | **Durée fixe** : une période est un mois calendaire (années bissextiles incluses) ; plus de `period_unit` ni `period_count`, migration `<id_duree>`                                                       | §6.5       |
| 26 | **Fusion abandonnée** : les périodes passées non closes restent ouvertes jusqu'à leur clôture ; `merged_count` supprimée, migration `044ef317e542`                                                        | §6.5       |
| 27 | Une proposition de règles **cible obligatoirement une période** (`target_period_public_id`) ; `apply_immediately` supprimé                                                                                | §6.3       |
| 28 | Cible en cours ou future : règles de groupe « depuis P » (P et les périodes ouvertes suivantes) ; cible passée non close : règles `period_only` (cette période seule)                                     | §6.3       |
| 29 | Un seul `pending` par groupe, toutes cibles confondues                                                                                                                                                    | §6.3       |
| 30 | Proposition périmée : cible disparue, close ou terminée (« depuis P »), membres différents des parts, ou payeur d'une période gouvernée sans part                                                         | §6.3       |
| 31 | Des règles acceptées annulent les règles de groupe de date d'effet ≥ la leur ; des règles `period_only` annulent celles de la même période                                                                | §6.3       |
| 32 | Une période créée et une dépense sans période suivent les règles de groupe en vigueur à leur date (`pick_current_terms(terms, date)`)                                                                     | §6.3, §6.5 |
| 33 | Les règles dérivées à l'arrivée d'un membre gouvernent aussi les périodes ouvertes suivantes qui suivaient les mêmes règles                                                                               | §6.1       |
| 34 | Les services posent `today` par défaut à leur frontière (le router ne le passe pas)                                                                                                                       | §6.3       |
| 35 | 🎯 Un règlement peut couvrir **plusieurs périodes non closes** : net par paire sur la somme de leurs soldes, un seul virement                                                                             | §6.7       |

### 10.2 Encore ouvertes 🔶

1. **Clôture** : confirmation de tous les membres actifs ? Définition de « réglée » ? Ordre de clôture des périodes
   passées (libre ou chronologique) ? (§6.6)
2. **« Ne pas se rembourser »** : action « solder sans virement » confirmée par tous ? (§6.6)
3. **Règlement multi-périodes** (décision 35) : modèle de données (liaison règlement ↔ périodes), ventilation du
   virement sur les périodes, unicité des demandes actives, lien avec la clôture. (§6.7)
4. **Départ d'un membre** : refus tant qu'un solde passé est non nul ? Forme des options de règles ? (§6.8)
5. **`income_amount`** : ajouter le revenu alloué de chaque membre dans la période à `SharingBalanceOut` pour le front ?
   (§6.4)
6. **Indicateur d'automatisme** (`is_automatic`) sur les règles dérivées à l'acceptation d'une invitation (§6.1).
7. **Lot 5** : annulation d'une demande `awaiting_confirmation` avec suppression du virement généré (`transaction_id`
   est `RESTRICT`). (§6.7)
8. **Aucune période ouverte** : une allocation ou une dépense est refusée (409). À reprendre au lot 4 (toutes les
   périodes closes : une allocation à date ancienne ne se rattacherait jamais). (§6.4)
9. **Fusion** : à rediscuter, la décision 26 pouvant être revue (accumulation de périodes passées non closes). (§6.5)

## 11. Feuille de route révisée

| Lot | Contenu                                                                                                                                                                              | Dépend de                                       |
|-----|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------|
| 0   | Corrections : ✅ lecture sur `period.terms` ; ✅ `income_missing` = `prorata_unavailable` par période ; ⛔ payeur `LEFT` sans part (lot 6)                                           | Rien                                            |
| 1   | ✅ **Modèle de périodes** : migration, création Celery et en lot, suppression d'une période future, rattachement, `pick_booking_period`. Reste hors lot : récurrences (lot 7)        | Fait                                            |
| 2   | ✅ **Revenus par période et prorata recalculé** : `period_id` des allocations, plafond partagé, verrous, `declared_income` supprimée, `prorata_unavailable` et `exclude` par période | Lot 1                                           |
| 3   | ✅ **Règles par période** : cible obligatoire, règles « depuis P » et `period_only` ; ✅ durée fixe (mois calendaire) ; ✅ fusion abandonnée                                         | Fait                                            |
| 4   | Clôture manuelle avec snapshot et report                                                                                                                                             | Lots 1 à 3, décisions ouvertes 1 et 2           |
| 5   | Règlements, calcul à 3 membres ou plus, masquage du compte de contrepartie, verrou du virement                                                                                       | Lot 4, , règlement multi-périodes (décision 35) |
| 6   | Départ d'un groupe et options de règles associées                                                                                                                                    | Lot 5, décision ouverte 4                       |
| 7   | Récurrences partagées                                                                                                                                                                | Lot 1                                           |
| 8   | Archivage, anonymisation                                                                                                                                                             | Indépendant                                     |
| 9   | Tests d'API, nettoyage des fixtures                                                                                                                                                  | En continu                                      |

Découpage du lot 3 : (a) migration et modèle ; (b) domaine (cibles, péremption, remplacement) ; (c) services et
contrat ; fix de l'arrivée d'un membre ; durée fixe (3 commits) ; retrait de la fusion (2 commits).

## 12. Impact sur le code déjà livré

| Élément                                                                                                                                                                                                             | État                                                                                                                                     |
|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------|
| `pick_booking_period`, `_resolve_shared_bookings`, `link_transactions_to_group`, `unlink_transactions_from_group`                                                                                                   | ✅ adaptés (période `NULL`, règles de référence)                                                                                         |
| `propose_sharing_terms`, `vote_on_sharing_terms`, `_cover_new_member`, `_settle_terms`                                                                                                                              | ✅ période courante, propagation aux périodes futures                                                                                    |
| `serialize_sharing_period`, `serialize_sharing_group`                                                                                                                                                               | ✅ règles et revenus propres à la période                                                                                                |
| `load_income_totals`, `build_split_weights`, `build_excluded_member_ids`, `is_prorata_unavailable`                                                                                                                  | ✅ revenus de la période en paramètre ; `income_reference_window` et `build_requested_shares` supprimées                                 |
| `resolve_terms_effective_from`, `allowed_terms_start_dates`, `is_terms_stale`, `cancel_stale_pending_terms`, `rebase_open_period`, `rebase_future_periods`, `pick_terms_for_new_period`, `supersede_upcoming_terms` | ✅ supprimées (remplacées par `is_terms_outdated`, `supersede_terms_from`, `rebase_governed_periods`, `pick_current_terms(terms, date)`) |
| `update_income_allocation`, `delete_income_allocation`                                                                                                                                                              | ✅ `period_id`, plafond partagé, verrou de période close, verrous                                                                        |
| `scheduling.py::_instantiate_transaction`                                                                                                                                                                           | ⛔ copier groupe, période et payeur (lot 7)                                                                                              |
| Contrat `POST /terms`                                                                                                                                                                                               | ✅ cible obligatoire, plus de durée ni `apply_immediately`                                                                               |
| `plan_period_merge`, `_apply_period_merge`, `cancel_unconfirmed_settlements`, `move_period_content`                                                                                                                 | ✅ supprimées avec la fusion                                                                                                             |

## 13. Bugs et nettoyages en suspens

Vérifiés comme **déjà faits** dans les fichiers fournis le 2 octobre 2026 (à retirer de la liste) :
`SharingGroup.created_by` typé `"User | None"`, docstring de `SharingPeriodBalance`
(`Net = paid_amount - due_amount + carried_in_amount`), `add_sharing_terms(group_id: int, …)`.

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
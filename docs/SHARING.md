# Sharing Groups : architecture et décisions

> Source de vérité pour la construction des groupes de partage. `CONVENTIONS.md` reste la référence
> pour l'organisation générale du code ; ce document la complète pour le périmètre `sharing`
> (voir §3 pour les écarts à corriger dans `CONVENTIONS.md`).
>
> Dernière mise à jour : 5 octobre 2026 (lot 2 implémenté : revenus par période, prorata recalculé, `declared_income`
> supprimée ; décisions 1 à 24 intégrées).
> Rien de ce qui est marqué 🎯, 🔶 ou ⛔ n'est implémenté.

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
- Périodes de remboursement configurables (jour, semaine, mois ; maximum 1 an ; défaut mensuel au 1er).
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

| Table                                   | Rôle                                                                                                                                                                                                                                                                                                                                                                                                                                 |
|-----------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `sharing_groups`                        | public_id, name, currency, created_by_id (SET NULL), archived_at                                                                                                                                                                                                                                                                                                                                                                     |
| `sharing_group_members`                 | Jamais supprimés. Statuts `invited` / `active` / `left`. Unique (group, user)                                                                                                                                                                                                                                                                                                                                                        |
| `sharing_terms`                         | Règles : status, split_mode, period_unit, period_count, `zero_income_policy`, effective_from, proposed_by_id, decided_at. Index partiels : un seul `pending` par groupe, un seul `accepted` par (groupe, effective_from)                                                                                                                                                                                                             |
| `sharing_terms_shares`                  | Une ligne par membre : `weight` (manuel uniquement). `declared_income` a été **supprimée** (migration `e816f09e7640`) : une part `equal` ou `income_prorata` ne porte aucune valeur                                                                                                                                                                                                                                                  |
| `sharing_terms_votes`                   | Un vote par (règles, membre)                                                                                                                                                                                                                                                                                                                                                                                                         |
| `sharing_periods`                       | starts_on / ends_on inclusifs, status `open` / `closed` / `settled`, `terms_id` (RESTRICT), `merged_count` (≥ 1, CHECK `ck_sharing_periods_merged_count`), exclusion anti-chevauchement (gist), unique (group, starts_on), unique (group, id)                                                                                                                                                                                        |
| `sharing_period_balances`               | Snapshot de clôture : paid, due, carried_in, settled                                                                                                                                                                                                                                                                                                                                                                                 |
| `sharing_settlements` (+ confirmations) | Modèle seul, aucune logique. `period_id` en RESTRICT. Statuts `requested` / `awaiting_confirmation` / `confirmed` / `cancelled`. Index unique partiel `uq_sharing_settlements_active_pair` sur (period, débiteur, créditeur), **restreint aux statuts non confirmés** (`requested`, `awaiting_confirmation`) : les règlements `confirmed` s'additionnent                                                                             |
| `sharing_income_allocations`            | (groupe, membre, transaction de revenu, montant). Unique (groupe, transaction). `period_id` nullable, FK composite `fk_sharing_income_alloc_period` `(group_id, period_id)` → `sharing_periods(group_id, id)`, `MATCH SIMPLE`, `ON DELETE SET NULL (period_id)`, index partiel. **Renseigné à l'écriture** ✅ (`pick_booking_period` sur la date du revenu ; `NULL` après la dernière période, rattaché à la création d'une période) |
| `transactions`                          | `sharing_group_id` + `sharing_period_id` nullable. FK composite `fk_transactions_sharing_period` en `MATCH SIMPLE`, `ON DELETE SET NULL (sharing_period_id)`. CHECK `ck_transactions_sharing_expense_only` et `ck_transactions_sharing_period_needs_group` (pas de période sans groupe)                                                                                                                                              |
| `recurring_transactions`                | `sharing_group_id` (RESTRICT)                                                                                                                                                                                                                                                                                                                                                                                                        |
| `postings.attributed_to_id`             | **Source unique du payeur**, sur la jambe compte uniquement                                                                                                                                                                                                                                                                                                                                                                          |

Migration `a6867d6f0175` ✅ (écrite à la main). Son downgrade est destructif : il détache (groupe et payeur) les dépenses
sans période.

Migration `e816f09e7640` ✅ (écrite à la main) : supprime `sharing_terms_shares.declared_income` et la CHECK
`ck_sharing_terms_shares_income`. Son downgrade est destructif : il recrée une colonne vide (les revenus figés sont
perdus ; l'ancien code lisait une règle `income_prorata` sans revenu comme un partage égal).

### 4.2 Évolutions

1. ✅ **Périodes fusionnées** : `sharing_periods.merged_count`.
2. ✅ **Période nullable** : `transactions.sharing_period_id` et `sharing_income_allocations.period_id` (voir §4.3).
3. ✅ **Revenus par période** : `period_id` renseigné à l'écriture ; le prorata se calcule sur les allocations de la
   période ; `declared_income` supprimée (voir §6.4).
4. 🎯 **Règles par période** : cible d'une proposition (lot 3, voir §6.3).
5. ✅ **Règlements et fusion** : l'index unique des règlements est restreint aux statuts non confirmés (§6.5, «
   Fusion »).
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
- ✅ Les règles dérivées à l'acceptation sont aussi appliquées à **toutes les périodes futures**, **sauf** s'il existe
  des règles à venir : celles-ci reçoivent déjà la part neutre en place.

### 6.2 Répartition (`split_mode`)

| Mode             | Parts envoyées par le client                       | Calcul                                                        |
|------------------|----------------------------------------------------|---------------------------------------------------------------|
| `equal`          | Aucune (le serveur crée une part par membre actif) | Poids égaux                                                   |
| `income_prorata` | Aucune                                             | Proportionnel aux revenus alloués dans la période (voir §6.4) |
| `manual`         | `weight` par membre, somme = 100                   | Poids saisis                                                  |

- Les parts couvrent **exactement** les membres actifs.
- Plus-fort-reste (`allocate_total`) : les parts additionnent toujours le total, départage par id de membre.
- `declared_income` n'existe plus (colonne supprimée, migration `e816f09e7640`) ✅.

### 6.3 Règles (terms) : proposition, vote, application

Acquis ✅ :

- Proposition par un membre `ACTIVE` d'un groupe non archivé ; le proposant vote `True` d'office.
- Un seul refus rejette ; tous les actifs d'accord acceptent ; les votes d'anciens membres sont ignorés.
- Verrou `FOR UPDATE` sur le groupe pour proposer, voter, répondre à une invitation, supprimer le groupe.
- Une proposition périmée (date plus autorisée, parts ne couvrant plus les actifs) est annulée.
- Des règles acceptées annulent celles acceptées à la même date d'effet.
- `apply_immediately` : à l'acceptation, la période ouverte est rebasculée sur les nouvelles règles (rétroactif sur ses
  dépenses, jamais sur les périodes closes).

**Évolution décidée 🎯 : les règles sont propres à chaque période.**

- Il doit être possible de changer les règles d'une période **antérieure non close** (par exemple la période fusionnée
  en retard), pas seulement de la période en cours ou de la suivante.
- La logique actuelle `effective_from` (« suivante » ou « ouverte ») est étendue : une proposition **cible une
  période**.
- 🔶 À séparer : la **cadence** (`period_unit` / `period_count`) concerne les périodes **à créer**, donc le groupe ; le
  **partage** (`split_mode`, `zero_income_policy`, parts) concerne une période donnée. Une proposition porterait donc :
  une cible (période passée, courante ou suivante), le partage, et éventuellement la cadence.
- 🔶 Contrainte « un seul `pending` » : à reformuler en « un seul `pending` par (groupe, période cible) » ou à garder
  globale par simplicité.

**Propagation des règles aux périodes futures ✅.**

- Quand des règles sont **acceptées**, immédiates ou non, **toutes les périodes futures** (`starts_on > today`) passent
  sur ces règles (`terms_id` mis à jour).
- Une période déjà commencée n'est pas concernée, sauf la période en cours pour `apply_immediately`.
- **Les règles acceptées plus récentes annulent les règles acceptées « à venir »** plus anciennes
  (`supersede_upcoming_terms`) : sinon les périodes créées plus tard adopteraient les anciennes alors que les existantes
  suivent les nouvelles.
- **Période de référence** : une proposition, un vote et l'arrivée d'un membre se calculent contre la **période
  courante** (`find_current_sharing_period` : la dernière période **commencée**), jamais contre la dernière période
  future.
- **Cadence** : seul `terms_id` est rebasculé. Les bornes des périodes futures déjà créées ne changent pas ; une
  nouvelle cadence s'applique aux périodes créées ensuite (pour l'appliquer aux existantes, supprimer puis recréer les
  futures).
- Conséquence : toutes les périodes futures partagent les mêmes règles. Seules la période en cours ou une période passée
  non close peuvent avoir des règles ciblées (lot 3).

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
- **Fusion** : les allocations suivent la période survivante. Le prorata d'une période fusionnée additionne les revenus
  de
  toute sa plage, avec les règles de la plus récente absorbée.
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

### 6.5 Périodes 🎯

**Création automatique par Celery ✅.**

- Première période : le 1er du mois de création, cadence mensuelle ✅.
- Tâche planifiée `sharing.dispatch_period_sync` à **00:20 Europe/Paris** (après `recurrences.dispatch_due` à 00:10).
  Elle sélectionne les groupes non archivés qui n'ont plus de période couvrant le jour, ou qui ont deux périodes
  ouvertes terminées (fusion en attente), puis envoie une tâche `sharing.sync_periods` par groupe avec le même
  `today_iso`.
- `sync_sharing_periods` (service, sous le verrou du groupe) : crée les périodes manquantes, rattache ce qui attendait,
  puis fusionne. Idempotent : un rejeu, un retry (`OperationalError`) ou un jour manqué sont sans danger. Il ne
  **ferme** et ne **règle** jamais rien.
- Une période créée adopte les règles de `upcoming_terms`, sinon `current_terms` ; sa cadence vient de ces règles.
- Limite connue : après une longue panne, toutes les périodes manquantes sont créées puis fusionnées (beaucoup de lignes
  en cadence journalière). Optimisable.

**Création manuelle ✅.** `POST /groups/{id}/periods` `{count}` : membre `ACTIVE` d'un groupe non archivé, 1 à **24**
périodes à la fois. Rattrape d'abord les périodes manquantes, **ne fusionne jamais** (la fusion appartient à Celery).
Mêmes règles qu'une période automatique.

**Rattachement ✅.** À la création d'une période, les dépenses du groupe sans période et les allocations sans période
dont la date est couverte par une période ouverte lui sont rattachées (une mise à jour par table).

**Suppression d'une période future ✅.** `DELETE /groups/{id}/periods/{period_public_id}` : possible **si et seulement
si** `starts_on > today`, quelle que soit sa position parmi les futures. Le statut et les règlements n'interdisent rien
(une période qui n'a pas commencé ne peut être ni close ni réglée). Les transactions et allocations liées restent dans
le groupe, leur période repasse à `NULL` en base ; elles se rattachent de nouveau si une période les couvre. Suppression
par `delete()` Core (l'ORM tenterait de mettre à `NULL` le `period_id` des règlements, colonne `NOT NULL`). La réponse
est le groupe.

**Statistiques et clôture d'une période future.**

- Une période future affiche ses statistiques (calcul `equal`, `income_prorata` ou `manual`).
- Sa **clôture est impossible** tant qu'elle n'est pas au moins **en cours** (ou antérieure) : une clôture suppose une
  date de fin passée.

**Pas d'accumulation : fusion des périodes passées non closes ✅.**

- À tout instant, un groupe a au plus : une période passée fusionnée non close (`merged_count`), la période en cours,
  des périodes futures.
- Fusion faite par la **tâche Celery uniquement**. Une dépense saisie entre l'échéance et le passage de la tâche tombe
  dans la période échue non close : c'est correct. Le front prévient la veille.
- La survivante est la plus ancienne ; elle prend `ends_on` de la plus récente absorbée, la somme des `merged_count` et
  **les règles de la plus récente absorbée**. Ces règles restent modifiables par vote.
- Ordre (contraintes `RESTRICT` et exclusion gist) : annuler les demandes non confirmées, rattacher transactions,
  allocations et règlements à la survivante, supprimer les absorbées, **puis** étendre la survivante.

**Fusion et règlements ✅ (décision 8).** Les règlements confirmés sont conservés et déduits du solde cumulé :
`paid − due + carried_in − règlements confirmés`, calculé en lecture jusqu'au snapshot de clôture. Exemple A/B/C : A
doit 100 à B puis vire 100 ; période 2 : A doit 50, C doit 50 ; après fusion A = 50, C = 100.

- Les demandes non confirmées de la période absorbée sont annulées (décision 12). 🔶 Celles de la **survivante** aussi
  (son montant suggéré devient faux) : à confirmer.
- ⛔ Lot 5 : annuler une demande `awaiting_confirmation` doit aussi **supprimer le virement généré** (`transaction_id`
  est `RESTRICT`). L'actuel `cancel_unconfirmed_settlements` ne change que le statut : il devra passer par le service
  d'annulation des règlements.
- ⛔ Règles différentes entre les périodes absorbées : le dû est recalculé avec les règles de la plus récente sur toute
  la plage ; un règlement confirmé peut dépasser le dû (créance inverse). À tester et à afficher clairement.

**Imputation d'une dépense ✅** (`pick_booking_period`) :

| Date de la dépense                                                      | Résultat                                                                           |
|-------------------------------------------------------------------------|------------------------------------------------------------------------------------|
| Dans une période non close (passée fusionnée, en cours ou future créée) | Cette période                                                                      |
| Antérieure à la plus ancienne période non close                         | La plus ancienne non close, date conservée                                         |
| Postérieure à toutes les périodes, ou dans un trou                      | `None` : liée au **groupe**, période `NULL`, rattachée à la création de la période |
| Aucune période ouverte                                                  | `ConflictError` (ne devrait plus arriver avec la tâche)                            |

Le payeur doit avoir une part dans les règles de la période, ou dans les règles de référence
(`pick_terms_for_new_period`) quand il n'y a pas de période.

**Lecture ✅.**

- `current_period` est lue avec **ses propres règles** (`period.terms`), plus avec les règles en vigueur du groupe.
- `SharingGroupOut.open_periods` : les périodes non closes, de la plus ancienne à la plus lointaine (fusionnée, en
  cours, futures). `SharingPeriodOut.merged_count`. Le front en déduit les périodes à clore (celles dont
  `ends_on < today`).
- 🔶 `SharingGroupOut.merge_planned_on` : lendemain de la fin de la période en cours s'il existe une période antérieure
  non close (avertissement de la veille). Emplacement à confirmer.
- Le report (`carried_in`) d'une période close s'affiche dans la période suivante, en direct (lot 4).

Exemple (3 membres A, B, C ; B est le plus gros payeur) :

| Étape                                           | A      | C       |
|-------------------------------------------------|--------|---------|
| Période 1 : dû à B                              | 100    | 50      |
| A vire 100 à B (règlement confirmé)             | 0      | 50      |
| Période 2 : dû à B                              | 50     | 50      |
| **Fusion 1 + 2** (à l'échéance de la période 2) | **50** | **100** |

Conséquences à implémenter :

- Le règlement reste rattaché à la ligne **survivante** (la plus ancienne). La ligne absorbée est supprimée après
  rattachement de ses transactions, allocations et règlements : l'ordre compte, car `transactions` et
  `sharing_settlements` pointent vers les périodes en `RESTRICT`.
- Le calcul d'une période non close est : `paid − due + carried_in − (règlements confirmés)`. Il est fait **en
  lecture**, jusqu'au snapshot de clôture.
- 🎯 **Index unique `uq_sharing_settlements_active_pair`** (décidé) : il porte sur (période, débiteur, créditeur) hors
  `cancelled`, ce qui ferait entrer en collision deux règlements du même couple après rattachement. Il est restreint aux
  statuts **non confirmés** (`requested`, `awaiting_confirmation`) ; les règlements `confirmed` s'additionnent
  librement. Migration écrite (lot 1a).
- 🎯 Les demandes **non confirmées** (`requested`, `awaiting_confirmation`) de la période absorbée sont **annulées** à la
  fusion : leur `suggested_amount` n'a plus de sens. Les règlements `confirmed` sont conservés (décidé).
- ⛔ Cas à tester : règles différentes entre les périodes absorbées. Le dû est recalculé avec les règles de la plus
  récente sur **toute** la plage ; un règlement confirmé peut alors dépasser le dû, ce qui crée une créance inverse.
  C'est cohérent mathématiquement, mais à afficher clairement.

**Imputation d'une dépense** (`pick_booking_period`, à faire évoluer) :

| Date de la dépense                                                           | Résultat                                                                                                                                                             |
|------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Dans une période non close (passée fusionnée, en cours ou future déjà créée) | Cette période                                                                                                                                                        |
| Antérieure à la plus ancienne période non close                              | La plus ancienne non close (dépense oubliée), date conservée                                                                                                         |
| Postérieure à toutes les périodes existantes                                 | ✅ Dépense liée au **groupe**, période `NULL` ; rattachée quand la période est créée. Le front avertit : « comptabilisée quand la période qui la couvre sera créée » |

**Payeur d'une dépense sans période ✅ (décidé).** Le payeur doit avoir une part dans les règles de référence
(`upcoming_terms` sinon `current_terms`), et ces règles couvrent toujours exactement les membres actifs (§6.2). Comme
toutes les périodes futures prennent les règles les plus récentes (§6.3), la période créée plus tard aura une part pour
tout payeur encore actif. **Non bloquant.** Le seul risque résiduel est un payeur devenu `LEFT` avant le rattachement :
il relève du chantier de départ (§6.8).

**Lecture.**

- Le report (`carried_in`) d'une période close s'affiche dans la période suivante, en direct.
- ⛔ `serialize_sharing_period` doit lire `period.terms` (et le snapshot `due_amount` pour une période close), pas
  `pick_current_terms(group.terms, today)`.
- 🔶 `periods_awaiting_closure` dans `SharingGroupOut` : la période passée non close, que le front affiche comme
  notification. Pas de notification côté serveur.
- 🔶 `merge_planned_on: date | None` dans `SharingGroupOut` (ou dans la période) : date prévue de la prochaine fusion
  (lendemain de l'échéance de la période en cours, s'il existe une période passée non close). Calculée en lecture par le
  domaine, pour l'avertissement de la veille.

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
- Le blocage « on ne peut clore que si la précédente est réglée » n'existe plus en pratique : tant qu'une période n'est
  pas close, les suivantes **fusionnent** avec elle (§6.5).

### 6.7 Règlements (virements d'équilibrage) 🎯

- Le **débiteur** crée la demande avec son compte source (`from_account_id`).
- Le **créditeur** choisit son compte cible (`to_account_id`). Cela génère un virement `TRANSFER` **non partagé**.
- Le montant est libre (`amount` peut différer de `suggested_amount`). Les écarts sont reportés.
- **Tous les membres actifs confirment.**
- Une seule demande active par (période, débiteur, créditeur) : unicité à revoir avec la fusion (§6.5).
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

- `equal` et `income_prorata` : aucune part ; `manual` : `shares = [{user_public_id, weight}]`.
- `zero_income_policy` : optionnel, `income_prorata` uniquement.
- `declared_income` n'existe plus, ni en entrée ni en sortie (`SharingTermsShareOut`).
- 🎯 La proposition portera une **période cible**.

### 7.3 Prévu 🎯

Demande et confirmation de clôture ; règlements (création, choix du compte cible, confirmation, annulation) ; départ
d'un groupe ; archivage. La fusion n'a pas d'endpoint : elle est faite par la tâche Celery.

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
- Lot 1 : tests de la fusion (avec et sans règlement confirmé, exemple A/B/C de §6.5), de la suppression d'une période
  future (période repassée à `NULL`, groupe conservé), du rattachement à la création, de la propagation des règles aux
  périodes futures.
- Fichiers du lot 1 : `tests/unit/test_sharing_periods.py` (domaine) et `tests/integration/test_sharing_periods.py`
  (création, suppression, rattachement, fusion, sélection et dispatch Celery). Toute date « courante » est **injectée**
  (`today=...`) : avec `date.today()` (octobre 2026), les périodes de septembre ne seraient plus « courantes ».
- Lot 2 : `tests/integration/test_sharing_income_allocations.py` couvre le plafond partagé entre groupes, la période des
  allocations (date, revenu oublié, revenu en attente puis rattaché, changement de date), le verrou d'une période close,
  et
  les soldes du prorata (poids asymétriques, revenu alloué plus tard, période fusionnée, politique `exclude`).
  `tests/unit/test_sharing_income_shares.py`, `test_sharing_terms.py` et `test_sharing_member_cover.py` suivent le
  nouveau
  contrat (parts sans valeur, revenus injectés en paramètre).
- Un test hors du bundle peut figer l'ancien comportement (cas vécu : `test_sharing_member_cover.py`). Avant de retirer
  un
  champ ou une fonction, lancer un `git grep` sur `app` et `tests`.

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
- Fusion : supprimer la ligne absorbée **avant** d'avoir rattaché ses transactions, allocations et règlements échoue
  (`RESTRICT`).
- Supprimer une période avec `db.delete(period)` : l'ORM tenterait de mettre `period_id` à `NULL` sur ses règlements.
  Utiliser `delete_sharing_periods` (Core), puis `db.expunge` sur l'objet.
- Fusion : supprimer les périodes absorbées **avant** d'étendre la survivante (exclusion gist), et déplacer leur contenu
  **avant** de les supprimer (`RESTRICT`).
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

## 10. Décisions

### 10.1 Tranchées ✅

| #  | Décision                                                                                                                                                                                                  | Où         |
|----|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|------------|
| 1  | Période **nullable** pour une dépense future                                                                                                                                                              | §4.3       |
| 2  | Règles d'une période fusionnée : celles de la **plus récente** période absorbée                                                                                                                           | §6.5       |
| 3  | Création des périodes : tâche **Celery** basée sur la date, règles de `upcoming_terms`                                                                                                                    | §6.5       |
| 4  | Création de périodes **futures** par l'utilisateur, en lot ; rattachement automatique des dépenses ; suppression possible sans perdre les liens                                                           | §6.5       |
| 5  | Suppression d'une période : possible **si et seulement si** `starts_on > today` (n'importe quelle période future) ; statut et règlement n'interdisent rien ; les transactions repassent à `period = NULL` | §6.5       |
| 6  | Fusion des périodes passées non close : **tâche Celery uniquement** ; le front avertit la veille                                                                                                          | §6.5       |
| 7  | PostgreSQL **18.4** : `ON DELETE SET NULL (colonne)` disponible, détachement fait en base                                                                                                                 | §4.3       |
| 8  | Fusion et règlements : les règlements confirmés sont **conservés et déduits** du solde cumulé de la période fusionnée                                                                                     | §6.5       |
| 9  | Règles acceptées (immédiates ou non) : **toutes les périodes futures** passent sur ces règles                                                                                                             | §6.3       |
| 10 | Payeur d'une dépense sans période : **non bloquant** ; risque résiduel limité au départ d'un membre                                                                                                       | §6.5, §6.8 |
| 11 | Index unique des règlements restreint aux statuts non confirmés ; les règlements `confirmed` s'additionnent                                                                                               | §6.5       |
| 12 | À la fusion : demandes non confirmées de la période absorbée annulées, règlements confirmés conservés                                                                                                     | §6.5       |
| 13 | `sharing_income_allocations.period_id` : FK composite `(group_id, period_id)`, `MATCH SIMPLE`, `SET NULL (period_id)`                                                                                     | §4.3       |
| 14 | Lot manuel de périodes : 1 à 24 à la fois                                                                                                                                                                 | §6.5       |
| 15 | Des règles acceptées annulent les règles acceptées « à venir » plus anciennes                                                                                                                             | §6.3       |
| 16 | Les règles se proposent contre la période **courante** (dernière période commencée), pas la dernière période                                                                                              | §6.3       |
| 17 | Tâche des périodes à 00:20 Europe/Paris, groupes sélectionnés par requête, une tâche par groupe, idempotente                                                                                              | §6.5       |
| 18 | `declared_income` **supprimée** de `sharing_terms_shares` (migration `e816f09e7640`) ; les parts `income_prorata` ne portent aucune valeur                                                                | §4.1, §6.4 |
| 19 | Le prorata se calcule **par période**, sur les allocations de la période (`period_id`) ; une période fusionnée additionne les revenus de toute sa plage, avec les règles de la plus récente absorbée      | §6.4       |
| 20 | Plafond d'un revenu : la **somme** de ses allocations (tous groupes, tous membres) ne dépasse pas son montant ; un revenu ne peut descendre sous cette somme                                              | §6.4       |
| 21 | Période d'une allocation : `pick_booking_period` sur la date du revenu ; `NULL` après la dernière période, rattachée à la création d'une période ; aucune période ouverte : 409                           | §6.4       |
| 22 | Une période close verrouille ses allocations et leur revenu (409) ; changer la date d'un revenu recalcule la période de chacune de ses allocations                                                        | §2, §6.4   |
| 23 | Ordre des verrous : groupe(s) croissants, puis ligne du revenu                                                                                                                                            | §6.4, §9   |
| 24 | `zero_income_policy` et `prorata_unavailable` se calculent par période, avec les règles propres à la période                                                                                              | §6.4       |

### 10.2 Encore ouvertes 🔶

1. **Cible d'une proposition** : séparer cadence (groupe) et partage (période) ? Un seul `pending` global ou par
   période ? (§6.3)
2. **Clôture** : confirmation de tous les membres actifs ? Définition de « réglée » ? (§6.6)
3. **« Ne pas se rembourser »** : action « solder sans virement » confirmée par tous ? (§6.6)
4. **Départ d'un membre** : refus tant qu'un solde passé est non nul ? Forme des options de règles ? (§6.8)
5. **`income_amount`** : ajouter le revenu alloué de chaque membre dans la période à `SharingBalanceOut` pour le front ?
   (§6.4)
6. **Indicateur d'automatisme** (`is_automatic`) sur les règles dérivées à l'acceptation d'une invitation (§6.1).
7. **Fusion** : annuler aussi les demandes non confirmées de la **survivante** ? (§6.5)
8. **`merge_planned_on`** : emplacement dans la sortie. (§6.5)
9. **Lot 5** : annulation d'une demande `awaiting_confirmation` avec suppression du virement ; règles différentes entre
   périodes fusionnées. (§6.5)
10. **Rattrapage après une longue panne** : accepter de créer puis fusionner toutes les périodes manquantes, ou le
    optimiser ? (§6.5)
11. **Aucune période ouverte** : une allocation ou une dépense est refusée (409). À reprendre au lot 4 (toutes les
    périodes
    closes : une allocation à date ancienne ne se rattacherait jamais). (§6.4)

## 11. Feuille de route révisée

| Lot | Contenu                                                                                                                                                                                                       | Dépend de                             |
|-----|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------|
| 0   | Corrections : ✅ lecture sur `period.terms` ; ✅ `income_missing` = `prorata_unavailable` par période ; ⛔ payeur `LEFT` sans part (lot 6)                                                                    | Rien                                  |
| 1   | ✅ **Modèle de périodes** : migration, création Celery et en lot, suppression d'une période future, rattachement, propagation des règles, `pick_booking_period`, fusion. Reste hors lot : récurrences (lot 7) | Fait                                  |
| 2   | ✅ **Revenus par période et prorata recalculé** : `period_id` des allocations, plafond partagé, verrous, `declared_income` supprimée, `prorata_unavailable` et `exclude` par période                          | Lot 1                                 |
| 3   | Règles par période (cible d'une proposition, changement d'une période passée)                                                                                                                                 | Lot 1, décision ouverte 1             |
| 4   | Clôture manuelle avec snapshot et report                                                                                                                                                                      | Lots 1 à 3, décisions ouvertes 2 et 3 |
| 5   | Règlements, calcul à 3 membres ou plus, masquage du compte de contrepartie, verrou du virement                                                                                                                | Lot 4                                 |
| 6   | Départ d'un groupe et options de règles associées                                                                                                                                                             | Lot 5, décision ouverte 4             |
| 7   | Récurrences partagées                                                                                                                                                                                         | Lot 1                                 |
| 8   | Archivage, anonymisation                                                                                                                                                                                      | Indépendant                           |
| 9   | Tests d'API, nettoyage des fixtures                                                                                                                                                                           | En continu                            |

Découpage du lot 1 : (a) migration et modèle ; (b) domaine (`pick_booking_period`, création des périodes, fusion,
propagation des règles) avec tests unitaires ; (c) services et endpoints (création en lot, suppression, rattachement) ;
(d) tâche Celery (`dispatch` + une tâche par groupe).

## 12. Impact sur le code déjà livré

| Élément                                                                                                           | État                                                                                                     |
|-------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------|
| `pick_booking_period`, `_resolve_shared_bookings`, `link_transactions_to_group`, `unlink_transactions_from_group` | ✅ adaptés (période `NULL`, règles de référence)                                                         |
| `propose_sharing_terms`, `vote_on_sharing_terms`, `_cover_new_member`, `_settle_terms`                            | ✅ période courante, propagation aux périodes futures                                                    |
| `serialize_sharing_period`, `serialize_sharing_group`                                                             | ✅ règles et revenus propres à la période                                                                |
| `load_income_totals`, `build_split_weights`, `build_excluded_member_ids`, `is_prorata_unavailable`                | ✅ revenus de la période en paramètre ; `income_reference_window` et `build_requested_shares` supprimées |
| `resolve_terms_effective_from`, `allowed_terms_start_dates`, `is_terms_stale`                                     | ⛔ cible de période (lot 3)                                                                              |
| `update_income_allocation`, `delete_income_allocation`                                                            | ✅ `period_id`, plafond partagé, verrou de période close, verrous                                        |
| `scheduling.py::_instantiate_transaction`                                                                         | ⛔ copier groupe, période et payeur (lot 7)                                                              |
| Contrat `POST /terms`                                                                                             | ⛔ gagne une cible (lot 3)                                                                               |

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
- Front : retirer `declared_income` de l'entrée **et de la sortie** (`SharingTermsShareOut`) ; ajouter
  `prorata_unavailable`, `paid_by_user_public_id`, `sharing_income_allocations`, `open_periods`, `merged_count`,
  `merge_planned_on`, les endpoints de liaison et de périodes ; afficher la période réelle d'imputation, l'état « en
  attente de période » (dépense ou revenu) et l'avertissement de fusion ; avertir qu'un changement de date d'un revenu
  peut changer le calcul du groupe.
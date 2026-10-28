# Sharing Groups : fonctionnement, architecture et décisions

| Marque | Sens                                            |
|--------|-------------------------------------------------|
| ✅     | Décidé **et** implémenté (commité, tests verts) |
| 🎯     | Décidé, pas encore implémenté                   |
| 🔶     | Proposition, à confirmer                        |
| ⛔     | Trou connu, à traiter                           |

## Sommaire

1. [Notions](#1-notions-et-exemples)
2. [Groupes et membres](#2-groupes-et-membres)
3. [Périodes](#3-périodes)
4. [Dépenses partagées](#4-dépenses-partagées)
5. [Règles de répartition et revenus](#5-règles-de-répartition-et-revenus)
6. [Soldes d'une période](#6-soldes-dune-période)
7. [Clôture et virements](#7-clôture-et-virements)
8. [Départ d'un membre](#8-départ-dun-membre)
9. [Référence](#9-référence)
10. [Reste à faire et zones non couvertes](#10-reste-à-faire-et-zones-non-couvertes)

---

## 1. Notions et exemples

Un groupe de personnes (typiquement un couple sans compte joint) partage certaines dépenses. Chacun paie avec ses
propres comptes ; l'application calcule qui doit quoi à qui, puis aide à se rembourser **hors de l'application**.

| Notion                   | Définition                                                                                                      |
|--------------------------|-----------------------------------------------------------------------------------------------------------------|
| **Groupe**               | Nom, devise, créateur. Une transaction appartient à **au plus un** groupe.                                      |
| **Membre**               | Statut `invited`, `active` ou `left`. Jamais supprimé.                                                          |
| **Période**              | Un **mois calendaire** (du 1er au dernier jour). Statut `open` ou `closed`. Un solde se calcule par période.    |
| **Règles**               | « Comment on partage » : mode (`equal`, `income_prorata`, `manual`), parts, date d'effet. Votées à l'unanimité. |
| **Dépense partagée**     | Une dépense (`EXPENSE`) liée au groupe. Son **payeur** est le titulaire du compte qui a payé.                   |
| **Allocation de revenu** | La part d'un revenu qu'un membre compte dans le prorata du groupe.                                              |
| **Solde**                | Ce que chacun a payé moins ce qu'il doit, plus le report, par période. > 0 : à recevoir.                        |
| **Clôture**              | Décision **unanime** de figer un lot de périodes passées, après le remboursement réel.                          |
| **Virement**             | Un remboursement réel, **déclaré** par le débiteur et **accepté** par le créditeur, rattaché à une clôture.     |
| **Snapshot**             | Les soldes figés d'une période close, une ligne par membre.                                                     |

**Personnages des exemples.** **Alice** crée le groupe. **Bob** le rejoint. **Clara** arrive ou part selon l'exemple.
Date de référence : le 15 septembre 2026 (les tests injectent la même).

**Principes.**

- La **date d'une transaction décide de sa période** (§3.2).
- Tout changement de règles exige l' **unanimité des membres actifs** (§5.2).
- Une période passée se **clôt à plusieurs**, dans l'ordre chronologique, après le virement réel (§7).
- Les comptes personnels restent privés : un membre ne voit jamais les comptes d'un autre (§2.4).
- Un compte joint se partage avec **tous** ses titulaires : chacun doit être membre actif du groupe (§4).
- Une période close est **verrouillée** : ses dépenses, ses allocations de revenu et ses virements ne bougent plus.

---

## 2. Groupes et membres

### 2.1 Créer un groupe ✅

Alice crée « Appart » en euros : elle devient membre `active` et **créatrice**. La première période est le mois de la
création (ici septembre 2026), avec des règles égalitaires par défaut.
Code : [`create_sharing_group`][svc]. Tests : [`test_sharing.py`][t-sharing].

### 2.2 Invitations et statuts ✅

```mermaid
stateDiagram-v2
    direction TB
    
    invited: Invitation
    active: Création du groupe
    invited --> active: Accepte
    active --> left: Fin du mois de départ
    invited --> left: Refuse
    left --> invited: Réinvitation
    active --> active: Demande de départ
```

- Seuls les membres `active` d'un groupe non archivé invitent, **par e-mail** : un utilisateur inconnu ou inactif
  donne 404, un membre déjà actif ou invité 409. Un ancien membre (`left`) peut être réinvité. L'invitation ne
  verrouille pas le groupe (l'unicité (groupe, user) suffit).
- L'invité répond par `PATCH /groups/{id}/members/me` : accepter ou refuser (refuser le passe à `left`).
- Un invité voit le groupe, mais pas la liste des dépenses du groupe (§2.4). Un membre `left` n'y a plus accès (404).

Code : [`invite_sharing_member`, `respond_to_invitation`][svc] ; domaine : [`pick_active_member_by_public_id`][domain].
Tests : [`test_sharing.py`][t-sharing], [`test_sharing_members.py` (unit)][t-u-members].

### 2.3 Un nouveau membre arrive ✅

**Exemple.** Le 20 septembre, Alice a payé 120 € et Bob 30 € de dépenses de septembre (règles égalitaires à deux :
chacun
doit 75 €). Clara accepte son invitation : elle est couverte **immédiatement**.

- Des règles **dérivées** sont créées (jamais modifiées en place : une ligne de règles sert à plusieurs périodes) :
  copie du mode, de la politique de revenu nul et des parts, plus une **part neutre** pour Clara (`equal` et
  `income_prorata` : une part sans valeur ; `manual` : poids 0).
- Elles s'appliquent dès le **début de la période de référence** (la dernière période commencée, en pratique celle
  qui couvre aujourd'hui), qui est rebasculée dessus, et aux périodes ouvertes suivantes qui suivaient les mêmes
  règles (décision 33). Les règles acceptées qui commencent **après** la période de référence (seules des périodes
  futures peuvent les utiliser) reçoivent la part neutre **en place**. Les périodes passées non closes ne changent
  pas : Clara n'y a pas de part.
- Les dépenses de septembre sont donc re-réparties à trois : chacun doit 50 €. Alice +70, Bob −20, Clara −50.
- La proposition de règles en attente est annulée (périmée). La **clôture en cours est annulée** : elle avait été
  décidée
  sans Clara (§7.5).
- Un membre déjà couvert qui revient n'ajoute aucune règle. Un refus d'invitation ne change rien.
- En `manual`, la part de Clara pèse 0 : le groupe doit proposer de nouveaux poids.

Code : [`_cover_new_member`][svc], [`build_member_share`, `build_shares_with_member`, `covers_member`][domain].
Tests : [`test_sharing_member_cover.py` (unit)][t-u-cover], [`test_sharing_member_cover.py`][t-member-cover].

### 2.4 Rôles et visibilité ✅

| Qui / quoi                         | Règle                                                                                                                                                                             |
|------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Accès au groupe                    | Tout membre non `left`, invités compris. Un non-membre obtient **404**.                                                                                                           |
| Liste des dépenses du groupe       | `GET /api/transactions?sharing_group=<uuid>` : membres `active` seulement ; un invité obtient une liste vide.                                                                     |
| Liste générale des transactions    | Une dépense partagée n'y apparaît **pas** pour un non-titulaire (`can_access_transaction` n'est jamais étendu).                                                                   |
| Masquage d'un compte               | Règle générale : un compte que le spectateur ne détient pas sort à `null`. Dépense partagée : `account = null` pour un non-titulaire, `paid_by_user_public_id` indique le payeur. |
| Virement de règlement              | Chacun ne voit que **son** compte (`account` ou `counterparty_account` à `null` pour celui de l'autre), y compris après l'annulation de la clôture ou la suppression du groupe.   |
| Édition, suppression d'une dépense | Réservées aux titulaires du compte (404 sinon) **membres actifs** du groupe de la dépense (409 sinon). Un virement de règlement non annulé est **verrouillé** (409).              |
| Suppression du groupe              | Créateur seul : 403 pour un autre membre (actif ou invité), 404 pour un non-membre.                                                                                               |
| Après un départ                    | Un membre `left` obtient 404 sur le groupe (§8).                                                                                                                                  |

Le spectateur est passé à `get_transaction`, `update_transaction` et `search_transactions` pour que le masquage
s'applique (décision 50).

### 2.5 Supprimer un groupe ✅

Réservée à la créatrice. **Refusée (409) dès qu'une période est close** : il faut alors *archiver* (⛔ lot 8, §10.2).
Avant la suppression, sous verrou `FOR UPDATE` du groupe : les allocations de revenu sont supprimées, les transactions
**détachées** (groupe, période **et payeur** remis à `NULL`), les règles récurrentes détachées. Une clôture en cours
disparaît avec ses règlements (`CASCADE`) ; les virements déjà acceptés **restent** dans les comptes comme des
transactions ordinaires.
Code : [`delete_sharing_group`][svc], [`detach_group_transactions`][repo]. Tests : [
`test_sharing_closure_suspension.py`][t-suspension]
(suppression avec clôture en cours).

---

## 3. Périodes

### 3.1 Un mois calendaire ✅

- Une période dure **un mois calendaire** (années bissextiles incluses) ; la durée n'est pas configurable (décision 25,
  février 2028 compris). La première période est le 1er du mois de création.
- **Pas de fusion** (décision 26) : les périodes passées non closes restent ouvertes jusqu'à leur clôture ; il peut y en
  avoir plusieurs, chacune avec ses soldes en direct et éventuellement ses propres règles.

| Création                       | Comment                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
|--------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Automatique**                | Tâche Celery `sharing.dispatch_period_sync` à **00:20 Europe/Paris** (après `recurrences.dispatch_due` à 00:10) : une sous-tâche `sharing.sync_periods` par groupe non archivé dont aucune période ne couvre le jour. Elle crée **chaque mois sans période**, du premier mois du groupe jusqu'à aujourd'hui : ceux qui suivent la dernière période et le trou laissé par un mois futur supprimé, une fois ce mois arrivé. Idempotente (rejeu, retry, jour manqué sans danger) ; après une longue panne, toutes les périodes manquantes sont créées d'un coup. Elle ne **clôt** et ne **règle** jamais rien. |
| **Manuelle**                   | `POST /groups/{id}/periods {count}` : membre actif, 1 à **24** périodes après la dernière (422 au-delà) ; rattrape d'abord les mois manquants jusqu'à aujourd'hui.                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| **Au fil des clôtures**        | Créer ou achever une clôture rattrape aussi les mois manquants (§7.2, §7.6).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| **Règles d'une période créée** | Les règles de groupe en vigueur à son premier jour (`pick_current_terms`).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |

**Suppression d'une période future** : `DELETE /groups/{id}/periods/{period_id}`, possible **si et seulement si**
`starts_on > today`. Ses dépenses et allocations restent dans le groupe, leur période repasse à `NULL` (en base, par
`ON DELETE SET NULL (colonne)`) et elles se rattachent de nouveau si une période les couvre.

**Exemple.** Le 15 septembre, octobre, novembre et décembre existent ; Alice supprime novembre. Jusqu'au 31 octobre,
une dépense du 20 novembre attend sa période. Le 1er novembre, la tâche voit qu'aucune période ne couvre le jour et
recrée novembre, avec les règles en vigueur le 1er novembre ; la dépense lui est rattachée. Les périodes restent
donc contiguës jusqu'à aujourd'hui : seul le futur peut avoir un trou.

**Rattachement** : à la création d'une période, les dépenses et allocations sans période dont la date est couverte lui
sont rattachées (une mise à jour par table).

Code : [`sync_sharing_periods`, `create_future_periods`, `delete_future_period`][svc], [`build_missing_periods`,
`build_future_periods`, `build_period_bounds`][domain], [`dispatch_period_sync`, `sync_group_periods`][tasks].
Tests : [`test_sharing_periods.py` (unit)][t-u-periods] (mois, février 2027 et 2028), [
`test_sharing_periods.py`][t-periods]
(création, suppression, rattachement, dispatch Celery).

### 3.2 Dans quelle période tombe une dépense ✅

```mermaid
flowchart TD
    A["Dépense datée D"] --> B{"Une période non close<br/>contient D ?"}
    B -- oui --> C["Cette période"]
    B -- non --> E{"D est avant la plus ancienne<br/>période non close ?"}
    E -- oui --> F["La plus ancienne période non close<br/>(la date est conservée)"]
    E -- non --> G["Aucune période : liée au groupe,<br/>attend la création de la période"]
```

| Cas (aujourd'hui : 15 septembre)                            | Résultat                                                                                                        |
|-------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------|
| Août n'est pas clos, dépense du 20 août                     | Imputée à **août** : elle change son calcul                                                                     |
| Dépense du 10 septembre                                     | **Septembre**                                                                                                   |
| Août clos, Alice retrouve en octobre une dépense du 28 août | Imputée à la **première période non close**, avec sa date du 28 août                                            |
| Dépense du 5 octobre, aucune période d'octobre              | Liée au groupe, **sans période** ; comptée quand octobre est créé                                               |
| Aucune période ouverte                                      | `ConflictError` ; impossible en régime normal (toute clôture crée d'abord les périodes manquantes, décision 51) |

- Une dépense **sans période** n'entre dans aucun solde mais reste visible dans `?sharing_group=` (le front la montre
  « en attente de période »). Son payeur doit avoir une part dans les règles de groupe en vigueur à sa date.
- Une période close verrouille ses dépenses et les allocations de revenu qu'elle compte (modifier, supprimer, délier :
  409). Une période passée non close se clôt **dans l'ordre** (§7.1).

Code : [`pick_booking_period`][domain], [`_resolve_shared_bookings`][svc-tx]. Tests : [
`test_sharing_bookings.py` (unit)][t-u-bookings],
[`test_sharing_transactions.py`][t-tx].

### 3.3 Lecture d'un groupe ✅

- `SharingGroupOut.periods` : **toutes** les périodes (ouvertes et closes), de la plus ancienne à la plus lointaine. Le
  front en déduit celles à clore (`status = open` et `ends_on < today`).
- `current_period_public_id` : la période qui couvre aujourd'hui, ou `null`.
- Une période **ouverte** se lit avec **ses** règles, ses revenus et ses paiements en direct, plus le report de la
  période
  close qui la précède. Une période **close** se lit dans son **snapshot** : plus rien n'est recalculé.
- `closure_public_id` sur chaque période réclamée par une clôture ; `closure` : la clôture en cours ; `GET /closures` :
  l'historique.
- Le coût d'une lecture est constant en requêtes (23 pour une ou 49 périodes, mesuré hors authentification : indicatif,
  non remesuré depuis les derniers lots).

Code : [`serialize_sharing_group`, `serialize_sharing_period`][serializers].

---

## 4. Dépenses partagées

**Exemple.** Le 10 septembre, Bob paie 30 € à la pharmacie et la lie au groupe (`sharing_group_public_id` à la création
ou au remplacement). Alice la voit dans la liste du groupe : le compte de Bob est masqué (`account = null`),
`paid_by_user_public_id` désigne Bob.

- Seule une **dépense** (`EXPENSE`) porte un groupe (CHECK en base, 422 dans le schéma).
- Le **payeur** est l'utilisateur qui crée la dépense, ou celui qui la **lie** au groupe, écrit sur la jambe **compte**
  (`postings.attributed_to_id`) ; la jambe catégorie n'en porte jamais. À la modification, le payeur est **conservé** si
  la dépense reste dans son groupe (un co-titulaire qui édite ne devient pas payeur).
- **Garde-fous** : membre `active` d'un groupe non archivé, payeur ayant une part dans les règles de la période (409
  sinon), devise du groupe (422).
- **Compte joint** (décision 66) : chaque titulaire du compte doit être membre `active` du groupe (un invité ne compte
  pas) et ne pas partir avant la date de la dépense. Sinon 409, avec un message destiné à l'interface :
  « Every holder of this account must be an active member of the group to share it » ou « A holder of this account
  leaves the group before the date of this expense ». Le contrôle se fait **à l'écriture** (création, modification,
  lien) : un titulaire ajouté au compte plus tard ne change rien aux dépenses déjà partagées, mais leur prochaine
  modification sera refusée tant qu'il n'est pas dans le groupe.
- **Modifier, supprimer** une dépense partagée : réservé aux membres `active` de son groupe (décision 67). Un
  co-titulaire hors du groupe obtient 409 « This expense is shared with a group you are not an active member of » :
  il ne peut ni la supprimer ni la sortir du groupe par un `PUT`.
- **Lier, délier** : `POST /groups/{id}/transactions` et `.../unlink` (100 ids au plus, tout ou rien, idempotent). Par
  le lien, une dépense d'un **autre** groupe : 409 (il faut la délier d'abord). Déliage refusé si la période est close.
  Un `PUT /api/transactions/{id}` avec un autre `sharing_group_public_id` la **déplace directement** (le payeur devient
  l'éditeur) ; un `PUT` sans `sharing_group_public_id` la sort du groupe.
- Écrire une dépense dans une période réclamée par une clôture en attente **suspend** la clôture (§7.5).

Code : [`create_transactions`, `update_transaction`, `_resolve_shared_bookings`, `_ensure_group_member`][svc-tx],
[`link_transactions_to_group`, `unlink_transactions_from_group`][svc], [`ensure_account_holders_take_part`,
`ensure_member_of_transaction_group`][domain]. Tests : [`test_sharing_transactions.py`][t-tx], [
`test_sharing_transaction_links.py`][t-links].

---

## 5. Règles de répartition et revenus

### 5.1 Trois modes ✅

| Mode             | Parts envoyées par le client         | Calcul                                                |
|------------------|--------------------------------------|-------------------------------------------------------|
| `equal`          | Aucune (une part par membre actif)   | Poids égaux                                           |
| `income_prorata` | Aucune                               | Proportionnel aux revenus alloués dans la **période** |
| `manual`         | `weight` par membre, **somme = 100** | Poids saisis                                          |

Les parts couvrent **exactement** les membres actifs. Le partage utilise le plus-fort-reste (`allocate_total`) : les
parts additionnent toujours le total, les égalités vont au plus petit id de membre. Exemple : 100 € entre trois membres
à
parts égales donnent 33,34 / 33,33 / 33,33 (le centime restant va au plus petit id).
Tests : [`test_sharing_income_shares.py` (unit)][t-u-income], [`test_sharing_balances.py` (unit)][t-u-balances].

### 5.2 Proposer, voter, appliquer ✅

- Un membre `active` d'un groupe non archivé **propose** ; il vote oui d'office. **Un seul refus rejette** ; tous les
  actifs d'accord acceptent ; les votes d'anciens membres sont ignorés. Un seul `pending` par groupe (décision 29).
- `POST /groups/{id}/terms` : `target_period_public_id` (**obligatoire**), `split_mode`, `zero_income_policy`
  (prorata seulement), `shares` (manuel seulement). Cible inconnue ou d'un autre groupe : 404 ; cible **close** : 409 ;
  part visant un membre non actif : 422 ; ancien membre ayant payé dans une période que les règles gouverneraient :
    409.
- Le type se fixe à la proposition d'après la date du jour :

| Cible                      | Type                          | Valent pour                                              | `effective_from` |
|----------------------------|-------------------------------|----------------------------------------------------------|------------------|
| Période en cours ou future | Règles de groupe « depuis P » | P et **toutes les périodes ouvertes suivantes**          | début de P       |
| Période passée non close   | `period_only`                 | cette période **seule** ; jamais les règles de référence | début de P       |

**Exemple.** Règles T1 depuis septembre ; périodes septembre, octobre, novembre. Alice fait accepter T2 « depuis
novembre », puis T3 « depuis octobre » : T2 est annulée (date d'effet ≥ celle de T3). Septembre reste sur T1, octobre et
novembre passent sur T3. Si Bob veut corriger **août** (passé, non clos), il propose des règles `period_only` : août
seul est concerné.

- **Remplacement** (décision 31) : des règles de groupe annulent les règles de groupe acceptées de date d'effet ≥ la
  leur ; des règles `period_only` annulent celles de la même période ; les deux familles ne se remplacent jamais.
- **Proposition périmée** (annulée à la proposition suivante, 409 au vote) : cible disparue, close ou, pour « depuis
  P »,
  terminée ; parts qui ne couvrent plus les membres actifs ; membre qui a payé dans une période gouvernée sans part.
- **Gel pendant un départ** : aucune proposition tant qu'un membre est en départ (§8).
- **Lecture** : `current_terms` (règles de groupe en vigueur aujourd'hui, jamais `period_only`), `upcoming_terms`,
  `pending_terms` ; chaque période se lit avec **ses** règles. La période de référence de l'arrivée et du départ d'un
  membre est la **dernière période commencée** (`find_current_sharing_period`), jamais une période future.
- Le groupe est verrouillé `FOR UPDATE` par **toute écriture** du groupe (règles, votes, réponse à une invitation,
  allocations, liens, périodes, départ, clôtures, dépenses partagées, suppression), sauf l'invitation.

Code : [`propose_sharing_terms`, `vote_on_sharing_terms`, `_settle_terms`][svc], [`pick_current_terms`,
`is_terms_outdated`, `supersede_accepted_terms`, `rebase_governed_periods`, `cancel_outdated_pending_terms`][domain].
Tests : [`test_sharing.py`][t-sharing] (règles « depuis P », `period_only`, remplacement, péremption, payeurs),
[`test_sharing_terms.py`][t-u-terms] et [`test_sharing_terms_targets.py`][t-u-targets] (unit).

### 5.3 Revenus et prorata ✅

Le prorata se calcule **par période**, sur les revenus alloués dans la période, jamais sur un instantané figé.

- **Allocation** : (groupe, membre, revenu, montant). Le revenu est une transaction `INCOME` d'un compte du titulaire,
  dans la devise du groupe. Une allocation par (groupe, revenu). Un co-titulaire d'un compte joint : un seul membre peut
  allouer un revenu donné à un groupe, l'autre obtient 409.
- **Plafond partagé** : la somme des allocations d'un revenu, **tous groupes et membres confondus**, ne dépasse pas son
  montant (422). Un revenu alloué ne peut changer de nature ni descendre sous cette somme (409). Le supprimer supprime
  ses
  allocations.
- **Période d'une allocation** : `pick_booking_period` sur la date du revenu, comme une dépense. Aucune période
  ouverte :
    409. Revenu daté après la dernière période : `NULL`, rattaché à la création de la période.
- **Modifier la date d'un revenu** recalcule la période de **chacune** de ses allocations (tous groupes). Une allocation
  dans une période close : 409. Un revenu saisi après la fin d'une période non close la fait changer de calcul.
- Le revenu d'un membre qui n'a pas de part dans la période est ignoré.

**Exemple (prorata).** Septembre : Alice alloue 3 000 €, Bob 1 000 € : poids 75 / 25. Dépenses partagées 200 €, toutes
payées par Alice : Alice doit 150 et a payé 200 (+50), Bob doit 50 et a payé 0 (−50).

**Aucun revenu dans la période.** Proposer `income_prorata` reste permis ; les soldes sont ceux d'un partage égal et
`prorata_unavailable = true`, **par période**.

**`zero_income_policy`** (votée avec les règles, `income_prorata` seulement, 422 sinon ; n'a d'effet que si le total des
revenus de la période est > 0). Exemple : Alice alloue 2 000 €, Bob rien ; Alice a payé 60 €, Bob 40 €.

| Politique            | Effet                                                  | Soldes             |
|----------------------|--------------------------------------------------------|--------------------|
| `reimburse` (défaut) | Bob, sans revenu, doit 0 ; ce qu'il paie est remboursé | Alice −40, Bob +40 |
| `exclude`            | Ce que Bob paie n'est pas compté dans le partage       | Alice 0, Bob 0     |

**Concurrence.** Verrous toujours dans le même ordre : groupe (s) par `group_id` croissant, **puis** la ligne de la
transaction (§9.5). Modifier ou supprimer une transaction verrouille d'un coup son groupe, ceux qu'alimentent ses
allocations et, pour un `PUT`, le groupe de destination. Si une écriture concurrente l'a liée entre-temps à un groupe
non verrouillé, la requête répond 409 « The transaction changed meanwhile: try again » (décision 68). Les
remboursements déjà faits entre membres ne sont déduits qu'à la clôture (§7).

Code : [`update_income_allocation`, `delete_income_allocation`][svc], [`build_split_weights`,
`build_excluded_member_ids`, `is_prorata_unavailable`, `resolve_zero_income_policy`][domain], [
`load_income_totals`, `lock_sharing_groups`][repo], [`_lock_for_write`][svc-tx].
Tests : [`test_sharing_income_allocations.py`][t-income] (plafond partagé, période, verrou d'une période close, soldes
du
prorata), [`test_sharing_income_shares.py` (unit)][t-u-income].

---

## 6. Soldes d'une période

Montants **signés** : > 0, le membre doit **recevoir** ; < 0, il doit **payer**.

| Terme        | Calcul                                                                |
|--------------|-----------------------------------------------------------------------|
| `paid`       | Ce que le membre a payé dans la période (dépenses dont il est payeur) |
| `due`        | Sa part du total, selon les règles de la période                      |
| `carried_in` | Reporté de la période **close** précédente                            |
| `net`        | `paid − due + carried_in`                                             |
| `settled`    | Virements reçus moins envoyés (déclarés dans une clôture)             |
| résiduel     | `net − settled` (= reporté + abandonné)                               |

**Exemple (septembre, égalitaire à deux).** Alice a payé 120 €, Bob 30 € : total 150, chacun doit 75. Alice : 120 − 75 =
**+45**. Bob : 30 − 75 = **−45**. Bob doit 45 € à Alice. Les soldes d'une période **ouverte** ne déduisent aucun
remboursement : il n'existe qu'une fois déclaré dans une clôture.

Code : [`build_balance_lines`, `build_live_lines`][domain], [`load_paid_totals`][repo] (paiements groupés par **user**,
parts
par **membre** : convertir avant le calcul). Tests : [`test_sharing_balances.py` (unit)][t-u-balances].

---

## 7. Clôture et virements

### 7.1 Principe et lot ✅

Une période passée se clôt quand les membres se sont remboursés (ou ont décidé de ne pas le faire) **et** décident de la
clore. Jamais d'office, jamais unilatéralement. La clôture se fait **après** le virement réel : l'application
retranscrit un acte déjà fait.

Une clôture porte un **lot de périodes**, est **unanime** et il n'y en a qu'**une en cours** par groupe. Le lot est les
plus anciennes périodes ouvertes, **sans trou**, chacune **terminée** (`ends_on < today` : le jour de fin n'est pas
« terminé »). Les périodes closes forment donc toujours un préfixe, ce qui garde `pick_booking_period` juste.
**Exemple.** Juin, juillet et août ouverts, on est le 15 septembre : {août} seul est refusé (409) ; {juin}, {juin,
juillet}
ou {juin, juillet, août} sont acceptés. La période en cours et les futures ne se closent jamais.

### 7.2 Cycle de vie ✅

```mermaid
stateDiagram-v2
    [*] --> pending: création (le créateur confirme d'office)
    pending --> completed: tous ont confirmé, chaque virement a son compte, départs soldés (carry)
    pending --> suspended: une écriture change le solde du lot
    suspended --> pending: reprise (confirmations à refaire)
    pending --> cancelled: annulation ou nouveau membre
    suspended --> cancelled: annulation ou nouveau membre
    completed --> [*]
    cancelled --> [*]
```

**Création** (`POST /groups/{id}/closures`) : périodes, `remainder_policy` (`carry` par défaut, ou `waive`), et
éventuellement les virements **du créateur**. Elle crée d'abord les mois manquants jusqu'à aujourd'hui : un mois
absent ne peut pas masquer un trou dans le lot. Le créateur confirme d'office : un groupe d'un seul membre est clos
immédiatement. Un membre non `active` obtient 409, un étranger 404. La politique du reste ne se modifie pas : on annule
et on
recrée.

### 7.3 Calcul : chaînage et politique du reste ✅

Période par période, de la plus ancienne à la plus récente : `net = paid − due + carried_in`, résiduel =
`net − settled`.
Le résiduel de chaque période alimente le `carried_in` de la suivante. Les virements s'attachent à la **dernière**
période.
Son résiduel est **reporté** (`carry`) ou **abandonné** (`waive`), jamais celui des périodes intermédiaires. La somme
des
résiduels est toujours nulle.

| Situation                                             | `carry`                                         | `waive`                |
|-------------------------------------------------------|-------------------------------------------------|------------------------|
| Bob doit 50, 120 et 30 sur trois périodes et vire 200 | résiduels de Bob −50, −170, puis −200 + 200 = 0 | idem                   |
| Fraction : Bob doit 100 et vire 50                    | Bob doit encore 50 en septembre                 | les 50 sont abandonnés |
| Trop-versé : Bob doit 49,67 et vire 50                | +0,33 reporté pour Bob                          | +0,33 abandonné        |
| Aucun virement (10 € que personne ne veut virer)      | 10 € reportés                                   | 10 € abandonnés        |

Les paires se compensent : si Alice doit 30 en juin, Bob 10 en juillet, Alice 20 en août et Bob 30 en septembre, la
chaîne
donne −30, −20, −40, −10 pour Alice et un seul virement de 10 € d'Alice à Bob ramène la dernière période à 0.
Code : [`build_closure_lines`, `build_lot_residuals`, `build_carried_in`, `pick_closure_periods`][domain].
Tests : [`test_sharing_closures.py` (unit)][t-u-closures] (chaînage, résiduels, éligibilité).

### 7.4 Virements de règlement ✅

```mermaid
sequenceDiagram
    actor Bob
    participant App
    actor Alice
    Note over Alice,Bob: Bob doit 45 € à Alice pour septembre
    Bob->>Alice: Virement réel de 45 € (hors application)
    Alice->>App: Crée la clôture de septembre (elle confirme d'office)
    Bob->>App: Déclare le virement : compte source, 45 €, date réelle
    App-->>Alice: Confirmations des autres effacées, Bob confirme
    Alice->>App: Accepte le virement : choisit son compte (vaut confirmation)
    App-->>App: Tous ont confirmé : snapshot écrit, septembre est clos
```

- **Déclaration** (`POST …/transfers`, ou `transfers` à la création) : `to_user_public_id`, `from_account_public_id` (un
  compte du débiteur), `amount` (> 0, 2 décimales, **libre**), `transferred_on` (la date réelle sur les comptes
  bancaires, jamais dans le futur : 422). Seul un membre qui **doit** (résiduel < 0 après les virements déjà déclarés)
  déclare, vers un membre à qui l'on doit : 409 sinon. `suggested_amount` = le plus petit de ce que le débiteur doit et
  de ce que le créditeur doit recevoir ; le montant déclaré peut s'en écarter. Plusieurs virements par paire sont
  permis.
- **Acceptation** (`POST …/transfers/{id}/accept`) : seul le destinataire (409 sinon), avec un compte qu'il détient (404
  sinon) et différent du compte source (409). Elle crée une transaction `TRANSFER` **non partagée** : libellé
  `Settlement – {nom du groupe}`,
  description `Periods 2026-09, 2026-10`, date `transferred_on`, devise du groupe. Elle vaut sa confirmation.
- **Retrait** (`DELETE …/transfers/{id}`) : le déclarant seul, tant que le compte cible n'est pas choisi. Le virement
  est **supprimé** (pas passé à `cancelled`).
- **Confirmations** (décision 45) : déclarer un virement efface celles des autres, et le déclarant confirme (il
  connaît l'état qu'il déclare). Retirer un virement efface **toutes** les confirmations, celle du déclarant comprise :
  retirer veut dire « je n'ai pas fini ». Exemple : Bob retire un virement de 45 € pour en déclarer un de 50 € ; si
  Alice reconfirmait entre-temps, la clôture ne s'achève pas sans lui.
- **Un virement couvre tout le lot** : une transaction pour le lot, suivi par la clôture.
- **Verrou** : un virement dont le règlement n'est pas `cancelled` ne se modifie ni ne se supprime (409), même après la
  clôture. `TransactionOut.sharing_settlement_public_id` l'indique.
- **Masquage** : dans `closure.transfers`, `from_account` n'est vu que par le débiteur et `to_account` que par le
  créditeur. La transaction du virement suit la règle générale (§2.4) : chacun n'y voit que son compte, même après
  l'annulation de la clôture ou la suppression du groupe.

**Trois membres.** Septembre : Alice a payé 150 €, Bob 30 €, Clara 0 : chacun doit 60. Alice +90, Bob −30, Clara −60.
`build_suggested_transfers` apparie le plus gros débiteur au plus gros créditeur (égalités par id de membre) : Clara →
Alice
60 €, puis Bob → Alice 30 € (au plus n − 1 virements, résultat stable). Rien n'oblige à déclarer les virements
suggérés : la clôture exige seulement que chaque virement **déclaré** soit accepté et que tous les membres actifs
aient confirmé, ce qu'ils doivent refaire après chaque déclaration. Ce qui reste dû suit la politique du reste.

Code : [`declare_transfer`, `accept_transfer`, `withdraw_transfer`][svc-closures], [`build_suggested_transfers`,
`ensure_transfer_direction`, `ensure_transfer_date`][domain]. Tests : [`test_sharing_settlements.py`][t-settlements]
(fraction, trop-versé, multi-périodes, trois membres, comptes, masquage, verrou, annulation), [
`test_sharing_closures.py` (unit)][t-u-closures]
(propriété sur 200 graines : somme nulle, au plus n − 1 virements, déterministe).

### 7.5 Suspension, reprise, annulation, nouveau membre ✅

- **Suspension** (décision 46) : quand la clôture est `pending`, toute écriture qui change le solde d'une période du lot
  la **suspend** et efface les confirmations ; les virements déjà acceptés restent, leurs transactions restent
  verrouillées. Sont concernées : dépense créée, supprimée, liée ou déliée ; dépense modifiée **si** son groupe, sa
  période, sa nature, son payeur ou ses montants changent (un libellé ou une catégorie ne suspendent pas) ; allocation
  de
  revenu créée, modifiée (montant ou période) ou retirée ; règles acceptées pour une période du lot. Une écriture hors
  lot
  ne change rien. Le front lit `closure.status` et `closure.period_public_ids` pour **avertir avant l'envoi**.
  **Exemple.** Alice a créé la clôture d'août ; Bob ajoute une dépense datée du 28 août : la clôture passe `suspended`,
  les confirmations sont effacées.
- **Reprise** (`POST …/resume`) : tout membre actif remet la clôture en `pending` sur les soldes recalculés ; elle **ne
  vaut
  pas confirmation** : tous confirment à nouveau.
- **Annulation** (`DELETE …/closures/{id}`) : tout membre actif, tant que la clôture est `pending` ou `suspended` :
  périodes libérées, virements `cancelled`. Un virement déjà accepté **reste une transaction ordinaire** (lien conservé,
  `SET NULL` à sa suppression).
- **Nouveau membre** (décision 47) : accepter une invitation annule la clôture en cours. Un refus ne change rien.

Code : [`suspend_pending_closure`][repo], [`_suspend_closures`][svc-tx], [`resume_closure`,
`cancel_closure`][svc-closures].
Tests : [`test_sharing_closure_suspension.py`][t-suspension] (suspension, reprise, nouveau membre, suppression de
groupe, **déplacement d'une dépense vers** une période du lot).

### 7.6 Finalisation ✅

Sous le verrou du groupe : (1) crée les périodes manquantes et rattache ce qui attendait ; (2) vérifie que le lot est
toujours les plus anciennes périodes ouvertes, sans trou, terminées ; (3) écrit un **snapshot** par période et par
membre concerné (part, report ou virement dans le lot) ; (4) passe les périodes à `closed` ; (5) passe les règlements
acceptés à `confirmed` ; (6) fait passer `left` les membres dont le départ est atteint (§8) ; (7) passe la clôture à
`completed` ; (8) annule les propositions de règles devenues périmées (`cancel_outdated_pending_terms` : cible close,
etc.), jugées avec les membres **encore actifs** après l'étape 6. Une dépense oubliée datée d'une période close est
ensuite imputée à la première période ouverte
et le report s'affiche en direct dans la période suivante.
Code : [`_complete_if_ready`, `_complete_closure`][svc-closures]. Tests : [`test_sharing_closures.py`][t-closures]
(création,
confirmation, report, abandon, ordre, historique).

---

## 8. Départ d'un membre

Un membre ne part pas sur-le-champ. Il **demande** à partir et reste `active`, avec tous ses droits, jusqu'à la
clôture qui atteint le **dernier jour du mois de sa demande** (`leaves_on`). Les périodes **suivantes** tournent déjà
sans
lui : il n'y a donc ni membre sorti avec un solde ouvert, ni payeur `left` dans une période ouverte.

```mermaid
sequenceDiagram
    actor Clara
    participant App
    actor Alice
    Clara->>App: 17 oct. : demande de départ
    App-->>App: leaves_on = 31 oct., règles sans Clara dès le 1er nov.
    Note over Clara,Alice: Jusqu'à la clôture d'octobre, Clara garde tous ses droits
    Alice->>App: 3 nov. : crée la clôture d'octobre
    Clara->>App: Confirme (dernière confirmation)
    App-->>App: Clôture achevée : Clara passe left
    App-->>Clara: 204, le groupe n'est plus visible
```

**Exemple.** Alice, Bob et Clara en `equal`. Le 17 octobre, Clara demande à partir : `leaves_on = 2026-10-31`. Septembre
et octobre gardent Clara (parts, clôture, virements). Les règles dérivées sans Clara commencent le 1er novembre.

### 8.1 La demande ✅

`POST /groups/{id}/leave`, corps optionnel `{"successor_user_public_id": "…"}`, sous verrou du groupe, dans l'ordre :

1. **Contrôles** : groupe non archivé, membre actif, pas déjà en départ, au moins un autre membre actif qui **reste**
   (hors
   membres déjà en départ : deux départs successifs ne vident pas le groupe). Le dernier membre ne peut que supprimer
   le groupe, et seulement s'il en est le créateur et qu'aucune période n'est close ; sinon il reste bloqué tant que
   l'archivage n'existe pas (§10.2).
2. **Créatrice** : elle doit nommer un successeur, **même s'il ne reste qu'un autre membre** (422 sinon : « The creator
   must name a successor »). Le successeur est un autre membre actif qui ne part pas. Un autre membre n'en nomme pas
   (422). Le passage de flambeau (`created_by_id`) se fait **à la demande** ; annuler ne rend pas le rôle.
3. **Bloquants** : 409 `LeaveBlockedError` si le groupe a des dépenses **datées après le dernier jour du mois** que le
   membre a payées ou qui ont été payées depuis un compte qu'il détient (compte joint, même payé par un autre), ou des
   revenus qu'il a alloués au groupe datés après ce jour. La réponse nomme ces transactions pour que le client propose
   de les délier :
   ```json
   {"detail": "Transactions dated after the month of the leave are still shared with the group",
    "expense_public_ids": ["…"], "income_public_ids": []}
   ```
   Exemple : Clara a saisi à l'avance une dépense du 5 novembre ; elle la délie (`POST …/transactions/unlink`), puis
   redemande.
4. La proposition de règles en attente est **annulée**.
5. **Règles** : les règles acceptées qui commencent après la période de référence (seules des périodes futures
   peuvent les utiliser) perdent la part de Clara **sur place** ; sinon des règles dérivées sans elle, effectives le
   lendemain de `leaves_on`, sont créées et les périodes suivantes y sont
   rattachées. En `manual`, son poids est **redistribué au prorata**, au centime, pour garder la somme à 100 : Alice 50,
   Bob 30, Clara 20 → Alice 62,50, Bob 37,50. 409 si les autres n'ont plus aucun poids : il faut d'abord proposer de
   nouvelles règles (ce qui est possible, le gel ne commence qu'à la demande).
6. `leaves_on` est posé ; la réponse est la vue du groupe.

### 8.2 Pendant le mois ✅

Aucune proposition de règles (409 : une ligne de règles sert à plusieurs périodes, elle ne peut pas changer en plein
milieu d'un départ). Ses dépenses et allocations de revenu datées après le mois sont refusées (409, pas de part dans ces
périodes), de même que les dépenses datées après le mois d'un compte joint qu'il détient, même saisies par un autre
titulaire (§4). Ce qui touche aux périodes du lot ne change pas. `SharingMemberOut.leaves_on` informe les autres.

### 8.3 Annuler ✅

`DELETE /groups/{id}/leave`, jusqu'au **dernier jour du mois de la demande (inclus)**. Clara revient avec une **part
neutre** dans les règles qui suivent (`equal` : retour à l'identique ; `manual` : poids 0, le groupe doit re-proposer).
Passé le mois : 409 « The month of your leave is over », les périodes suivantes ayant déjà tourné sans elle.

### 8.4 La sortie ✅

À l'achèvement d'une clôture qui atteint `leaves_on` (§7.6), Clara passe `left` : `left_at` posé, `leaves_on` vidé.

- **Avec `carry`**, une clôture entièrement confirmée **attend** tant que Clara a un résiduel non nul après les
  virements (aucune tolérance). Exemple : Clara doit 20 € ; `closure.unsettled_departure_user_public_ids = [Clara]`.
  Elle déclare un virement de 20 € à Alice, ce qui efface les confirmations des autres : Alice l'accepte (ce qui vaut
  sa confirmation) et Bob doit **reconfirmer**. Ou la clôture est annulée puis recréée en `waive`. `waive` ne bloque
  rien.
- Un lot qui couvre aussi des mois **après** son départ la fait partir quand même : elle n'a pas de part dans ces mois,
  son résiduel suit la chaîne.
- **204** : l'opération qui fait partir son appelant (la dernière confirmation, ou l'acceptation du dernier virement)
  répond **204 sans corps**, car il ne peut plus lire le groupe. Les autres membres reçoivent la vue du groupe.
- Ensuite, 404 sur le groupe pour Clara.

**Limite connue.** Modifier la date d'un revenu déjà alloué par le sortant pour la passer après son mois déplace
l'allocation dans une période où il n'a pas de part : le prorata l'ignore, rien n'est bloqué.

Code : [`request_group_leave`, `cancel_group_leave`, `_release_member_from_rules`][svc], [`_departures_settled`,
`_group_view_unless_left`][svc-closures], [`list_leave_blockers`][repo], domaine : [`build_leaves_on`,
`ensure_can_request_leave`, `ensure_can_cancel_leave`, `ensure_valid_successor`, `ensure_nothing_blocks_leave`,
`ensure_income_not_after_leave`, `ensure_no_pending_leave`, `build_shares_without_member`, `remove_member_share`,
`pick_departing_members`, `list_unsettled_departures`][domain], erreur : [`LeaveBlockedError`][errors-domain] et son
gestionnaire [`_handle_leave_blocked`][errors-api].
Tests : [`test_sharing_leave.py` (unit)][t-u-leave] (règles pures, redistribution manuelle, mutations),
[`test_sharing_leave.py`][t-leave] (demande, règles sans le membre, règles futures modifiées sur place, créatrice,
dernier membre, bloquants, annulation, passage `left`, `carry` qui attend, 204 pour une confirmation et pour une
acceptation), [`test_leave_blocked_response.py` (unit)][t-leave-api] (corps du 409).

---

## 9. Référence

### 9.1 API (préfixe `/api/sharing`) ✅

| Méthode       | Route                                                 | Rôle                                                       |
|---------------|-------------------------------------------------------|------------------------------------------------------------|
| GET           | `/groups`                                             | Liste                                                      |
| POST          | `/groups`                                             | Création (201)                                             |
| GET           | `/groups/{id}`                                        | Détail                                                     |
| DELETE        | `/groups/{id}`                                        | Suppression (créatrice)                                    |
| POST          | `/groups/{id}/members`                                | Invitation (201)                                           |
| PATCH         | `/groups/{id}/members/me`                             | Accepter ou refuser                                        |
| POST          | `/groups/{id}/terms`                                  | Proposer des règles                                        |
| POST          | `/groups/{id}/terms/{terms_id}/votes`                 | Voter (201)                                                |
| GET           | `/groups/{id}/income-allocations`                     | Mes allocations                                            |
| PUT / DELETE  | `/groups/{id}/income-allocations/{transaction_id}`    | Créer ou remplacer, retirer                                |
| POST          | `/groups/{id}/transactions` et `/transactions/unlink` | Lier, délier des dépenses                                  |
| POST          | `/groups/{id}/periods`                                | Créer 1 à 24 périodes (201)                                |
| DELETE        | `/groups/{id}/periods/{period_id}`                    | Supprimer une période qui n'a pas commencé                 |
| GET / POST    | `/groups/{id}/closures`                               | Historique ; créer une clôture (201)                       |
| POST          | `/groups/{id}/closures/{closure_id}/confirmations`    | Confirmer (201) ; **204** si l'appelant part               |
| DELETE        | `/groups/{id}/closures/{closure_id}`                  | Annuler                                                    |
| POST          | `/groups/{id}/closures/{closure_id}/resume`           | Reprendre une clôture suspendue                            |
| POST          | `/groups/{id}/closures/{closure_id}/transfers`        | Déclarer un virement (201)                                 |
| POST          | `…/transfers/{transfer_id}/accept`                    | Accepter : choisir son compte ; **204** si l'appelant part |
| DELETE        | `…/transfers/{transfer_id}`                           | Retirer un virement non accepté                            |
| POST / DELETE | `/groups/{id}/leave`                                  | Demander son départ ; l'annuler                            |

Côté transactions : `sharing_group_public_id` à la création et au remplacement,
`GET /api/transactions?sharing_group=<uuid>` ; `TransactionOut` porte `sharing_group_public_id`,
`sharing_settlement_public_id`, `paid_by_user_public_id` et `sharing_income_allocations` (groupe, montant).

Les endpoints d'écriture renvoient `SharingGroupOut` (relu), sauf :

| Endpoint                                                  | Réponse                                       |
|-----------------------------------------------------------|-----------------------------------------------|
| `DELETE /groups/{id}`, `DELETE …/income-allocations/{id}` | 204 sans corps                                |
| `PATCH /groups/{id}/members/me`                           | `SharingInvitationOut` (statut, dates)        |
| `PUT …/income-allocations/{id}`                           | `SharingIncomeAllocationOut`                  |
| `POST …/transactions`, `POST …/transactions/unlink`       | `SharingTransactionsChangedOut` (ids changés) |
| `POST …/confirmations`, `POST …/accept`                   | 204 si l'appelant vient de quitter le groupe  |

Statuts : 201 pour la création d'un groupe, l'invitation, le vote, la création de périodes, la création d'une clôture,
la confirmation et la déclaration d'un virement ; 200 ailleurs.

**Contrats.**

- `POST /terms` : `target_period_public_id` obligatoire ; `equal` et `income_prorata` sans parts ; `manual` :
  `shares = [{user_public_id, weight}]` ; `zero_income_policy` optionnel (prorata). Refusés (422, `extra: forbid`) :
  `period_unit`, `period_count`, `apply_immediately`.
- `POST /closures` : `period_public_ids` (≥ 1), `remainder_policy`, `transfers` (optionnel : ceux **du créateur**, même
  forme
  que `POST …/transfers` : `to_user_public_id`, `from_account_public_id`, `amount`, `transferred_on`). 404 période
  inconnue ;
  409 clôture déjà en cours, période non éligible, membre non actif ; 422 corps invalide ou date future. Tout ou rien.
- `POST …/accept` : `to_account_public_id`.
- Sorties : `SharingGroupOut.closure` (en cours ou `null`) et `GET /closures` : `public_id`, `status`,
  `remainder_policy`,
  `created_by_public_id`, `created_at`, `decided_at`, `period_public_ids` (vide après annulation), `confirmations`,
  `residuals` (en direct tant que la clôture est en cours, lus dans le snapshot ensuite), `suggested_transfers` (en
  cours),
  `transfers`, `unsettled_departure_user_public_ids` (en cours). `SharingBalanceOut` porte `carried_out_amount` et
  `waived_amount` ; `SharingPeriodOut` porte `closure_public_id` ; `SharingMemberOut` porte `leaves_on`.

Code : [routes][router], [schémas][schemas], [serializers][serializers].

### 9.2 Modèle de données ✅

| Table                           | Rôle                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
|---------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `sharing_groups`                | `public_id`, nom, devise, `created_by_id` (SET NULL), `archived_at`                                                                                                                                                                                                                                                                                                                                                                                                                               |
| `sharing_group_members`         | Jamais supprimés. Statuts `invited` / `active` / `left`. Unique (group, user). `leaves_on` (date, nullable) : dernier jour du mois de départ ; CHECK `ck_sharing_members_leaves_on_active` (seulement pour un membre `active`) ; vidé au passage à `left`                                                                                                                                                                                                                                         |
| `sharing_terms`                 | Règles : statut, `split_mode`, `zero_income_policy`, `effective_from`, `period_only`, `target_period_id`, `proposed_by_id`, `decided_at`. FK composite `(group_id, target_period_id)` → `sharing_periods(group_id, id)`, `MATCH SIMPLE`, `ON DELETE SET NULL (target_period_id)`. Index partiels : un seul `pending` par groupe ; un seul `accepted` par (groupe, `effective_from`) parmi les règles de groupe, et autant parmi les `period_only`                                                 |
| `sharing_terms_shares`          | Une ligne par membre : `weight` (manuel seulement, CHECK entre 0 et 100). Une part `equal` ou `income_prorata` ne porte aucune valeur                                                                                                                                                                                                                                                                                                                                                             |
| `sharing_terms_votes`           | Un vote par (règles, membre)                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| `sharing_periods`               | `starts_on` / `ends_on` inclusifs (CHECK `ends_on >= starts_on`), statut `open` / `closed`, `closed_at`, `terms_id` (RESTRICT), `closure_id` (FK composite `(group_id, closure_id)`, `SET NULL (closure_id)`), exclusion anti-chevauchement (gist), unique (group, starts_on), unique (group, id)                                                                                                                                                                                                 |
| `sharing_period_balances`       | Snapshot, une ligne par membre concerné (part, report ou virement) : `paid`, `due`, `carried_in`, `settled`, `carried_out_amount`, `waived_amount`. CHECK d'identité `paid − due + carried_in − settled = carried_out + waived` ; CHECK `carried_out = 0 OR waived = 0`                                                                                                                                                                                                                           |
| `sharing_closures`              | `public_id`, statut `pending` / `suspended` / `completed` / `cancelled`, `remainder_policy`, `created_by_id` (membre), `decided_at`. Index unique partiel : **une seule clôture en cours** par groupe                                                                                                                                                                                                                                                                                             |
| `sharing_closure_confirmations` | Une ligne par (clôture, membre)                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `sharing_settlements`           | Un virement déclaré : `closure_id` (CASCADE), membres source et cible, `suggested_amount`, `amount` (libre), `transferred_on`, statuts `requested` / `awaiting_confirmation` / `confirmed` / `cancelled`, comptes source et cible (RESTRICT), `transaction_id` (`SET NULL`, unique), `created_by_id`, `confirmed_at`. CHECK : membres distincts, `amount > 0 AND suggested_amount > 0`, compte cible et transaction présents hors `requested` / `cancelled`. Plusieurs virements par paire permis |
| `sharing_income_allocations`    | (groupe, membre, revenu, montant). Unique (groupe, transaction). CHECK `amount > 0`. `transaction_id` CASCADE (supprimer le revenu supprime ses allocations), `member_id` RESTRICT (d'où leur suppression avant celle du groupe). `period_id` nullable, FK composite `SET NULL (period_id)`                                                                                                                                                                                                       |
| `transactions`                  | `sharing_group_id` + `sharing_period_id` nullable (FK composite `MATCH SIMPLE`, `SET NULL (sharing_period_id)`). CHECK : dépense seulement ; pas de période sans groupe                                                                                                                                                                                                                                                                                                                           |
| `recurring_transactions`        | `sharing_group_id` (RESTRICT), CHECK `ck_recurring_sharing_not_transfer` (autorise un revenu, contrairement aux transactions) : colonne morte tant que le lot 7 n'est pas fait (§10.1)                                                                                                                                                                                                                                                                                                            |
| `postings.attributed_to_id`     | **Source unique du payeur**, sur la jambe compte uniquement                                                                                                                                                                                                                                                                                                                                                                                                                                       |

**Période nullable.** Une dépense peut porter un groupe **sans** période. `ON DELETE SET NULL (colonne)` (PostgreSQL ≥
15,
le projet est en **18.4**) remet la période à `NULL` sans toucher au groupe ; un `SET NULL` sans liste de colonnes
viderait
aussi le groupe. Détacher d'un groupe remet groupe, période et payeur à `NULL`.

**Migrations** (écrites à la main ; l'autogenerate oublie les CHECK, `btree_gist`, les noms de FK, les types enum) :

| Révision                                                                       | Effet                                                                                                                            |
|--------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------|
| [`a8995413d1b1`](../migrations/versions/a8995413d1b1_create_sharing_tables.py) | Tables initiales                                                                                                                 |
| `f113bfbd958e`                                                                 | `sharing_income_allocations`                                                                                                     |
| `f66edf122865`                                                                 | `sharing_terms.zero_income_policy`                                                                                               |
| `3199070cfb5a`                                                                 | CHECK : seule une dépense appartient à un groupe                                                                                 |
| `a6867d6f0175`                                                                 | Période nullable ; downgrade destructif (détache les dépenses sans période)                                                      |
| `e816f09e7640`                                                                 | Supprime `sharing_terms_shares.declared_income` ; downgrade destructif                                                           |
| `9ee8b990725f`                                                                 | `period_only`, `target_period_id`, index unique scindé en deux                                                                   |
| `9feedf9d0d7e`                                                                 | Supprime la durée des règles (`period_unit`, `period_count`)                                                                     |
| `044ef317e542`                                                                 | Supprime `sharing_periods.merged_count`                                                                                          |
| [`5b0e8c7a2d14`](../migrations/versions/5b0e8c7a2d14_sharing_closures.py)      | Clôtures, confirmations, `closure_id`, report et abandon ; **refuse de s'exécuter** si `sharing_settlements` contient des lignes |
| `7d2f4a9c1e38`                                                                 | `transferred_on` ; `transaction_id` en `SET NULL`                                                                                |
| `3c9e5b1d7a42`                                                                 | Retire `SETTLED` et `settled_at` (recrée le type enum à deux valeurs)                                                            |
| `4e8a1c6d9b53`                                                                 | `sharing_group_members.leaves_on` et sa CHECK                                                                                    |

Code : [modèles][models].

### 9.3 Architecture du code ✅

`routers → services → repositories → models`, plus `domain` (pur, sans I/O) et `serializers`.

| Couche       | Fichier                                                                    | Contenu                                                              |
|--------------|----------------------------------------------------------------------------|----------------------------------------------------------------------|
| Domaine      | [`app/domain/sharing.py`][domain]                                          | Règles pures : imputation, parts, soldes, clôture, virements, départ |
| Erreurs      | [`app/domain/errors.py`][errors-domain], [`app/api/errors.py`][errors-api] | Exceptions métier et leur traduction HTTP                            |
| Services     | [`app/services/sharing.py`][svc]                                           | Groupes, membres, règles, revenus, périodes, départ                  |
|              | [`app/services/sharing_closures.py`][svc-closures]                         | Clôtures et virements                                                |
|              | [`app/services/transactions.py`][svc-tx]                                   | Écriture des dépenses partagées                                      |
| Repositories | [`app/repositories/sharing.py`][repo]                                      | SQL, accès, verrous                                                  |
| Modèles      | [`app/models/sharing.py`][models]                                          | Tables                                                               |
| Schémas      | [`app/schemas/sharing.py`][schemas]                                        | Entrées (`extra="forbid"`) et sorties                                |
| Serializers  | [`app/serializers/sharing.py`][serializers]                                | Modèles → sorties, masquage, snapshot                                |
| Routes       | [`app/routers/sharing.py`][router]                                         | HTTP uniquement, un appel de service                                 |
| Celery       | [`app/worker/tasks.py`][tasks]                                             | Périodes (00:20) et récurrences (00:10)                              |

- **Routers** : HTTP seulement. **Services** : orchestration, **seuls à `commit`**, un appel = une transaction,
  renvoient
  des modèles Pydantic. **Repositories** : SQL, prédicats d'accès, options de chargement ; jamais de `commit` ni
  d'`HTTPException` ; `flush` autorisé. **Domaine** : n'importe ni `Session` ni `fastapi` ; le service l'importe sous
  `import app.domain.sharing as sharing_domain`.
- **Heure injectée** : `today` / `now`, valeur par défaut posée à la frontière du service, **seulement si elle est lue**
  (décision 34). Le router ne la passe pas.
- Un `PUT` remplace entièrement la ressource (`update_*`). Les ids publics (`public_id: UUID`) sortent seuls ; les
  membres
  sont identifiés par le `public_id` de leur **user**. Un champ requis ajouté à un schéma `*Out` doit être renseigné par
  son
  serializer : vérifier le point de construction.

**Erreurs.**

| Exception           | HTTP | Usage                                                                                                        |
|---------------------|------|--------------------------------------------------------------------------------------------------------------|
| `NotFoundError`     | 404  | Groupe, transaction, allocation absents **ou inaccessibles**                                                 |
| `ConflictError`     | 409  | État interdisant l'opération (archivé, période close, pas de part…)                                          |
| `InvalidInputError` | 422  | Entrée bien formée mais contraire à une règle (devise, somme des poids, successeur invalide…)                |
| `ForbiddenError`    | 403  | le membre voit déjà le groupe (suppression réservée à la créatrice)                                          |
| `LeaveBlockedError` | 409  | Sous-classe de `ConflictError` : départ refusé ; le corps ajoute `expense_public_ids` et `income_public_ids` |

### 9.4 Tests ✅

- `tests/unit` (sans base), `tests/integration` (PostgreSQL réel, rollback par test), `tests/api` (TestClient).
- Fixtures `alice`, `bob`, `group` dans [`tests/conftest.py`][t-conftest] (`today = date(2026, 9, 15)`), usines dans
  [`tests/factories.py`][t-factories], lecture de la période courante dans [`tests/sharing_views.py`][t-views].
- Toute date « courante » est **injectée** (`today=...`). Un test qui appelle un service sans `today` utilise la vraie
  date : l'écrire de façon indépendante du jour.
- Le schéma de test est créé par `Base.metadata.create_all` (pas par Alembic) : les contraintes ajoutées par migration
  (CHECK, `MATCH SIMPLE`, `SET NULL (colonne)`) doivent **aussi** être déclarées dans les modèles.
- Toute règle d'accès se teste avec **deux groupes**. Chaque bug corrigé apporte son test. Les mutants qui survivent à
  un
  test de mutation (garde, signe, statut, masquage, point d'accroche de la suspension) donnent chacun un test.
- Un test hors du bundle peut figer l'ancien comportement : avant de retirer un champ ou une fonction, lancer un
  `git grep`
  (insensible à la casse) sur `app` et `tests`.

| Fonctionnalité                                                        | Tests                                                                                                                                                                |
|-----------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Groupes, invitations, règles (vote, cibles, remplacement, péremption) | [`test_sharing.py`][t-sharing]                                                                                                                                       |
| Domaine des règles et des cibles                                      | [`test_sharing_terms.py`][t-u-terms], [`test_sharing_terms_targets.py`][t-u-targets]                                                                                 |
| Arrivée d'un membre                                                   | [`test_sharing_member_cover.py`][t-member-cover], [unit][t-u-cover], [`test_sharing_members.py`][t-u-members]                                                        |
| Périodes                                                              | [`test_sharing_periods.py`][t-periods], [unit][t-u-periods]                                                                                                          |
| Imputation et dépenses partagées                                      | [`test_sharing_transactions.py`][t-tx], [`test_sharing_transaction_links.py`][t-links], [`test_sharing_bookings.py`][t-u-bookings]                                   |
| Revenus et prorata                                                    | [`test_sharing_income_allocations.py`][t-income], [`test_sharing_income_shares.py`][t-u-income]                                                                      |
| Soldes                                                                | [`test_sharing_balances.py`][t-u-balances]                                                                                                                           |
| Clôtures, virements, suspension                                       | [`test_sharing_closures.py`][t-closures], [`test_sharing_settlements.py`][t-settlements], [`test_sharing_closure_suspension.py`][t-suspension], [unit][t-u-closures] |
| Départ                                                                | [`test_sharing_leave.py`][t-leave], [unit][t-u-leave], [`test_leave_blocked_response.py`][t-leave-api]                                                               |

### 9.5 Pièges connus ✅

**Base et migrations**

- `EXISTS` non corrélé dans un prédicat d'accès : tout le monde voit tout. Utiliser `Relation.any(...)` ou corréler.
- FK composite : jamais la période seule, le groupe peut être seul. Pour **détacher**, remettre les deux à `NULL` ;
  un `SET NULL` sans liste de colonnes viderait aussi le groupe.
- Supprimer une période : passer par `delete_sharing_periods` (Core), puis `db.expunge`. C'est la base qui remet à
  `NULL` la période de ce qui la référence (`SET NULL (colonne)`) ; l'ORM ne le ferait pas.
- Une FK **cyclique** (`sharing_terms.target_period_id` ↔ `sharing_periods.terms_id`) se déclare avec `use_alter=True` ;
  deux FK
  entre les mêmes tables rendent `relationship()` ambiguë (`SharingPeriod.terms` porte `foreign_keys=[terms_id]`).
- Une FK `RESTRICT` du règlement vers sa transaction faisait échouer la suppression d'un virement annulé : `SET NULL`.
- Retirer une colonne : d'abord tout le code qui la lit ou l'écrit (chaque commit reste vert), la migration **en
  dernier**.
- Un ancien schéma de test (table supprimée des modèles) fait échouer `drop_all` : reset du schéma de la base `*_test`
  uniquement (`DROP SCHEMA public CASCADE; CREATE SCHEMA public;`).
- Une relation `viewonly` qui filtre un statut se déclare avec un `primaryjoin` callable et un membre d'enum.

**Règles et soldes**

- Confusion **user id / member id** : les paiements sont groupés par user, les parts par membre.
- Modifier une ligne de règles en place alors qu'une période l'utilise change son calcul : **dériver** de nouvelles
  règles.
  Celles qu'aucune période n'utilise se modifient sur place.
- Des règles `period_only` ont la date d'une règle de groupe : ne jamais les passer dans `pick_current_terms`,
  `pick_upcoming_terms` ni dans les remplacements de règles de groupe.
- Les poids `manual` sont des pourcentages de somme 100 : retirer une part exige de redistribuer (`allocate_total`).
- Remplacer des lignes de parts par des copies des mêmes membres **insère avant de supprimer** et viole l'unicité
  (règle, membre) : modifier en place, ne supprimer que la ligne du sortant. Même piège pour vider une collection puis y
  rajouter le même membre dans le même flush : vider, `flush`, puis ajouter.
- Une clôture **libre** casserait `pick_booking_period` : le lot est un préfixe.
- Les périodes doivent rester contiguës jusqu'à aujourd'hui : `pick_previous_period` (report) cherche la période qui
  finit la veille. Créer les mois manquants « après la dernière période » ne suffit pas, un mois supprimé au milieu
  doit être recréé (`build_missing_periods`).
- Un test qui suppose « la dernière période » comme référence des règles figeait l'ancien comportement : la référence
  est la
  période courante.

**Services**

- Verrous : toujours les groupes par `group_id` croissant, en une requête (`lock_sharing_groups`), **puis** la ligne
  de la transaction ; relire sous verrou ce qui a pu changer (`db.expire(transaction, ["sharing_income_allocations"])`).
  Un groupe découvert sous le verrou de la ligne n'est jamais verrouillé hors ordre : 409, le client réessaie
  (`_lock_for_write`). Un groupe de destination se verrouille avec les autres, avant la ligne.
- Une liste de membres actifs se lit **après** les changements de statut qu'elle doit refléter (départs d'une
  clôture).
- Un compte que le spectateur ne détient pas ne sort jamais dans une réponse (`_hides_account`).
- La suspension d'une clôture se pose **après** le verrou du groupe que le chemin prenait déjà, jamais avant.
- Un service qui renvoie le groupe après une écriture le relit par `get_sharing_group` (pas d'objets expirés par le
  `commit`).
- Une opération qui achève une clôture peut faire passer **son appelant** à `left` : relire le groupe pour lui lèverait
  un
  404 après un commit réussi. Le service renvoie `None`, la route répond 204 (`_group_view_unless_left`).
- `get_transaction`, `update_transaction`, `search_transactions` doivent passer le spectateur.
- Pydantic v2 : un `datetime` non nul n'est pas accepté dans un champ `date`.

**Tests**

- `db.expire_all()` après l'ajout d'un membre ; les séquences ne sont pas annulées par le rollback.
- Un `git grep` avec une regex à `lookahead` peut donner de faux positifs : lire chaque ligne.
- Remplacements de code : relire les vestiges (anciennes fonctions, `parametrize` perdu). Donner des fonctions entières,
  pas
  des diffs à lignes sautées.

### 9.6 Décisions ✅

| #  | Décision                                                                                                                | §    |
|----|-------------------------------------------------------------------------------------------------------------------------|------|
| 1  | Période **nullable** pour une dépense future                                                                            | 3.2  |
| 3  | Périodes créées par Celery d'après la date, avec les règles en vigueur au premier jour                                  | 3.1  |
| 4  | Périodes futures créables en lot, rattachement automatique, suppression sans perdre les liens                           | 3.1  |
| 5  | Suppression d'une période si et seulement si `starts_on > today`                                                        | 3.1  |
| 7  | PostgreSQL **18.4** : `ON DELETE SET NULL (colonne)`                                                                    | 9.2  |
| 10 | Payeur d'une dépense sans période : doit avoir une part dans les règles en vigueur à sa date (409)                      | 3.2  |
| 13 | `sharing_income_allocations.period_id` : FK composite `MATCH SIMPLE`, `SET NULL (period_id)`                            | 9.2  |
| 14 | Lot manuel de 1 à 24 périodes                                                                                           | 3.1  |
| 16 | Les règles se proposent contre une **période cible** ; la période courante est la référence de l'arrivée d'un membre    | 5.2  |
| 17 | Tâche des périodes à 00:20 Europe/Paris, une tâche par groupe, idempotente                                              | 3.1  |
| 18 | `declared_income` supprimée (`e816f09e7640`)                                                                            | 9.2  |
| 19 | Le prorata se calcule **par période**, sur les allocations de la période                                                | 5.3  |
| 20 | Plafond d'un revenu : somme de ses allocations ≤ son montant (tous groupes, tous membres)                               | 5.3  |
| 21 | Période d'une allocation : `pick_booking_period` sur la date du revenu                                                  | 5.3  |
| 22 | Une période close verrouille ses allocations et leur revenu ; changer la date recalcule chaque allocation               | 3.2  |
| 23 | Ordre des verrous : groupe(s) croissants, puis la ligne du revenu                                                       | 5.3  |
| 24 | `zero_income_policy` et `prorata_unavailable` par période                                                               | 5.3  |
| 25 | **Durée fixe** : un mois calendaire (`9feedf9d0d7e`)                                                                    | 3.1  |
| 26 | **Fusion abandonnée** (`044ef317e542`)                                                                                  | 3.1  |
| 27 | Une proposition de règles **cible obligatoirement une période** ; `apply_immediately` supprimé                          | 5.2  |
| 28 | Cible en cours ou future : « depuis P » ; cible passée non close : `period_only`                                        | 5.2  |
| 29 | Un seul `pending` par groupe                                                                                            | 5.2  |
| 30 | Proposition périmée : cible disparue, close ou terminée, membres différents des parts, payeur sans part                 | 5.2  |
| 31 | Remplacement : règles de groupe ≥ en date ; `period_only` de la même période                                            | 5.2  |
| 32 | Une période créée et une dépense sans période suivent les règles en vigueur à leur date                                 | 5.2  |
| 33 | Les règles dérivées à l'arrivée d'un membre gouvernent aussi les périodes ouvertes suivantes                            | 2.3  |
| 34 | Les services posent `today` à leur frontière                                                                            | 9.3  |
| 35 | Un règlement couvre **plusieurs périodes** : lot, virement sur la dernière, résiduels chaînés                           | 7    |
| 36 | **Clôture = une demande portant un lot**, confirmée par tous les membres actifs ; une seule en cours                    | 7.1  |
| 37 | **Ordre chronologique** : plus anciennes périodes ouvertes, sans trou, terminées                                        | 7.1  |
| 38 | La clôture **suit un virement réel** ; une clôture sans virement est possible                                           | 7.4  |
| 39 | **Politique du reste** choisie à la création : `carry` ou `waive`                                                       | 7.3  |
| 40 | **Chaînage** des résiduels ; snapshot avec `carried_out_amount`, `waived_amount` et CHECK d'identité                    | 7.3  |
| 41 | Règlements rattachés à une **clôture** ; plusieurs virements par paire                                                  | 7.4  |
| 42 | La date du virement est celle des comptes bancaires (`transferred_on`)                                                  | 7.4  |
| 43 | Direction débiteur → créditeur ; montant suggéré = le plus petit des deux ; plan glouton déterministe                   | 7.4  |
| 44 | Libellé `Settlement – {nom}`, description `Periods 2026-09, 2026-10`                                                    | 7.4  |
| 45 | Déclarer efface les confirmations des autres (le déclarant confirme) ; retirer les efface toutes ; accepter confirme    | 7.4  |
| 46 | **Suspension** par toute écriture qui change le solde du lot ; reprise sans valoir confirmation                         | 7.5  |
| 47 | Un **nouveau membre** qui accepte annule la clôture en cours                                                            | 7.5  |
| 48 | **Annulation** : virements `cancelled`, périodes libérées ; un virement accepté reste une transaction ordinaire         | 7.5  |
| 49 | Le virement d'un règlement non annulé est **verrouillé** (409)                                                          | 7.4  |
| 50 | **Masquage** du compte de l'autre membre ; spectateur passé à `get`, `update`, `search`                                 | 2.4  |
| 51 | **Aucune période ouverte** : la clôture crée d'abord les périodes manquantes                                            | 7.6  |
| 52 | **Lecture refondue** : `periods`, `current_period_public_id`, `closure`, `GET /closures`, snapshot                      | 3.3  |
| 53 | **Tolérance** sur les virements suggérés : hors périmètre                                                               | 10.3 |
| 54 | `SETTLED` retiré (`3c9e5b1d7a42`)                                                                                       | 9.2  |
| 55 | **Départ à la fin du mois** : `leaves_on`, membre actif jusqu'à la clôture qui l'atteint, puis `left`                   | 8    |
| 56 | À la demande : règles dérivées sans lui dès le lendemain ; `manual` redistribué à 100 ; proposition en attente annulée  | 8.1  |
| 57 | **Bloquants** : 409 `LeaveBlockedError` avec les ids ; allocations après le mois refusées                               | 8.1  |
| 58 | **Règles gelées** tant qu'un membre est en départ                                                                       | 8.2  |
| 59 | **Créatrice** : successeur nommé à la demande, interdit aux autres                                                      | 8.1  |
| 60 | **Dernier membre** : refusé s'il ne reste personne hors lui et hors membres en départ                                   | 8.1  |
| 61 | **Annulation** jusqu'au dernier jour du mois (inclus), part neutre                                                      | 8.3  |
| 62 | **Clôture et départ** : `carry` attend un résiduel nul ; `waive` ne bloque rien ; `unsettled_departure_user_public_ids` | 8.4  |
| 63 | Après `left` : 404 ; l'opération qui fait partir son appelant répond 204                                                | 8.4  |
| 64 | Un mois sans période est créé quand il arrive, y compris un mois futur supprimé ; seul le futur peut avoir un trou      | 3.1  |
| 65 | Masquage général : un compte que le spectateur ne détient pas est toujours `null`                                       | 2.4  |
| 66 | **Compte joint** : tous ses titulaires sont membres actifs, et aucun ne part avant la date (409), contrôlé à l'écriture | 4    |
| 67 | Modifier ou supprimer une dépense partagée : réservé aux membres actifs de son groupe (409)                             | 4    |
| 68 | Verrous : groupes croissants puis ligne ; un groupe découvert sous le verrou de la ligne donne 409 (réessayer)          | 5.3  |

Les décisions 2, 6, 8, 9, 11, 12 et 15 ont été abandonnées ou remplacées (fusion des périodes, index unique par paire de
règlements, règles « depuis P » au sens initial, remplacement des règles) et ne figurent plus ici.

---

## 10. Reste à faire et zones non couvertes

Cette partie rassemble ce qui n'est **pas encore implémenté** et ce qui n'est **pas encore spécifié en détail**.
Les points 10.1 et 10.2 sont les deux chantiers qui restent ; 10.3 à 10.6 sont des trous ou des dettes.

### 10.1 Lot 7 : récurrences partagées ⛔ (le principal manque)

**Besoin.** Une transaction récurrente (loyer, abonnement) peut être partagée avec un groupe : chaque occurrence se
comporte comme une dépense partagée saisie à la main (§4).

**État du code.** `recurring_transactions.sharing_group_id` (RESTRICT) et `RecurringPosting.attributed_to_id` existent,
et la suppression d'un groupe détache déjà les modèles. Mais **aucun schéma ni service** ne les écrit : ce sont des
colonnes mortes. [`scheduling.py::_instantiate_transaction`][scheduling] copie `attributed_to_id` des
`RecurringPosting` **sans** copier `sharing_group_id` ni `sharing_period_id` : une occurrence générée n'est pas
partagée. La CHECK `ck_recurring_sharing_not_transfer` autorise un revenu récurrent dans un groupe, alors qu'une
transaction partagée est forcément une dépense : à aligner. La tâche `generate_recurring` ([`tasks.py`][tasks]) appelle
`reschedule(..., backfill=True, since=next_run_on)`. Les règles de compte joint (§4) devront s'appliquer aux
occurrences.

**À spécifier avant le code** (🔶, à trancher avec des exemples) :

| Question                                                                          | Exemple à trancher                                                                                                                                                       |
|-----------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Payeur et période d'une occurrence                                                | Bob possède le loyer récurrent du 1er : payeur = Bob, période par `pick_booking_period` ou attente de période                                                            |
| **Payeur sans part** à la génération (membre `left`, ou après son mois de départ) | Que devient le modèle : suspendu, détaché, occurrence non partagée ? La tâche ne doit pas échouer en boucle                                                              |
| `backfill` rétroactif                                                             | Une occurrence du 28 août générée en octobre : période close, ou lot d'une clôture en cours (suspension) ?                                                               |
| **Départ**                                                                        | Les modèles partagés du sortant doivent entrer dans la liste des bloquants (`LeaveBlockedError` n'a que dépenses et revenus)                                             |
| Modification d'un modèle déjà partagé                                             | Changement de groupe ou de montant, occurrences déjà générées                                                                                                            |
| Ordre des tâches Celery                                                           | À 00:10, les récurrences tournent **avant** la création des périodes de 00:20 : une occurrence du 1er du mois attendrait sa période, puis serait rattachée (à confirmer) |

### 10.2 Lot 8 : archivage et anonymisation ⛔

- **Archivage** 🔶 : un groupe archivé refuse invitations, propositions, votes, saisies et allocations (les gardes
  `archived=` existent déjà dans le domaine). La tâche Celery des périodes ignore les groupes archivés. **Manque** :
  l'action
  d'archiver elle-même (qui, quand, réversible ?), et le sort d'un départ dans un groupe archivé (aujourd'hui refusé,
  §8.1).
  C'est l'issue prévue pour un groupe qui a une période close et ne peut donc plus être supprimé (§2.5).
- **Anonymisation d'un utilisateur** : service à écrire (suggestion : `users.anonymized_at`). Les sorties savent déjà
  renvoyer `first_name`, `last_name` et `avatar_url` à `null`. **Manque** : ce que deviennent ses appartenances à des
  groupes
  actifs, ses allocations et ses règles récurrentes.

### 10.3 Décisions ouvertes 🔶

1. **`income_amount`** : ajouter le revenu alloué de chaque membre dans la période à `SharingBalanceOut` pour le front ?
2. **Indicateur d'automatisme** (`is_automatic`) sur les règles dérivées à l'arrivée et au départ d'un membre.
3. **Tolérance** sur les virements suggérés (décision 53) : elle servirait aussi à la condition « résiduel nul » d'un
   départ
   avec `carry`, aujourd'hui exacte au centime (décision 62).
4. **Devises** (reporté, sujet transverse au projet) : les comptes d'un virement ne sont vérifiés ni actifs ni dans la
   devise du groupe ; un revenu alloué peut changer de devise (seules sa nature et son montant sont contrôlés).
5. **Confirmations à trois membres ou plus** : déclarer un virement efface celles de **tous** les autres ; les limiter
   aux
   membres concernés serait plus léger (décision 45).
6. **Fusion** : la décision 26 pourrait être revue si les périodes passées non closes s'accumulent.
7. **Compte joint** : faut-il, à terme, refuser l'ajout d'un titulaire à un compte dont des dépenses sont partagées
   dans un groupe dont il n'est pas membre ? Aujourd'hui rien n'est rétroactif (décision 66).

### 10.4 Tests manquants ⛔

- **Tests d'API** (contrat HTTP de `sharing_group_public_id`, codes d'erreur des endpoints sharing, 204 des deux routes
  de clôture, messages 409 des comptes joints) : à écrire. Seul le corps du 409 de départ a un test HTTP (`TestClient`,
  rangé dans `tests/unit`).
- **Concurrence** : chaque test tourne dans une transaction annulée, deux sessions ne se voient pas. L'ordre des verrous
  et le 409 « changed meanwhile » sont testés en interceptant `lock_sharing_groups` ; un vrai test à deux connexions
  reste à écrire.
- Départ : la redistribution `manual` n'est testée qu'en unitaire ; pas de test d'intégration en `income_prorata`, ni
  d'un
  lot de clôture qui dépasse le mois de départ, ni du départ à trois membres dont un autre part aussi.
- Tests de **propriété** du prorata (somme des parts) : à ajouter.
- Unifier les helpers `make_user` / `make_account` dupliqués dans `test_sharing.py` avec `tests/factories.py`.

### 10.5 Dette et nettoyages

- `find_latest_sharing_period` (plus grand `ends_on`) ne sert plus qu'à `create_future_periods`.
  `find_current_sharing_period` renvoie la dernière période **commencée** (pas forcément celle qui couvre aujourd'hui
  si la tâche Celery a du retard) : le nom et la docstring sont à préciser.
- `pick_unused_accepted_terms` : malgré son nom, elle renvoie les règles qui commencent après la période de référence,
  même si des périodes futures les utilisent ; ses appelants ne modifient en place que des règles de périodes futures.
  Renommer.
- `create_transactions` sérialise sans spectateur : sans effet (le créateur détient tous les comptes du lot), mais à
  aligner sur les autres chemins.

### 10.6 Frontend

Contrat à lire : `current_period_public_id` et `periods` à la place de `current_period` et `open_periods` ; `closure`
(statut, `period_public_ids`, confirmations, résiduels, virements suggérés, `transfers`,
`unsettled_departure_user_public_ids`) ; `closure_public_id`, `carried_out_amount`, `waived_amount` ;
`sharing_settlement_public_id` et comptes masqués dans les transactions ; `leaves_on` des membres ; `POST` et
`DELETE /groups/{id}/leave` (409 avec les ids bloquants) ; **204** sur `…/confirmations` et `…/accept` quand l'appelant
a
quitté le groupe ; messages 409 des comptes joints (titulaire hors du groupe, titulaire qui part avant la date,
modification par un non-membre) et 409 « The transaction changed meanwhile: try again » (réessayer) ; comptes à `null`
dans tout virement entre membres, même après annulation ; plus de `settled_at` ni de statut `settled` ; ne plus lire
`declared_income`, `period_unit`,
`period_count`, `merged_count`, `merge_planned_on` ; `POST /terms` avec `target_period_public_id` ; afficher l'état « en
attente de période » d'une dépense ou d'un revenu, et avertir qu'un changement de date d'un revenu peut changer le
calcul.

### 10.7 Feuille de route

| Lot | Contenu                                                                                              | État | Dépend de  |
|-----|------------------------------------------------------------------------------------------------------|------|------------|
| 0   | Corrections : lecture sur `period.terms`, `prorata_unavailable` par période, payeur `left` sans part | ✅   | —          |
| 1   | Modèle de périodes : création Celery et en lot, suppression, rattachement, `pick_booking_period`     | ✅   | —          |
| 2   | Revenus par période et prorata recalculé                                                             | ✅   | Lot 1      |
| 3   | Règles par période, durée fixe, fusion abandonnée                                                    | ✅   | Lot 1      |
| 4+5 | Clôture avec snapshot et report, virements déclarés, trois membres, masquage, suspension             | ✅   | Lots 1-3   |
| 6   | Départ d'un groupe                                                                                   | ✅   | Lots 4+5   |
| 6b  | Audit et corrections : mois supprimé recréé, masquage, ordre des verrous, comptes joints             | ✅   | Lot 6      |
| 7   | **Récurrences partagées** (§10.1)                                                                    | ⛔   | Lot 1      |
| 8   | **Archivage, anonymisation** (§10.2)                                                                 | ⛔   | —          |
| 9   | Tests d'API, nettoyage des fixtures (§10.4)                                                          | ⛔   | En continu |

<!-- Liens : code -->

[domain]: ../app/domain/sharing.py
[svc]: ../app/services/sharing.py
[svc-closures]: ../app/services/sharing_closures.py
[svc-tx]: ../app/services/transactions.py
[repo]: ../app/repositories/sharing.py
[models]: ../app/models/sharing.py
[schemas]: ../app/schemas/sharing.py
[serializers]: ../app/serializers/sharing.py
[router]: ../app/routers/sharing.py
[tasks]: ../app/worker/tasks.py
[scheduling]: ../app/services/scheduling.py
[errors-domain]: ../app/domain/errors.py
[errors-api]: ../app/api/errors.py
<!-- Liens : tests -->

[t-conftest]: ../tests/conftest.py
[t-factories]: ../tests/factories.py
[t-views]: ../tests/sharing_views.py
[t-sharing]: ../tests/integration/test_sharing.py
[t-member-cover]: ../tests/integration/test_sharing_member_cover.py
[t-periods]: ../tests/integration/test_sharing_periods.py
[t-tx]: ../tests/integration/test_sharing_transactions.py
[t-links]: ../tests/integration/test_sharing_transaction_links.py
[t-income]: ../tests/integration/test_sharing_income_allocations.py
[t-closures]: ../tests/integration/test_sharing_closures.py
[t-settlements]: ../tests/integration/test_sharing_settlements.py
[t-suspension]: ../tests/integration/test_sharing_closure_suspension.py
[t-leave]: ../tests/integration/test_sharing_leave.py
[t-u-balances]: ../tests/unit/test_sharing_balances.py
[t-u-bookings]: ../tests/unit/test_sharing_bookings.py
[t-u-closures]: ../tests/unit/test_sharing_closures.py
[t-u-income]: ../tests/unit/test_sharing_income_shares.py
[t-u-cover]: ../tests/unit/test_sharing_member_cover.py
[t-u-members]: ../tests/unit/test_sharing_members.py
[t-u-periods]: ../tests/unit/test_sharing_periods.py
[t-u-terms]: ../tests/unit/test_sharing_terms.py
[t-u-targets]: ../tests/unit/test_sharing_terms_targets.py
[t-u-leave]: ../tests/unit/test_sharing_leave.py
[t-leave-api]: ../tests/unit/test_leave_blocked_response.py
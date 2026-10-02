# Sharing Groups : architecture et décisions

> Source de vérité pour la construction des groupes de partage. `CONVENTIONS.md` reste la référence
> pour l'organisation générale du code ; ce document la complète pour le périmètre `sharing`
> (voir §3 pour les écarts à corriger dans `CONVENTIONS.md`).
>
> Dernière mise à jour : 2 octobre 2026. Rédigé à partir des échanges de conception et des fichiers
> fournis. Rien de ce qui est marqué 🔶 ou ⛔ n'est implémenté.

**Légende**

| Marque | Sens |
|---|---|
| ✅ | Décidé **et** implémenté (commité, tests verts) |
| 🎯 | Décidé, **pas encore implémenté** |
| 🔶 | Proposition de ma part, **à confirmer** |
| ⛔ | Trou connu, à traiter |

---

## 1. Besoin fonctionnel

Un groupe de personnes (typiquement un couple sans compte joint) partage certaines dépenses.

- Chaque transaction appartient à **au plus un** groupe.
- Répartition : égalitaire (défaut), au prorata des revenus, ou manuelle (pourcentages).
- Tout changement de règles exige l'**unanimité des membres actifs**.
- Périodes de remboursement configurables (jour, semaine, mois ; maximum 1 an ; défaut mensuel au 1er).
- À la fin d'une période, les membres se remboursent par un virement d'équilibrage (montant libre,
  écart d'arrondi reporté, toutes les parties confirment).
- Les comptes personnels restent privés : un membre ne voit jamais les comptes d'un autre.

## 2. Principe directeur : la date d'une transaction décide de sa période

Toute transaction est datée. C'est la date qui détermine où elle se range.

1. Une dépense datée dans une période **non close** y est imputée.
2. Une dépense datée dans une période **déjà close** est imputée à la **première période non close**,
   en gardant sa date.
3. Une dépense datée **après la période en cours** est acceptée, et comptabilisée quand la période
   qui la couvre existe. Le front avertit l'utilisateur. 🎯
4. Une période close verrouille ses transactions (modification, suppression, déliage : 409).

Exemple de référence (scénario des utilisateurs A et B) :

- Août n'est pas clos, on est mi-septembre. Les dépenses et salaires datés d'août s'ajoutent à août,
  et changent son calcul.
- Les dépenses datées de septembre vont dans septembre.
- A et B se remboursent, puis closent août ensemble.
- Début octobre, A retrouve une dépense d'août : août est clos, elle est imputée à septembre
  (première période non close), avec sa date d'août.

## 3. Code : couches, nommage, écarts avec `CONVENTIONS.md`

### 3.1 Couches (inchangé)

`routers → services → repositories → models`, plus `domain` (pur) et `serializers`.

- Routers : HTTP uniquement, un appel de service.
- Services : orchestration, **seuls à `commit`**, un appel égale une transaction, renvoient des modèles Pydantic.
- Repositories : SQL, prédicats d'accès, options de chargement ; jamais de `commit` ni d'`HTTPException` ; `flush` autorisé.
- Domain : aucune I/O, n'importe ni `Session` ni `fastapi`.
- Heure injectée : `today: date` / `now: datetime`, valeur par défaut posée à la frontière du service.
- Pour le module sharing, le service importe le domaine sous `import app.domain.sharing as sharing_domain`.

### 3.2 Nommage observé dans le code sharing (à ajouter à `CONVENTIONS.md` §3)

| Préfixe / forme | Sens | Exemples |
|---|---|---|
| `add_*` (repository) | Crée l'entité, `db.add` + `flush`, la renvoie | `add_sharing_group`, `add_income_allocation` |
| `pick_*` (domain) | Choisit un élément dans une collection en mémoire | `pick_current_terms`, `pick_booking_period` |
| `is_*` (domain) | Prédicat booléen en mémoire | `is_terms_stale`, `is_prorata_unavailable` |
| `covers_*` (domain) | Prédicat de couverture | `covers_member` |
| `resolve_*` (domain) | Applique un défaut ou une règle de résolution | `resolve_zero_income_policy` |
| `detach_*` (repository) | Retire une liaison en masse | `detach_group_transactions` |
| `lock_*` (repository) | Prend un verrou `FOR UPDATE` | `lock_sharing_group` |
| `get_accessible_*` pluriel | Lot, tout ou rien (404 si un seul manque) | `get_accessible_sharing_groups` |
| `link_*` / `unlink_*` (services) | Lie ou délie des transactions à un groupe | `link_transactions_to_group` |

Autres règles confirmées :

- Un `PUT` remplace entièrement la ressource (`update_*`).
- Les ids publics (`public_id: UUID`) sortent seuls ; les membres sont identifiés par le `public_id` de leur **user**.
- Les schémas d'entrée portent `extra="forbid"`.
- Un champ requis ajouté à un schéma `*Out` doit être renseigné par son serializer : vérifier le point de construction.

### 3.3 Erreurs

| Exception | HTTP | Usage dans sharing |
|---|---|---|
| `NotFoundError` | 404 | Groupe, transaction ou allocation absents **ou inaccessibles** |
| `ConflictError` | 409 | État interdisant l'opération (groupe archivé, période close, pas de part, etc.) |
| `InvalidInputError` | 422 | Entrée bien formée mais contraire à une règle (devise, somme des poids, etc.) |
| `ForbiddenError` | 403 | **Absent de `CONVENTIONS.md` §2** : utilisé quand le membre voit déjà le groupe (suppression réservée au créateur). Pas de fuite d'existence. |

### 3.4 Écarts constatés avec `CONVENTIONS.md`

| Point | État | Correction à faire |
|---|---|---|
| §2 : `ForbiddenError` | Utilisé, non documenté | L'ajouter avec la restriction ci-dessus |
| §3 : préfixes `add_`, `pick_`, `is_`, `covers_`, `resolve_`, `detach_`, `lock_` | Utilisés, non documentés | Ajouter le tableau §3.2 |
| §4 : accès | Seul `can_access_sharing_group` est mentionné par l'esprit du doc | Ajouter `can_view_group_transaction` et préciser qu'il **n'étend pas** `can_access_transaction` |
| §4 : « une transaction est accessible via ses jambes de compte » | Vrai, mais une dépense partagée est **visible** (pas modifiable) par les membres actifs via `?sharing_group=` | Documenter la distinction *accès* / *vue de groupe* |
| §1 : « time is injected » | Respecté | Rien |
| Docstring de `access.py` | Renvoie à `CONVENTIONS.md` | Vérifier le chemin réel |

Aucune décision de ce document ne contredit les règles de couches ni la règle « seuls les services commitent ».

## 4. Modèle de données

### 4.1 État actuel ✅

| Table | Rôle |
|---|---|
| `sharing_groups` | public_id, name, currency, created_by_id (SET NULL), archived_at |
| `sharing_group_members` | Jamais supprimés. Statuts `invited` / `active` / `left`. Unique (group, user) |
| `sharing_terms` | Règles : status, split_mode, period_unit, period_count, `zero_income_policy`, effective_from, proposed_by_id, decided_at. Index partiels : un seul `pending` par groupe, un seul `accepted` par (groupe, effective_from) |
| `sharing_terms_shares` | Une ligne par membre : `declared_income` (instantané), `weight` |
| `sharing_terms_votes` | Un vote par (règles, membre) |
| `sharing_periods` | starts_on / ends_on inclusifs, status `open` / `closed` / `settled`, `terms_id`, exclusion anti-chevauchement (gist), unique (group, id) |
| `sharing_period_balances` | Snapshot de clôture : paid, due, carried_in, settled |
| `sharing_settlements` (+ confirmations) | Modèle seul, aucune logique |
| `sharing_income_allocations` | (groupe, membre, transaction de revenu, montant). Unique (groupe, transaction) |
| `transactions` | `sharing_group_id` + `sharing_period_id` (FK composite `MATCH FULL`). CHECK `ck_transactions_sharing_expense_only` |
| `recurring_transactions` | `sharing_group_id` (RESTRICT) |
| `postings.attributed_to_id` | **Source unique du payeur**, sur la jambe compte uniquement |

### 4.2 Évolutions décidées 🎯

1. **Périodes fusionnées** : `sharing_periods.merged_count` (nombre de périodes agrégées dans la ligne, ≥ 1).
2. **Revenus par période** : `sharing_income_allocations.period_id`. Les `declared_income` figés dans `sharing_terms_shares` disparaissent du calcul (voir §6.4).
3. **Règles par période** : les règles s'appliquent à une période (`sharing_periods.terms_id` est déjà la source de vérité) et peuvent être changées pour une période passée non close (voir §6.3).
4. **Option de départ** dans les règles : champs décrivant la politique de départ d'un membre (voir §6.8). 🔶 forme exacte à définir.

### 4.3 Conséquences structurelles à traiter ⛔

- **Dépense datée dans le futur** : elle porte un groupe mais aucune période n'existe encore. La FK composite `MATCH FULL` impose « groupe et période toujours ensemble ». Il faut trancher entre :
  - ✅ 🔶 **A.** relâcher la contrainte (période nullable, groupe renseigné) et rattacher la dépense à sa période à la création de celle-ci ;
  - 🔶 **B.** ne pas lier au groupe tant que la période n'existe pas (le front garde l'intention).

  Je recommande A : le lien utilisateur est préservé, et le rattachement est une simple mise à jour à la création de la période.
- **Exclusion gist et unique `(group, starts_on)`** : compatibles avec une période fusionnée (une seule ligne couvrant l'intervalle).
- **Contrainte « un seul `pending` par groupe »** : à revoir si une proposition cible une période précise (voir §6.3).

## 5. Rôles et visibilité

- **Accès au groupe** : tout membre non `LEFT` (invités compris) voit le groupe. Un non-membre obtient 404.
- **Vue des dépenses du groupe** (`GET /api/transactions?sharing_group=`) : membres `ACTIVE` uniquement. Un invité obtient une liste vide ✅.
- `can_access_transaction` n'est **jamais étendu** : il alimente les analytics. Une dépense partagée n'apparaît donc pas dans la liste générale d'un non-titulaire ✅.
- **Masquage** : le compte d'une dépense partagée est masqué (`account = null`) pour un membre qui ne le détient pas. `paid_by_user_public_id` indique le payeur ✅.
- **Édition et suppression** : réservées aux titulaires du compte (404 sinon) ✅.
- **Compte de contrepartie d'un virement de règlement** : à masquer aussi pour le non-titulaire ⛔ (voir §6.7).

## 6. Règles métier

### 6.1 Membres et invitations ✅

- Seuls les membres `ACTIVE` d'un groupe non archivé invitent.
- Un ancien membre (`LEFT`) peut être réinvité.
- À l'acceptation (étape 4) : le nouveau membre est couvert immédiatement.
  - Nouvelles règles **dérivées** (jamais modifiées en place : une ligne de règles peut servir à plusieurs périodes) : copie du mode, de la cadence, de la politique de revenu nul et des parts, plus une part neutre (equal : part égale ; prorata : revenu 0 ; manuel : poids 0).
  - Elles s'appliquent dès le début de la période ouverte, qui est rebasculée dessus.
  - Les règles acceptées à venir (qu'aucune période n'utilise) reçoivent la part neutre en place.
  - La proposition en attente est annulée (périmée).
- Un membre déjà couvert qui revient n'ajoute aucune règle.

### 6.2 Répartition (`split_mode`)

| Mode | Parts envoyées par le client | Calcul |
|---|---|---|
| `equal` | Aucune (le serveur crée une part par membre actif) | Poids égaux |
| `income_prorata` | Aucune | Proportionnel aux revenus alloués dans la période (voir §6.4) |
| `manual` | `weight` par membre, somme = 100 | Poids saisis |

- Les parts couvrent **exactement** les membres actifs.
- Plus-fort-reste (`allocate_total`) : les parts additionnent toujours le total, départage par id de membre.
- `declared_income` n'est **plus** envoyé par le client ✅.

### 6.3 Règles (terms) : proposition, vote, application

Acquis ✅ :

- Proposition par un membre `ACTIVE` d'un groupe non archivé ; le proposant vote `True` d'office.
- Un seul refus rejette ; tous les actifs d'accord acceptent ; les votes d'anciens membres sont ignorés.
- Verrou `FOR UPDATE` sur le groupe pour proposer, voter, répondre à une invitation, supprimer le groupe.
- Une proposition périmée (date plus autorisée, parts ne couvrant plus les actifs) est annulée.
- Des règles acceptées annulent celles acceptées à la même date d'effet.
- `apply_immediately` : à l'acceptation, la période ouverte est rebasculée sur les nouvelles règles (rétroactif sur ses dépenses, jamais sur les périodes closes).

**Évolution décidée 🎯 : les règles sont propres à chaque période.**

- Il doit être possible de changer les règles d'une période **antérieure non close** (par exemple la période fusionnée en retard), pas seulement de la période en cours ou de la suivante.
- La logique actuelle `effective_from` (« suivante » ou « ouverte ») est étendue : une proposition **cible une période**.
- 🔶 À séparer : la **cadence** (`period_unit` / `period_count`) concerne les périodes **à créer**, donc le groupe ; le **partage** (`split_mode`, `zero_income_policy`, parts) concerne une période donnée. Une proposition porterait donc : une cible (période passée, courante ou suivante), le partage, et éventuellement la cadence.
- 🔶 Contrainte « un seul `pending` » : à reformuler en « un seul `pending` par (groupe, période cible) » ou à garder globale par simplicité.

### 6.4 Revenus et prorata 🎯 (révise ✅ « instantané figé »)

Principe retenu : **le prorata se calcule sur les revenus alloués dans chaque période**, pas sur un instantané figé à la proposition.

- Un revenu saisi après la fin d'une période non close compte dans cette période et **change son calcul**.
- Les `declared_income` stockés dans les règles ne servent plus au calcul. 🔶 Les supprimer ou les ignorer (à décider lors de la migration).
- Une allocation porte un `period_id`, fixé avec la même règle que les dépenses (`pick_booking_period`) : un revenu daté d'août saisi après la clôture d'août tombe dans la première période non close.
- Les allocations restent liées à un revenu (`INCOME`) du compte d'un titulaire. Montant libre, plafonné au montant du revenu, devise du groupe. Un revenu peut alimenter plusieurs groupes (une ligne par groupe).
- Un revenu alloué ne peut ni changer de `kind` ni descendre sous le montant alloué ✅. Sa suppression supprime ses allocations (cascade).
- Co-titulaires d'un compte joint : un seul membre peut allouer un revenu à un groupe donné (unique) ; l'autre obtient 409 ✅.
- **Aucun revenu dans la période** :
  - Proposer `income_prorata` reste **permis** (aucune limitation sur le choix des règles) ✅.
  - Le calcul affiche les soldes d'un partage égal et `prorata_unavailable = true`, pour que le front explique pourquoi ✅. À recalculer **par période** 🎯.
  - Les membres choisissent alors : se rembourser à parts égales, ou ne pas se rembourser (voir §6.6).
- **`zero_income_policy`** (voté avec les règles ; uniquement `income_prorata`, 422 sinon) ✅ :
  - `reimburse` (défaut) : un membre sans revenu doit 0 ; ce qu'il paie est remboursé par les autres.
  - `exclude` : ce qu'il paie n'est pas compté dans le partage (sa ligne est neutre).
  - N'a d'effet que si le total des revenus de la période est > 0.

### 6.5 Périodes 🎯

**Création.**

- Première période : le 1er du mois de création (cadence mensuelle par défaut) ✅.
- Les périodes suivantes sont créées **par la date**, pas par une clôture : une tâche planifiée (modèle : le commit Celery `aaf7777`) et/ou une création à la volée sous le verrou du groupe. 🔶 choix du déclencheur.
- Cette tâche ne **ferme** rien et ne règle rien.

**Pas d'accumulation : les périodes passées non closes fusionnent.**

- À tout instant, un groupe a au plus :
  - une **période passée fusionnée** (non close), avec `merged_count` ;
  - la **période en cours** ;
  - éventuellement des périodes futures déjà créées. 🔶
- Quand la période en cours échoit sans avoir été close, elle est absorbée par la période passée : `ends_on` repoussé, `merged_count + 1`, ses transactions et allocations rattachées à la ligne fusionnée.
- Cette règle vaut pour **toutes** les unités (jour, semaine, mois). Elle évite la prolifération de lignes (une par jour en cadence journalière).
- Six mois sans compte : une seule période fusionnée de six mois (`merged_count = 6`). Les revenus et dépenses saisis ensuite s'additionnent dedans.
- ⛔ **Règles de la période fusionnée** : si les périodes absorbées avaient des règles différentes, laquelle garde-t-on ? 🔶 Je propose : celles de la **plus ancienne** période absorbée (dernier accord connu), modifiables ensuite par vote (§6.3).

**Imputation d'une dépense** (`pick_booking_period`, à faire évoluer) :

| Date de la dépense | Période d'imputation |
|---|---|
| Dans une période non close | Celle qui la contient |
| Antérieure à la plus ancienne période non close | La plus ancienne non close (dépense oubliée) |
| Postérieure à la période en cours | ✅ aujourd'hui : 409. 🎯 demain : acceptée, rattachée à la création de sa période (voir §4.3) |

**Lecture.**

- Le report (`carried_in`) d'une période close s'affiche dans la période suivante, en direct.
- ⛔ `serialize_sharing_period` doit lire `period.terms` (et le snapshot `due_amount` pour une période close), pas `pick_current_terms(group.terms, today)`.
- 🔶 `periods_awaiting_closure` dans `SharingGroupOut` : la période passée non close, que le front affiche comme notification. Il n'y a pas de système de notification côté serveur.

### 6.6 Clôture 🎯

- **Manuelle**, jamais planifiée.
- Une période se clôt lorsque les membres **se sont remboursés ET décident de la clore**. Pas de clôture unilatérale.
- 🔶 Mécanisme : une demande de clôture que **tous les membres actifs** confirment (même schéma que les confirmations de règlement). La demande n'est possible que si la période est échue et réglée.
- 🔶 « Réglée » : tous les soldes sont à zéro au résiduel d'arrondi près (écart reporté), ou les membres ont explicitement décidé de ne pas se rembourser (voir ci-dessous).
- À la clôture :
  1. snapshot dans `sharing_period_balances` (avec `period.terms`, politique `exclude` incluse) ;
  2. statut `CLOSED`, puis `SETTLED` quand tous les règlements sont confirmés ;
  3. l'écart d'arrondi (`net - settled`) devient le `carried_in` de la période suivante ;
  4. la proposition en attente ciblant la période est annulée ;
  5. les dépenses de la période sont verrouillées.
- **« Ne pas se rembourser »** : ce n'est pas un mode de partage. C'est une décision de règlement à l'échéance (« solder sans virement »), confirmée par tous, qui met les résiduels à zéro sans écrire de transaction. 🔶 à confirmer.
- Le blocage « on ne peut clore que si la précédente est réglée » n'existe plus en pratique : tant qu'une période n'est pas close, les suivantes **fusionnent** avec elle (§6.5).

### 6.7 Règlements (virements d'équilibrage) 🎯

- Le **débiteur** crée la demande avec son compte source (`from_account_id`).
- Le **créditeur** choisit son compte cible (`to_account_id`). Cela génère un virement `TRANSFER` **non partagé**.
- Le montant est libre (`amount` peut différer de `suggested_amount`). Les écarts sont reportés.
- **Tous les membres actifs confirment.**
- Une seule demande active par (période, débiteur, créditeur).
- Le compte de contrepartie du virement est **masqué** pour qui ne le détient pas (A ne voit pas le compte de B). `serialize_transaction` expose aujourd'hui `counterparty_account` sans masque ⛔.
- Le virement lié à un règlement est **verrouillé** en modification et suppression : 409, pas 500 (`transaction_id` est `RESTRICT`) ⛔.
- ⛔ **Trois membres ou plus** : le calcul des virements suggérés doit être défini et déterministe. 🔶 Proposition : appariement glouton du plus gros débiteur avec le plus gros créditeur, départage par id de membre, ce qui minimise le nombre de virements dans la plupart des cas et garantit un résultat stable. À valider avec des tests de propriété (somme nulle, nombre de virements ≤ n − 1).

### 6.8 Départ d'un membre ⛔ (chantier complexe, assumé)

Décisions de principe :

- Un **verrou** protège le départ d'un membre qui a un solde non réglé. 🔶 Je propose de **refuser** le départ (409) tant que le membre a un solde non nul dans une période **passée** non réglée. Il règle ou solde d'abord.
- Dans la **période en cours**, le départ est autorisé selon une option des règles (votée) :
  - **garder les dépenses** du membre sortant dans la période en cours ;
  - **ses revenus ne sont plus comptabilisés**.
- Quand un **nouveau membre** arrive dans une période où un ancien membre a des dépenses, ces dépenses sont **réparties aussi sur le nouveau membre** (option des règles).
- Ces options ajoutent des choix aux règles : complexité réelle, à réaliser **après** les règlements.
- ⛔ Trou existant : en `equal`, les parts d'un ancien membre comptent encore dans le partage. À corriger avec ce chantier.
- ⛔ Risque connu : un payeur `LEFT` sans part fait lever `ValueError` dans `build_balance_lines` à la lecture du groupe (500).

### 6.9 Suppression et archivage d'un groupe

- Suppression ✅ : réservée au créateur (403 pour un autre membre actif, 404 pour un non-membre). Refusée (409) dès qu'une période est `CLOSED` ou `SETTLED` : il faut alors **archiver**.
- Avant la suppression : allocations de revenu supprimées, transactions détachées (groupe, période **et payeur** remis à `NULL`), règles récurrentes détachées. Verrou `FOR UPDATE` sur le groupe.
- ⛔ Archivage : à implémenter. Un groupe archivé refuse invitations, propositions, votes, saisies et allocations.
- ⛔ Anonymisation d'un utilisateur : service à écrire (suggestion : `users.anonymized_at`).

### 6.10 Transactions partagées (écriture) ✅

- Seule une **dépense** (`EXPENSE`) porte un groupe (CHECK en base, 422 dans le schéma).
- Le payeur est l'utilisateur qui crée la dépense, écrit sur la jambe **compte** (`attributed_to_id`). La jambe catégorie n'en porte jamais.
- Garde-fous : membre `ACTIVE` d'un groupe non archivé, payeur ayant une part dans les règles de la période, devise du groupe.
- À la modification, le payeur est **conservé** si la dépense reste dans son groupe (un co-titulaire qui édite ne devient pas payeur).
- Lien en lot : `POST /groups/{id}/transactions` et `POST /groups/{id}/transactions/unlink` (100 ids max, tout ou rien, idempotent ; une dépense d'un **autre** groupe est un 409). Déliage refusé si la période est close.
- Une dépense liée l'est à un seul groupe ; la déplacer exige de la délier d'abord.
- ⛔ Récurrences : `scheduling.py::_instantiate_transaction` doit copier groupe et période, et remplir `attributed_to_id`. À faire après le modèle de périodes.

## 7. API

### 7.1 Existant ✅ (préfixe `/api/sharing`)

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/groups` | Liste |
| POST | `/groups` | Création |
| GET | `/groups/{id}` | Détail |
| DELETE | `/groups/{id}` | Suppression (créateur) |
| POST | `/groups/{id}/members` | Invitation |
| PATCH | `/groups/{id}/members/me` | Accepter ou refuser |
| POST | `/groups/{id}/terms` | Proposer des règles |
| POST | `/groups/{id}/terms/{terms_id}/votes` | Voter |
| GET | `/groups/{id}/income-allocations` | Mes allocations |
| PUT / DELETE | `/groups/{id}/income-allocations/{transaction_id}` | Créer/remplacer, retirer |
| POST | `/groups/{id}/transactions` | Lier des dépenses |
| POST | `/groups/{id}/transactions/unlink` | Délier |

Côté transactions : `sharing_group_public_id` à la création et au remplacement, `GET /api/transactions?sharing_group=<uuid>`.

### 7.2 Contrat de `POST /groups/{id}/terms`

- `equal` et `income_prorata` : aucune part ; `manual` : `shares = [{user_public_id, weight}]`.
- `zero_income_policy` : optionnel, `income_prorata` uniquement.
- `declared_income` n'est plus accepté en entrée. Il reste lisible en sortie tant que le modèle le porte.
- 🎯 La proposition portera une **période cible**.

### 7.3 Prévu 🎯

Création/fusion des périodes ; demande et confirmation de clôture ; règlements (création, choix du compte cible, confirmation, annulation) ; départ d'un groupe ; archivage.

## 8. Tests

- `../tests/unit` (sans base), `tests/integration` (PostgreSQL réel, rollback par test), `tests/api` (TestClient).
- Fixtures `alice`, `bob`, `group` centralisées dans `tests/conftest.py`. Les copies locales des anciens fichiers sont à supprimer. Les helpers `make_user` / `make_account` dupliqués dans `test_sharing.py` sont à unifier avec `../tests/factories.py`.
- Toute règle d'accès se teste avec **deux groupes**.
- Chaque bug corrigé apporte son test.
- Les tests d'API (contrat HTTP de `sharing_group_public_id`, codes d'erreur des endpoints sharing) sont **à écrire** ⛔.
- Les tests de propriété (somme des parts, somme nulle des virements) sont à ajouter avec le calcul à trois membres ou plus.

## 9. Pièges connus (à ne pas reproduire)

- `EXISTS` non corrélé dans un prédicat d'accès : tout le monde voit tout. Utiliser `Relation.any(...)` ou corréler explicitement.
- Confusion **user id / member id** : les paiements sont groupés par user, les parts par membre. Convertir avant `build_balance_lines`.
- FK composite `MATCH FULL` : écrire groupe et période **ensemble**, y compris pour les détacher.
- Pydantic v2 : un `datetime` non nul n'est pas accepté dans un champ `date`.
- Alembic autogenerate : ne détecte pas les CHECK ajoutés, ne crée pas `btree_gist`, ne supprime pas les types enum au downgrade, laisse des noms de FK à `None`. Migrations écrites à la main, avec noms explicites.
- Tests : `db.expire_all()` après ajout d'un membre ; les séquences ne sont pas annulées par le rollback.
- Remplacements de code : relire les vestiges (anciennes fonctions, `parametrize` perdu).
- Modifier une ligne de règles en place alors qu'une période l'utilise change son calcul : **dériver** de nouvelles règles.

## 10. Décisions ouvertes (à trancher avant d'écrire du code)

1. **Dépense future** : option A (période nullable) ou B (pas de lien tant que la période n'existe pas) ? (§4.3)
2. **Règles d'une période fusionnée** : celles de la plus ancienne période absorbée ? (§6.5)
3. **Création des périodes** : tâche planifiée, création à la volée, ou les deux ? (§6.5)
4. **Périodes futures déjà créées** : en crée-t-on à l'avance, ou seulement jusqu'à aujourd'hui ? (§6.5)
5. **Cible d'une proposition** : séparer cadence (groupe) et partage (période) ? Un seul `pending` global ou par période ? (§6.3)
6. **Clôture** : confirmation de tous les membres actifs ? Définition de « réglée » ? (§6.6)
7. **« Ne pas se rembourser »** : action « solder sans virement » confirmée par tous ? (§6.6)
8. **Départ d'un membre** : refus tant qu'un solde passé est non nul ? Forme des options de règles ? (§6.8)
9. **`declared_income`** : colonne supprimée ou ignorée ? (§6.4)
10. **Indicateur d'automatisme** sur les règles dérivées à l'acceptation d'une invitation (`proposed_by` est trompeur dans `SharingTermsOut`) : ajouter `is_automatic` ?

## 11. Feuille de route révisée

| Lot | Contenu | Dépend de |
|---|---|---|
| 0 | Corrections : lecture sur `period.terms`, payeur `LEFT` sans part, `income_missing` par période | Rien |
| 1 | Modèle de périodes : `merged_count`, période d'imputation des revenus, dépense future, création et fusion | Décisions 1 à 4 |
| 2 | Revenus par période et prorata recalculé (`prorata_unavailable`, `exclude`) | Lot 1 |
| 3 | Règles par période (cible d'une proposition, changement d'une période passée) | Lot 1, décision 5 |
| 4 | Clôture manuelle avec snapshot et report | Lots 1 à 3, décisions 6 et 7 |
| 5 | Règlements, calcul à 3 membres ou plus, masquage du compte de contrepartie, verrou du virement | Lot 4 |
| 6 | Départ d'un groupe et options de règles associées | Lot 5, décision 8 |
| 7 | Récurrences partagées | Lot 1 |
| 8 | Archivage, anonymisation | Indépendant |
| 9 | Tests d'API, nettoyage des fixtures | En continu |

## 12. Impact sur le code déjà livré

| Élément | Impact |
|---|---|
| `pick_booking_period` | Évolue (dépense future, période fusionnée) |
| `propose_sharing_terms`, `resolve_terms_effective_from`, `allowed_terms_start_dates`, `is_terms_stale` | Évoluent (cible de période) |
| `income_reference_window`, `load_income_totals`, `build_requested_shares` | Disparaissent ou changent de rôle (revenus par période) |
| `serialize_sharing_period`, `build_excluded_member_ids`, `is_prorata_unavailable` | Recalculés à partir des revenus de la période |
| `_cover_new_member` (étape 4) | Reste valable pour la copie de parts ; à revoir pour le cas « règles propres à chaque période » |
| Liaison et déliage de dépenses, payeur, groupe détaché à la suppression | Restent valables |
| Contrat `POST /terms` | Gagne une cible |

## 13. Bugs et nettoyages en suspens

- `SharingGroup.created_by` : typer `Mapped["User | None"]` (la colonne est nullable).
- Docstring de `SharingPeriodBalance` : `net = paid - due + carried_in`.
- `add_sharing_terms(group_id: int, …)` : vérifier le typage.
- Vérifier par `git grep` que l'option `periods` n'est plus utilisée dans `SHARING_GROUPS_DISPLAY_OPTIONS`.
- Front : retirer `declared_income` de l'entrée, ajouter `prorata_unavailable`, `paid_by_user_public_id`, `sharing_income_allocations`, les endpoints de liaison, et afficher la période réelle d'imputation d'une dépense.

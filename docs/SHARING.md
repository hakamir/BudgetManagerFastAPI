# Sharing Groups : architecture et décisions

> Source de vérité pour la construction des groupes de partage. `CONVENTIONS.md` reste la référence
> pour l'organisation générale du code ; ce document la complète pour le périmètre `sharing`
> (voir §3 pour les écarts à corriger dans `CONVENTIONS.md`).
>
> Dernière mise à jour : 2 octobre 2026 (décisions 1 à 10 intégrées : période nullable, règles de la période
> fusionnée, création des périodes, périodes futures, suppression d'une période future, fusion par Celery,
> PostgreSQL 18.4, règlements conservés à la fusion, propagation des règles aux périodes futures, payeur d'une
> dépense sans période). Rédigé à partir des échanges de conception et des fichiers fournis.
> Rien de ce qui est marqué 🎯, 🔶 ou ⛔ n'est implémenté.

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
3. Une dépense datée **après toutes les périodes existantes** est acceptée, liée au groupe **sans période**, et
   comptabilisée quand la période qui la couvre est créée. Le front avertit l'utilisateur. 🎯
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
| Docstring de `access.py` | Renvoie à `docs/CONVENTIONS.md` | Vérifier le chemin réel |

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
| `sharing_periods` | starts_on / ends_on inclusifs, status `open` / `closed` / `settled`, `terms_id` (RESTRICT), exclusion anti-chevauchement (gist), unique (group, starts_on), unique (group, id) |
| `sharing_period_balances` | Snapshot de clôture : paid, due, carried_in, settled |
| `sharing_settlements` (+ confirmations) | Modèle seul, aucune logique. `period_id` en RESTRICT. Statuts `requested` / `awaiting_confirmation` / `confirmed` / `cancelled`. Index unique partiel `uq_sharing_settlements_active_pair` sur (period, débiteur, créditeur) hors `cancelled` |
| `sharing_income_allocations` | (groupe, membre, transaction de revenu, montant). Unique (groupe, transaction). **Aucun `period_id` aujourd'hui** |
| `transactions` | `sharing_group_id` + `sharing_period_id` (FK composite `MATCH FULL` **actuelle**, RESTRICT, à relâcher : voir §4.3). CHECK `ck_transactions_sharing_expense_only` |
| `recurring_transactions` | `sharing_group_id` (RESTRICT) |
| `postings.attributed_to_id` | **Source unique du payeur**, sur la jambe compte uniquement |

### 4.2 Évolutions décidées 🎯

1. **Périodes fusionnées** : `sharing_periods.merged_count` (nombre de périodes agrégées dans la ligne, ≥ 1).
2. **Période nullable** : `transactions.sharing_period_id` et `sharing_income_allocations.period_id` peuvent être `NULL` (voir §4.3).
3. **Revenus par période** : `sharing_income_allocations.period_id`. Les `declared_income` figés dans `sharing_terms_shares` disparaissent du calcul (voir §6.4).
4. **Règles par période** : les règles s'appliquent à une période (`sharing_periods.terms_id` est déjà la source de vérité) et peuvent être changées pour une période passée non close (voir §6.3).
5. **Règlements et fusion** : l'index unique `uq_sharing_settlements_active_pair` doit être revu (voir §6.5, « Fusion »).
6. **Option de départ** dans les règles : champs décrivant la politique de départ d'un membre (voir §6.8). 🔶 forme exacte à définir.

### 4.3 Période nullable 🎯 (décidé), migration ⛔

Une dépense peut porter un groupe **sans** période : dépense datée dans le futur, ou période future supprimée (voir §6.5). Conséquences :

- **FK composite** : `MATCH FULL` interdit « groupe renseigné, période `NULL` ». Elle devient `MATCH SIMPLE` (`(sharing_group_id, sharing_period_id)` → `sharing_periods(group_id, id)`) : la FK n'est pas vérifiée si une colonne est `NULL`, et reste garantie quand les deux sont renseignées.
- **CHECK à ajouter** : `sharing_period_id IS NULL OR sharing_group_id IS NOT NULL` (jamais de période sans groupe).
- **Suppression d'une période** ✅ décidé : PostgreSQL **18.4**, donc `ON DELETE SET NULL (sharing_period_id)` (colonnes listées, PostgreSQL ≥ 15) remet la période à `NULL` **en base**, sans toucher au groupe. Un `SET NULL` sans liste de colonnes viderait aussi `sharing_group_id` : à ne pas utiliser. 🔶 À vérifier avant d'écrire la migration : la syntaxe exacte avec `MATCH SIMPLE`, et le rendu SQLAlchemy 2.0 (`ondelete="SET NULL (sharing_period_id)"`) ; sinon DDL brut dans la migration écrite à la main.
- **Allocations de revenu** : `period_id` nullable, même règle que les dépenses. 🔶 FK proposée : composite `(group_id, period_id)` → `sharing_periods(group_id, id)`, `MATCH SIMPLE`, `ON DELETE SET NULL (period_id)`. Ici `group_id` est `NOT NULL`, donc la colonne listée évite aussi de toucher au groupe. Pas de CHECK nécessaire (le groupe est toujours renseigné).
- **Détachement d'un groupe** (`detach_group_transactions`) : remet toujours **groupe et période** à `NULL`, et le payeur.
- **Lecture** : une dépense sans période n'est pas comptée dans un solde et n'est pas affichée dans une période. Elle reste visible dans `?sharing_group=`. 🔶 le front l'affiche comme « en attente de période ».
- **Inchangés** : exclusion gist, unique `(group, starts_on)`, unique `(group, id)`.
- **Toujours ouvert** : la contrainte « un seul `pending` par groupe » (voir §6.3).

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
- 🎯 Avec les périodes futures (§6.5), les règles dérivées doivent aussi être appliquées à **toutes les périodes futures** (voir « Propagation des règles »).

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

**Propagation des règles aux périodes futures 🎯 (décidé).**

- Quand des règles sont **acceptées**, qu'elles soient appliquées immédiatement (période en cours rebasculée) ou non, **toutes les périodes futures** (`starts_on > today`) sont rebasculées sur ces règles : leur `terms_id` pointe vers les règles acceptées.
- « Rebasculer » signifie ici : mettre à jour `sharing_periods.terms_id`. Une période déjà commencée n'est pas concernée, sauf `apply_immediately` pour la période en cours.
- Même chose pour les règles dérivées à l'acceptation d'une invitation (§6.1) : elles remplacent les règles des périodes futures.
- Conséquence : à tout instant, toutes les périodes futures d'un groupe partagent les mêmes règles. Une période créée plus tard reçoit `upcoming_terms` si elles existent, sinon `current_terms` (§6.5).
- 🔶 Il n'existe donc pas de règles « propres » à une période future : seule une période passée non close ou la période en cours peut avoir des règles ciblées par une proposition.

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

**Création automatique (Celery).**

- Première période : le 1er du mois de création (cadence mensuelle par défaut) ✅.
- Les périodes manquantes sont créées par une **tâche planifiée Celery**, basée sur la date (modèle : `app/worker/tasks.py` et `celery_app.py`). Elle ne **ferme** et ne **règle** jamais rien.
- Schéma de la tâche, calqué sur `recurrences.dispatch_due` : une tâche planifiée qui liste les groupes concernés, puis une tâche **par groupe** avec `today_iso` injecté (le même pour tous, même à cheval sur minuit), sous `lock_sharing_group`. Fuseau : `Europe/Paris`, comme l'existant. Un seul service partagé par la tâche et l'action manuelle.
- Une période créée adopte les règles de `upcoming_terms` si elles existent, sinon celles de `current_terms`.
- Ordre dans la tâche d'un groupe : **créer** les périodes manquantes, puis **fusionner** les périodes échues non closes.

**Création manuelle, en avance.**

- Un utilisateur peut créer une ou plusieurs périodes **futures** d'un clic, y compris **en lot** (batch). Mêmes règles : `upcoming_terms` si elles existent, sinon `current_terms`.
- À la création d'une période (automatique ou manuelle), les dépenses du groupe **sans période** dont la date est couverte lui sont rattachées automatiquement. Même règle pour les allocations de revenu. Une seule mise à jour par table, sous le verrou du groupe.

**Suppression d'une période future ✅ (décidé).**

- Possible **si et seulement si** `starts_on > today` (la période n'a pas commencé), quelle que soit sa position parmi les périodes futures.
- Une période qui n'a pas commencé ne peut être ni close ni réglée : le statut et l'existence d'un règlement n'interdisent donc rien. 🔶 Garde-fou : un règlement ne devrait pas pouvoir exister sur une période future (la demande de règlement exige une période échue, §6.7) ; la FK `sharing_settlements.period_id` reste en `RESTRICT` et protège ce cas.
- Les transactions et allocations qui lui étaient liées **restent liées au groupe** : seule leur période repasse à `NULL` (§4.3, en base). Elles ne sont plus affichées, faute de période support.
- Si la période est recréée (automatiquement ou à la main), elles s'y rattachent de nouveau (leur date est dans sa plage).

**Statistiques et clôture d'une période future.**

- Une période future affiche ses statistiques (calcul `equal`, `income_prorata` ou `manual`).
- Sa **clôture est impossible** tant qu'elle n'est pas au moins **en cours** (ou antérieure) : une clôture suppose une date de fin passée.

**Pas d'accumulation : les périodes passées non closes fusionnent.**

- À tout instant, un groupe a au plus : une **période passée fusionnée** non close (avec `merged_count`), la **période en cours**, et des périodes **futures** éventuelles.
- Quand la période en cours échoit sans avoir été close, elle est absorbée par la période passée : `ends_on` repoussé, `merged_count + 1`, ses transactions et allocations rattachées à la ligne fusionnée.
- Valable pour **toutes** les unités (jour, semaine, mois). Six mois sans compte donnent une seule période fusionnée (`merged_count = 6`) où les revenus et dépenses saisis ensuite s'additionnent.
- ✅ **Règles de la période fusionnée : celles de la plus récente période absorbée.** Une règle récente prévaut sur une ancienne. Elles restent modifiables par vote (§6.3).
- ✅ **La fusion est faite par la tâche Celery uniquement**, pas à la volée. Une dépense saisie entre l'échéance et le passage de la tâche (planifiée vers 00:10, Europe/Paris) tombe dans la période échue non close : c'est correct. 
- 🎯 **Avertissement la veille** : le front prévient l'utilisateur que deux périodes antérieures vont être fusionnées le lendemain. Le serveur expose la date prévue, calculée en lecture (voir « Lecture »).

**Fusion et règlements 🎯 (décidé).** Les règlements déjà confirmés sont **conservés et pris en compte** dans le calcul de la période fusionnée. Le solde de la ligne fusionnée est un solde **cumulé** : payé − dû sur toute la plage fusionnée, moins ce qui a déjà été réglé.

Exemple (3 membres A, B, C ; B est le plus gros payeur) :

| Étape | A | C |
|---|---|---|
| Période 1 : dû à B | 100 | 50 |
| A vire 100 à B (règlement confirmé) | 0 | 50 |
| Période 2 : dû à B | 50 | 50 |
| **Fusion 1 + 2** (à l'échéance de la période 2) | **50** | **100** |

Conséquences à implémenter :

- Le règlement reste rattaché à la ligne **survivante** (la plus ancienne). La ligne absorbée est supprimée après rattachement de ses transactions, allocations et règlements : l'ordre compte, car `transactions` et `sharing_settlements` pointent vers les périodes en `RESTRICT`.
- Le calcul d'une période non close est : `paid − due + carried_in − (règlements confirmés)`. Il est fait **en lecture**, jusqu'au snapshot de clôture.
- ⛔ **Index unique `uq_sharing_settlements_active_pair`** : il porte sur (période, débiteur, créditeur) hors `cancelled`. Après rattachement, deux règlements du même couple (un par période absorbée) entreraient en collision. 🔶 Proposition : restreindre l'unicité aux statuts **non confirmés** (`requested`, `awaiting_confirmation`) ; les règlements `confirmed` s'additionnent librement.
- 🔶 Les demandes **non confirmées** (`requested`, `awaiting_confirmation`) de la période absorbée sont **annulées** à la fusion : leur `suggested_amount` n'a plus de sens. Les règlements `confirmed` sont conservés. À valider.
- ⛔ Cas à tester : règles différentes entre les périodes absorbées. Le dû est recalculé avec les règles de la plus récente sur **toute** la plage ; un règlement confirmé peut alors dépasser le dû, ce qui crée une créance inverse. C'est cohérent mathématiquement, mais à afficher clairement.

**Imputation d'une dépense** (`pick_booking_period`, à faire évoluer) :

| Date de la dépense | Résultat |
|---|---|
| Dans une période non close (passée fusionnée, en cours ou future déjà créée) | Cette période |
| Antérieure à la plus ancienne période non close | La plus ancienne non close (dépense oubliée), date conservée |
| Postérieure à toutes les périodes existantes | ✅ Dépense liée au **groupe**, période `NULL` ; rattachée quand la période est créée. Le front avertit : « comptabilisée quand la période qui la couvre sera créée » |

**Payeur d'une dépense sans période ✅ (décidé).** Le payeur doit avoir une part dans les règles de référence (`upcoming_terms` sinon `current_terms`), et ces règles couvrent toujours exactement les membres actifs (§6.2). Comme toutes les périodes futures prennent les règles les plus récentes (§6.3), la période créée plus tard aura une part pour tout payeur encore actif. **Non bloquant.** Le seul risque résiduel est un payeur devenu `LEFT` avant le rattachement : il relève du chantier de départ (§6.8).

**Lecture.**

- Le report (`carried_in`) d'une période close s'affiche dans la période suivante, en direct.
- ⛔ `serialize_sharing_period` doit lire `period.terms` (et le snapshot `due_amount` pour une période close), pas `pick_current_terms(group.terms, today)`.
- 🔶 `periods_awaiting_closure` dans `SharingGroupOut` : la période passée non close, que le front affiche comme notification. Pas de notification côté serveur.
- 🔶 `merge_planned_on: date | None` dans `SharingGroupOut` (ou dans la période) : date prévue de la prochaine fusion (lendemain de l'échéance de la période en cours, s'il existe une période passée non close). Calculée en lecture par le domaine, pour l'avertissement de la veille.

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
- Une seule demande active par (période, débiteur, créditeur) : unicité à revoir avec la fusion (§6.5).
- Une demande de règlement exige une période **échue** (pas de règlement sur une période future ou en cours). 🔶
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
- ⛔ Lié aux dépenses sans période (§6.5) : un payeur `LEFT` avant le rattachement n'a plus de part garantie.

### 6.9 Suppression et archivage d'un groupe

- Suppression ✅ : réservée au créateur (403 pour un autre membre actif, 404 pour un non-membre). Refusée (409) dès qu'une période est `CLOSED` ou `SETTLED` : il faut alors **archiver**.
- Avant la suppression : allocations de revenu supprimées, transactions détachées (groupe, période **et payeur** remis à `NULL`), règles récurrentes détachées. Verrou `FOR UPDATE` sur le groupe.
- ⛔ Archivage : à implémenter. Un groupe archivé refuse invitations, propositions, votes, saisies et allocations. La tâche Celery des périodes ignore les groupes archivés. 🔶
- ⛔ Anonymisation d'un utilisateur : service à écrire (suggestion : `users.anonymized_at`).

### 6.10 Transactions partagées (écriture) ✅

- Seule une **dépense** (`EXPENSE`) porte un groupe (CHECK en base, 422 dans le schéma).
- Le payeur est l'utilisateur qui crée la dépense, écrit sur la jambe **compte** (`attributed_to_id`). La jambe catégorie n'en porte jamais.
- Garde-fous : membre `ACTIVE` d'un groupe non archivé, payeur ayant une part dans les règles de la période, devise du groupe.
- À la modification, le payeur est **conservé** si la dépense reste dans son groupe (un co-titulaire qui édite ne devient pas payeur).
- Lien en lot : `POST /groups/{id}/transactions` et `POST /groups/{id}/transactions/unlink` (100 ids max, tout ou rien, idempotent ; une dépense d'un **autre** groupe est un 409). Déliage refusé si la période est close.
- Une dépense liée l'est à un seul groupe ; la déplacer exige de la délier d'abord.
- ⛔ Récurrences : `scheduling.py::_instantiate_transaction` doit copier groupe et période, et remplir `attributed_to_id`. Aujourd'hui il copie `attributed_to_id` des `RecurringPosting` mais **pas** `sharing_group_id` ni `sharing_period_id` (vérifié dans le fichier fourni). À faire après le modèle de périodes.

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

Création de périodes en lot (manuelle) et suppression d'une période future ; demande et confirmation de clôture ; règlements (création, choix du compte cible, confirmation, annulation) ; départ d'un groupe ; archivage. La fusion n'a pas d'endpoint : elle est faite par la tâche Celery.

## 8. Tests

- `tests/unit` (sans base), `tests/integration` (PostgreSQL réel, rollback par test), `tests/api` (TestClient).
- Fixtures `alice`, `bob`, `group` centralisées dans `tests/conftest.py` (`today = date(2026, 9, 15)`). Les copies locales des anciens fichiers sont à supprimer. Les helpers `make_user` / `make_account` dupliqués dans `test_sharing.py` sont à unifier avec `tests/factories.py`.
- Le schéma de test est créé par `Base.metadata.create_all` (pas par Alembic) : les contraintes ajoutées par migration à la main (CHECK, `MATCH SIMPLE`, `ON DELETE SET NULL (colonne)`) doivent **aussi** être déclarées dans les modèles, sinon les tests d'intégration ne les voient pas. ⛔ à garder en tête au lot 1.
- Toute règle d'accès se teste avec **deux groupes**.
- Chaque bug corrigé apporte son test.
- Les tests d'API (contrat HTTP de `sharing_group_public_id`, codes d'erreur des endpoints sharing) sont **à écrire** ⛔.
- Les tests de propriété (somme des parts, somme nulle des virements) sont à ajouter avec le calcul à trois membres ou plus.
- Lot 1 : tests de la fusion (avec et sans règlement confirmé, exemple A/B/C de §6.5), de la suppression d'une période future (période repassée à `NULL`, groupe conservé), du rattachement à la création, de la propagation des règles aux périodes futures.

## 9. Pièges connus (à ne pas reproduire)

- `EXISTS` non corrélé dans un prédicat d'accès : tout le monde voit tout. Utiliser `Relation.any(...)` ou corréler explicitement.
- Confusion **user id / member id** : les paiements sont groupés par user, les parts par membre. Convertir avant `build_balance_lines`.
- FK composite : aujourd'hui `MATCH FULL` (groupe et période toujours ensemble). Après la migration de §4.3 (`MATCH SIMPLE` + CHECK), le groupe peut être seul, mais jamais la période seule. Pour **détacher**, remettre les deux à `NULL`.
- Pydantic v2 : un `datetime` non nul n'est pas accepté dans un champ `date`.
- Alembic autogenerate : ne détecte pas les CHECK ajoutés, ne crée pas `btree_gist`, ne supprime pas les types enum au downgrade, laisse des noms de FK à `None`. Migrations écrites à la main, avec noms explicites.
- Tests : `db.expire_all()` après ajout d'un membre ; les séquences ne sont pas annulées par le rollback.
- Remplacements de code : relire les vestiges (anciennes fonctions, `parametrize` perdu).
- Modifier une ligne de règles en place alors qu'une période l'utilise change son calcul : **dériver** de nouvelles règles.
- Fusion : supprimer la ligne absorbée **avant** d'avoir rattaché ses transactions, allocations et règlements échoue (`RESTRICT`).

## 10. Décisions

### 10.1 Tranchées ✅

| # | Décision | Où |
|---|---|---|
| 1 | Période **nullable** pour une dépense future | §4.3 |
| 2 | Règles d'une période fusionnée : celles de la **plus récente** période absorbée | §6.5 |
| 3 | Création des périodes : tâche **Celery** basée sur la date, règles de `upcoming_terms` | §6.5 |
| 4 | Création de périodes **futures** par l'utilisateur, en lot ; rattachement automatique des dépenses ; suppression possible sans perdre les liens | §6.5 |
| 5 | Suppression d'une période : possible **si et seulement si** `starts_on > today` (n'importe quelle période future) ; statut et règlement n'interdisent rien ; les transactions repassent à `period = NULL` | §6.5 |
| 6 | Fusion des périodes passées non close : **tâche Celery uniquement** ; le front avertit la veille | §6.5 |
| 7 | PostgreSQL **18.4** : `ON DELETE SET NULL (colonne)` disponible, détachement fait en base | §4.3 |
| 8 | Fusion et règlements : les règlements confirmés sont **conservés et déduits** du solde cumulé de la période fusionnée | §6.5 |
| 9 | Règles acceptées (immédiates ou non) : **toutes les périodes futures** passent sur ces règles | §6.3 |
| 10 | Payeur d'une dépense sans période : **non bloquant** ; risque résiduel limité au départ d'un membre | §6.5, §6.8 |

### 10.2 Encore ouvertes 🔶

1. **Cible d'une proposition** : séparer cadence (groupe) et partage (période) ? Un seul `pending` global ou par période ? (§6.3)
2. **Clôture** : confirmation de tous les membres actifs ? Définition de « réglée » ? (§6.6)
3. **« Ne pas se rembourser »** : action « solder sans virement » confirmée par tous ? (§6.6)
4. **Départ d'un membre** : refus tant qu'un solde passé est non nul ? Forme des options de règles ? (§6.8)
5. **`declared_income`** : colonne supprimée ou ignorée ? (§6.4)
6. **Indicateur d'automatisme** (`is_automatic`) sur les règles dérivées à l'acceptation d'une invitation (§6.1).
7. **Index unique des règlements** : restreindre aux statuts non confirmés pour permettre la fusion ? (§6.5)
8. **Demandes non confirmées à la fusion** : les annuler automatiquement ? (§6.5)
9. **FK de `period_id` sur les allocations** : composite `MATCH SIMPLE` + `SET NULL (period_id)` comme proposé en §4.3 ? (à confirmer en lisant la migration)
10. **`merge_planned_on`** : champ exposé et son emplacement dans la sortie. (§6.5)

## 11. Feuille de route révisée

| Lot | Contenu | Dépend de |
|---|---|---|
| 0 | Corrections : lecture sur `period.terms`, payeur `LEFT` sans part, `income_missing` par période | Rien |
| 1 | **Modèle de périodes** : migration (`merged_count`, `MATCH SIMPLE` + CHECK + `SET NULL (sharing_period_id)`, `period_id` nullable sur les allocations), création Celery, création manuelle en lot, suppression d'une période future, rattachement des dépenses et allocations, propagation des règles aux périodes futures, `pick_booking_period` revu, fusion (avec conservation des règlements confirmés) | Décisions ouvertes 7 à 9 (§10.2) pour la fusion ; migration et création : aucune |
| 2 | Revenus par période et prorata recalculé (`prorata_unavailable`, `exclude`) | Lot 1 |
| 3 | Règles par période (cible d'une proposition, changement d'une période passée) | Lot 1, décision ouverte 1 |
| 4 | Clôture manuelle avec snapshot et report | Lots 1 à 3, décisions ouvertes 2 et 3 |
| 5 | Règlements, calcul à 3 membres ou plus, masquage du compte de contrepartie, verrou du virement | Lot 4 |
| 6 | Départ d'un groupe et options de règles associées | Lot 5, décision ouverte 4 |
| 7 | Récurrences partagées | Lot 1 |
| 8 | Archivage, anonymisation | Indépendant |
| 9 | Tests d'API, nettoyage des fixtures | En continu |

Découpage du lot 1 : (a) migration et modèle ; (b) domaine (`pick_booking_period`, création des périodes, fusion, propagation des règles) avec tests unitaires ; (c) services et endpoints (création en lot, suppression, rattachement) ; (d) tâche Celery (`dispatch` + une tâche par groupe).

## 12. Impact sur le code déjà livré

| Élément | Impact |
|---|---|
| `pick_booking_period` | Évolue : aujourd'hui il lève `ConflictError` quand la date dépasse les périodes ouvertes ; doit renvoyer « aucune période » (`None`) et gérer la période fusionnée et les périodes futures créées |
| `_resolve_shared_bookings`, `link_transactions_to_group` | Acceptent une période `NULL` (le payeur doit toujours avoir une part dans les règles ; règles de référence : `upcoming_terms` ou `current_terms`) |
| `detach_group_transactions`, `load_paid_totals` | Détachement inchangé ; les dépenses sans période n'entrent dans aucun solde |
| `load_current_periods`, `list_open_periods` | À revoir : la période fusionnée est passée et non close ; les périodes futures ne sont pas « en cours » |
| `propose_sharing_terms`, `resolve_terms_effective_from`, `allowed_terms_start_dates`, `is_terms_stale` | Évoluent (cible de période, propagation aux périodes futures à l'acceptation) |
| `income_reference_window`, `load_income_totals`, `build_requested_shares` | Disparaissent ou changent de rôle (revenus par période : `load_income_totals` filtre aujourd'hui par fenêtre de dates sur `booked_on`) |
| `serialize_sharing_period`, `build_excluded_member_ids`, `is_prorata_unavailable` | Recalculés à partir des revenus de la période |
| `_cover_new_member` (étape 4) | Reste valable pour la copie de parts ; doit aussi rebasculer les périodes futures |
| Liaison et déliage de dépenses, payeur, groupe détaché à la suppression | Restent valables |
| Contrat `POST /terms` | Gagne une cible |
| Modèles `Transaction` et `SharingIncomeAllocation` | Déclarer en Python la FK `MATCH SIMPLE`, le CHECK et le `SET NULL (colonne)` (les tests utilisent `create_all`) |

## 13. Bugs et nettoyages en suspens

Vérifiés comme **déjà faits** dans les fichiers fournis le 2 octobre 2026 (à retirer de la liste) : `SharingGroup.created_by` typé `"User | None"`, docstring de `SharingPeriodBalance` (`Net = paid_amount - due_amount + carried_in_amount`), `add_sharing_terms(group_id: int, …)`.

Restent :

- Vérifier par `git grep` que l'option `periods` n'est plus utilisée dans `SHARING_GROUPS_DISPLAY_OPTIONS` (absente de `app/repositories/sharing.py` ; autres usages non vérifiés).
- Commentaire de `SharingPeriodBalance` : un caractère accentué (« résidual ») s'affiche mal dans le bundle. Probablement dû à l'encodage de l'export PowerShell ; à confirmer sur le fichier source.
- Front : retirer `declared_income` de l'entrée, ajouter `prorata_unavailable`, `paid_by_user_public_id`, `sharing_income_allocations`, les endpoints de liaison, afficher la période réelle d'imputation d'une dépense, l'avertissement de fusion, et l'état « en attente de période ».

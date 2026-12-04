# Budget Manager

> Application web de gestion de budget personnel et partagé : comptes, transactions, récurrences, analyses et
> partage de dépenses entre plusieurs personnes.

![Status](https://img.shields.io/badge/status-en%20développement-orange)
![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.162-009688?logo=fastapi&logoColor=white)
![Vue](https://img.shields.io/badge/Vue-3.5-4FC08D?logo=vuedotjs&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-18-4169E1?logo=postgresql&logoColor=white)

> [!WARNING]
> Le projet est **en cours de développement** et n'a pas encore fait l'objet d'une release. Les API, le schéma de
> base de données et l'interface peuvent encore évoluer. Voir [État du projet](#9-état-du-projet).

---

## Sommaire

1. [Présentation](#1-présentation)
2. [Fonctionnalités](#2-fonctionnalités)
3. [Stack technique](#3-stack-technique)
4. [Architecture](#4-architecture)
5. [Modèle de données](#5-modèle-de-données)
6. [Démarrage rapide](#6-démarrage-rapide)
7. [Commandes utiles](#7-commandes-utiles)
8. [Tests et performances](#8-tests-et-performances)
9. [État du projet](#9-état-du-projet)
10. [Documentation complémentaire](#10-documentation-complémentaire)

---

## 1. Présentation

**Budget Manager** permet de suivre ses finances au quotidien :

- enregistrer ses dépenses, revenus et virements sur un ou plusieurs comptes (y compris des **comptes joints**) ;
- classer chaque opération dans une catégorie (catalogue système traduit + catégories personnelles) ;
- automatiser les opérations répétitives (loyer, abonnements, salaire…) grâce aux **récurrences** ;
- visualiser l'évolution de son budget (tableau de bord, comparaison de périodes, détail par groupe de catégories) ;
- **partager des dépenses** au sein d'un groupe (couple, colocation…) : l'application calcule qui doit quoi à qui,
  selon des règles de répartition votées par les membres.

L'interface est disponible en **anglais** et en **français**.

---

## 2. Fonctionnalités

Les modules s'articulent autour des **transactions** : les comptes et les catégories les structurent, les
récurrences les génèrent, les analyses et le partage les exploitent.

```mermaid
flowchart LR
    user["<b>👤 Utilisateur</b><br/>Inscription / connexion<br/>Mot de passe oublié<br/>Profil, avatar, langue<br/>Onboarding guidé"]

    subgraph base[Structure]
        direction TB
        acc["<b>🏦 Comptes</b><br/>Personnels et joints<br/>Soldes calculés<br/>Archivage"]
        cat["<b>🗂️ Catégories</b><br/>Groupes de catégories<br/>Catalogue système traduit<br/>Icônes"]
    end

    rec["<b>🔁 Récurrences</b><br/>Jour / semaine / mois / année<br/>Révisions de montant datées<br/>Génération chaque nuit"]

    tx["<b>💸 Transactions</b><br/>Dépense / revenu / virement<br/>Saisie multiple<br/>Recherche avancée"]

    subgraph usage[Exploitation]
        direction TB
        ana["<b>📊 Analyses</b><br/>Tableau de bord<br/>Comparaison de périodes<br/>Détail par groupe"]
        sha["<b>🤝 Partage</b><br/>Groupes et invitations<br/>Règles votées à l'unanimité<br/>Soldes par période<br/>Clôtures et virements"]
    end

    user --> base
    base --> tx
    rec -->|génère| tx
    tx --> usage
```

| Module          | Description                                                                                                                                     | Écran                                     |
|-----------------|-------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------|
| **Auth**        | Inscription, connexion, rafraîchissement de session, déconnexion, réinitialisation du mot de passe par e-mail.                                  | `/auth/*`                                 |
| **Onboarding**  | Parcours de première connexion : profil (nom, prénom), puis création du premier compte.                                                         | `/onboarding`                             |
| **Overview**    | Tableau de bord : solde, totaux de la période vs période précédente, répartition par groupe de catégories, points saillants, ajout rapide.      | `/dashboard/overview`                     |
| **Accounts**    | Liste des comptes et de leurs transactions, création multiple (dépenses/revenus groupés par catégorie, virements), détail, recherche avancée.   | `/dashboard/accounts`                     |
| **Recurring**   | Transactions récurrentes avec historique de révisions de montant ; les occurrences dues sont générées chaque nuit.                             | `/dashboard/recurring`                    |
| **Sharing**     | Groupes de partage : membres, règles de répartition (`equal`, `income_prorata`, `manual`), périodes mensuelles, clôtures, virements, départs. | `/dashboard/shared`                       |
| **Settings**    | Profil utilisateur, avatar (recadrage), mot de passe, langue.                                                                                   | `/dashboard/settings`                     |

---

## 3. Stack technique

| Couche            | Technologies                                                                                       |
|-------------------|----------------------------------------------------------------------------------------------------|
| **Backend**       | Python 3.14, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic                                           |
| **Base de données** | PostgreSQL 18                                                                                    |
| **Cache / sessions** | Redis 7 (sessions de refresh token, limitation, jetons de réinitialisation)                     |
| **Tâches planifiées** | Celery (worker + beat), broker Redis                                                           |
| **Sécurité**      | JWT RS256 (PyJWT + cryptography), hachage Argon2, refresh token en cookie HttpOnly avec rotation    |
| **Frontend**      | Vue 3 (`<script setup>`), TypeScript, Vite, Pinia, Vue Router, vue-i18n, Tailwind CSS 4, Axios, Lucide |
| **Infrastructure** | Docker Compose, Nginx (reverse proxy, rate limiting, fichiers statiques), Mailpit (SMTP de dev)    |
| **Tests**         | pytest (unitaires, intégration sur base PostgreSQL dédiée, tests d'architecture)                    |

---

## 4. Architecture

### 4.1 Vue d'ensemble des services

Tous les services tournent dans Docker Compose. Nginx est le seul point d'entrée exposé.

```mermaid
flowchart LR
    user([Navigateur])

    subgraph compose[Docker Compose]
        nginx[Nginx<br/>:80]
        front[Frontend<br/>Vite / Vue 3]
        api[API<br/>FastAPI / Uvicorn]
        worker[Celery worker]
        beat[Celery beat]
        db[(PostgreSQL 18)]
        redis[(Redis 7)]
        mailpit[Mailpit<br/>:8025]
        avatars[/data/avatars/]
    end

    user -->|HTTP| nginx
    nginx -->|/| front
    nginx -->|/api/*| api
    nginx -->|/avatars/*| avatars
    api --> db
    api --> redis
    api -->|SMTP| mailpit
    api -->|écriture| avatars
    beat -->|planifie| redis
    redis -->|tâches| worker
    worker --> db
```

| Service    | Rôle                                                                                                   | Port exposé (hôte)   |
|------------|--------------------------------------------------------------------------------------------------------|----------------------|
| `nginx`    | Reverse proxy, limitation de débit par route (login, reset, change-password…), en-têtes de sécurité    | `80`                 |
| `frontend` | Serveur de développement Vite                                                                          | —                    |
| `api`      | API REST FastAPI                                                                                       | —                    |
| `db`       | PostgreSQL                                                                                             | `127.0.0.1:5432` (dev) |
| `redis`    | Sessions, cache, broker Celery                                                                         | —                    |
| `worker`   | Exécution des tâches Celery                                                                            | —                    |
| `beat`     | Planification des tâches Celery                                                                        | —                    |
| `mailpit`  | Capture des e-mails envoyés en développement                                                           | `127.0.0.1:8025`     |

### 4.2 Architecture du backend

Le backend suit une architecture en couches stricte. Les règles d'import sont **vérifiées par un test**
(`tests/unit/test_architecture.py`).

```mermaid
flowchart TD
    R[routers<br/><i>HTTP uniquement</i>] --> S[services<br/><i>orchestration, seuls à commit</i>]
    S --> RP[repositories<br/><i>SQL, prédicats d'accès, verrous</i>]
    S --> D[domain<br/><i>règles métier pures, sans I/O</i>]
    S --> SE[serializers<br/><i>ORM → Pydantic</i>]
    RP --> M[models<br/><i>tables SQLAlchemy</i>]
    R -.-> SC[schemas<br/><i>entrées / sorties Pydantic</i>]
    SE -.-> SC
    D -.->|exceptions métier| E[api/errors<br/><i>→ 404 / 409 / 422 / 403</i>]
```

| Dossier             | Responsabilité                                                                                         | Interdits                               |
|---------------------|--------------------------------------------------------------------------------------------------------|-----------------------------------------|
| `app/routers/`      | Déclaration des routes, dépendances FastAPI, un appel de service par route                             | Logique métier, accès direct à la base  |
| `app/services/`     | Orchestration d'un cas d'usage ; **un appel = une transaction**, `commit` explicite                    | —                                       |
| `app/repositories/` | Requêtes SQL, contrôle d'accès (`access.py`), options de chargement ; `flush` autorisé                 | `commit`, `HTTPException`               |
| `app/domain/`       | Règles pures : partie double, récurrences, révisions, périodes, calculs analytiques, partage, i18n…   | `Session`, `fastapi`                    |
| `app/serializers/`  | Conversion des modèles ORM en réponses Pydantic                                                        | —                                       |
| `app/schemas/`      | Schémas Pydantic d'entrée et de sortie                                                                 | —                                       |
| `app/models/`       | Modèles SQLAlchemy                                                                                     | —                                       |
| `app/api/`          | Dépendances (`deps.py`), gestion des erreurs (`errors.py`), paramètres communs (`params.py`, locale)   | —                                       |
| `app/worker/`       | Application Celery et tâches planifiées                                                                | —                                       |
| `app/seeds/`        | Catalogue d'icônes et de catégories système                                                            | —                                       |

**Conventions clés**

- Les réponses sont toujours des **modèles Pydantic** (jamais de `dict` bruts).
- Seuls les identifiants publics (`public_id: UUID`) sortent de l'API.
- La **locale** est transmise par la requête ; à défaut de traduction, repli sur `en-US`.
- Les erreurs métier (`NotFoundError`, `ConflictError`, `InvalidInputError`, `ForbiddenError`) sont levées dans le
  domaine / les services et traduites en codes HTTP par `app/api/errors.py`.

### 4.3 Cycle d'une requête

```mermaid
sequenceDiagram
    autonumber
    participant C as Client (Vue)
    participant N as Nginx
    participant R as Router
    participant S as Service
    participant RP as Repository
    participant DB as PostgreSQL

    C->>N: POST /api/transactions (Bearer JWT)
    N->>R: proxy (rate limit OK)
    R->>R: valide le schéma Pydantic, résout l'utilisateur
    R->>S: create_transactions(db, user, payload)
    S->>RP: vérifie l'accès aux comptes / catégories
    RP->>DB: SELECT ...
    S->>S: règles du domaine (postings, signes)
    S->>RP: ajoute transactions + postings (flush)
    S->>DB: COMMIT
    S-->>R: TransactionOut (Pydantic)
    R-->>C: 201 Created
```

### 4.4 Authentification

Access token JWT court (RS256, 15 min par défaut) + refresh token long (7 jours) stocké dans un cookie HttpOnly.
Chaque rafraîchissement **fait tourner** le refresh token (script Lua atomique dans Redis) ; la réutilisation d'un
jeton révoqué est détectée.

```mermaid
sequenceDiagram
    autonumber
    participant F as Frontend
    participant A as API /api/auth
    participant R as Redis

    F->>A: POST /login (email, mot de passe)
    A->>A: vérifie le hash Argon2
    A->>R: crée la session + refresh token
    A-->>F: access token (JSON) + refresh token (cookie HttpOnly)

    Note over F,A: Les appels API utilisent l'access token

    F->>A: POST /refresh (cookie)
    A->>R: rotation atomique (ancien révoqué, nouveau actif)
    A-->>F: nouvel access token + nouveau cookie

    F->>A: POST /logout
    A->>R: révoque la session
```

### 4.5 Tâches planifiées

| Heure (Europe/Paris) | Tâche                          | Rôle                                                                  |
|----------------------|--------------------------------|-----------------------------------------------------------------------|
| 00:10                | `recurrences.dispatch_due`     | Génère les transactions des récurrences arrivées à échéance          |
| 00:20                | `sharing.dispatch_period_sync` | Crée / synchronise les périodes mensuelles des groupes de partage     |

Chaque tâche « dispatch » répartit le travail en sous-tâches (`recurrences.generate`, `sharing.sync_periods`).

### 4.6 Architecture du frontend

```mermaid
flowchart LR
    V[views<br/><i>pages et composants d'écran</i>] --> ST[stores Pinia<br/><i>état et cache</i>]
    V --> CP[components<br/><i>inputs, calendar, charts, modal</i>]
    V --> CO[composables<br/><i>calendar, recurring</i>]
    ST --> API[api/*.ts<br/><i>clients Axios typés</i>]
    API --> AX[axios.ts<br/><i>JWT + refresh auto</i>]
    V --> I18N[i18n<br/><i>en-US / fr-FR</i>]
```

```
frontend/src/
├── api/            # Un client par ressource (account, transaction, sharing…) + instance Axios
├── stores/         # Stores Pinia (auth, user, account, transaction, analytics, sharing…)
├── router/         # Routes : home, auth, onboarding, dashboard (+ gardes de navigation)
├── views/
│   ├── public/     # Landing page et écrans d'authentification
│   ├── onboarding/ # Parcours de première connexion
│   └── dashboard/  # overview, accounts, recurring, shared, settings
├── components/     # Composants réutilisables (inputs, calendar, charts, modal, layout)
├── composables/    # Logique réutilisable (calendrier, récurrences)
├── i18n/locales/   # Traductions modulaires en-US / fr-FR (common, dashboard/…)
└── utils/          # Helpers (formatage, graphiques…)
```

**Navigation**

```mermaid
flowchart TD
    home["/ — Landing"] --> auth["/auth — login, signup,<br/>forgot / reset password"]
    auth --> onb["/onboarding — profil → compte"]
    onb --> dash["/dashboard"]
    auth -->|onboarding terminé| dash
    dash --> ov["overview"]
    ov --> cg["overview/category-groups/:id"]
    dash --> acc["accounts"]
    dash --> rec["recurring"]
    dash --> sh["shared"]
    sh --> shd["shared/sharing-groups-details/:id"]
    dash --> set["settings"]
```

---

## 5. Modèle de données

### 5.1 Comptabilité en partie double

Chaque transaction est décomposée en **postings** signés dont la somme vaut zéro. Un posting touche **soit** un
compte, **soit** une catégorie (contrainte `CHECK`). Le solde d'un compte est donc simplement `SUM(amount)` de ses
postings.

| Type        | Posting compte          | Posting catégorie / compte cible |
|-------------|-------------------------|----------------------------------|
| `expense`   | compte **−50**          | catégorie **+50**                |
| `income`    | compte **+100**         | catégorie **−100**               |
| `transfer`  | compte source **−30**   | compte destination **+30**       |

Le client envoie toujours un montant positif : le signe découle du type (`kind`).

### 5.2 Schéma simplifié

```mermaid
erDiagram
    USER ||--o| USER_PROFILE : a
    USER ||--o{ ACCOUNT_HOLDER : détient
    ACCOUNT ||--|{ ACCOUNT_HOLDER : "détenu par"
    USER ||--o{ TRANSACTION : crée
    TRANSACTION ||--|{ POSTING : "se décompose en"
    ACCOUNT ||--o{ POSTING : mouvemente
    CATEGORY ||--o{ POSTING : impute
    CATEGORY_GROUP ||--|{ CATEGORY : contient
    CATEGORY ||--o{ CATEGORY_TRANSLATION : "traduite en"
    CATEGORY_GROUP ||--o{ CATEGORY_GROUP_TRANSLATION : "traduit en"
    ICON ||--o{ CATEGORY : illustre
    RECURRING_TRANSACTION ||--|{ RECURRING_POSTING : modèle
    RECURRING_TRANSACTION ||--|{ RECURRING_REVISION : "révisions de montant"
    RECURRING_TRANSACTION ||--o{ TRANSACTION : génère
    SHARING_GROUP ||--|{ SHARING_MEMBER : réunit
    SHARING_GROUP ||--o{ SHARING_PERIOD : "découpé en"
    SHARING_GROUP ||--o{ SHARING_TERMS : "règles votées"
    SHARING_GROUP ||--o{ SHARING_CLOSURE : clôture
    SHARING_GROUP ||--o{ TRANSACTION : "dépenses partagées"
```

> Le détail des tables de partage (votes, parts, soldes figés, virements, allocations de revenu) est décrit dans
> [`docs/SHARING.md`](docs/SHARING.md#92-modèle-de-données-).

---

## 6. Démarrage rapide

### 6.1 Prérequis

- [Docker](https://docs.docker.com/get-docker/) et Docker Compose
- `make` (le `Makefile` est écrit pour un shell Windows `cmd`)
- OpenSSL (génération des clés JWT)
- Pour lancer les tests en local : Python 3.14 et un environnement virtuel `.venv`

### 6.2 Installation

```mermaid
flowchart LR
    A[1. Configurer .env] --> B[2. Générer les clés RS256]
    B --> C[3. make up]
    C --> D[4. make alembic-upgrade]
    D --> E[5. Seeder icônes + catégories]
    E --> F[6. http://localhost]
```

**1. Variables d'environnement**

```bash
cp .env.example .env
```

| Variable                                | Description                                                     |
|-----------------------------------------|-----------------------------------------------------------------|
| `POSTGRES_DB` / `POSTGRES_USER` / `POSTGRES_PASSWORD` | Identifiants de la base PostgreSQL                |
| `DATABASE_URL`                          | URL SQLAlchemy de la base principale                            |
| `TEST_DATABASE_URL`                     | URL de la base de tests (`budget_test`), utilisée depuis l'hôte |
| `REDIS_URL` / `CELERY_BROKER_URL`       | Redis (sessions) et broker Celery                               |
| `SECRET_KEY`                            | Clé secrète applicative                                         |
| `JWT_ALGORITHM`                         | `RS256`                                                         |
| `ACCESS_TOKEN_EXPIRE_MINUTES`           | Durée de vie de l'access token                                  |
| `REFRESH_TOKEN_EXPIRE_DAYS`             | Durée de vie du refresh token                                   |
| `REFRESH_COOKIE_SECURE`                 | `true` en HTTPS                                                  |
| `SMTP_*`, `MAIL_FROM*`                  | Envoi d'e-mails (Mailpit en développement)                      |
| `FRONTEND_URL`                          | URL utilisée dans les liens envoyés par e-mail                  |
| `CORS_ORIGINS`                          | Origines autorisées, séparées par des virgules                  |
| `DEBUG`                                 | Mode debug FastAPI / rechargement Uvicorn                       |

**2. Clés de signature JWT** (lues dans `certs/`)

```bash
mkdir -p certs
openssl genpkey -algorithm RSA -out certs/private.pem -pkeyopt rsa_keygen_bits:2048
openssl rsa -pubout -in certs/private.pem -out certs/public.pem
```

> [!CAUTION]
> Ne jamais versionner `.env` ni les fichiers de `certs/`.

**3. Lancer la stack**

```bash
make up
```

**4. Appliquer les migrations**

```bash
make alembic-upgrade
```

**5. Initialiser le catalogue** (icônes puis catégories système traduites)

```bash
docker compose exec api python -m app.seeds.seeder
```

**6. Accéder à l'application**

| URL                     | Service                                 |
|-------------------------|-----------------------------------------|
| http://localhost        | Application (frontend + API sous `/api`) |
| http://localhost:8025   | Mailpit (e-mails de réinitialisation…)  |

---

## 7. Commandes utiles

| Commande                                | Effet                                                       |
|-----------------------------------------|-------------------------------------------------------------|
| `make up`                               | Construit et démarre tous les services                      |
| `make up-api` / `make up-front`         | Reconstruit et démarre uniquement l'API / le frontend       |
| `make logs`                             | Suit les logs de tous les services                          |
| `make log-api` / `log-front` / `log-nginx` / `log-db` / `log-redis` | Logs d'un service             |
| `make db`                               | Ouvre un shell `psql` sur la base principale                |
| `make alembic-upgrade`                  | Applique toutes les migrations                              |
| `make alembic-downgrade`                | Annule la dernière migration                                |
| `make alembic-revision name="..."`      | Génère une migration (autogenerate)                         |
| `make test-db`                          | Crée la base de tests `budget_test`                         |
| `make test args="..."`                  | Lance pytest depuis `.venv`                                 |
| `make perf-db` / `make perf args="..."` | Crée la base `budget_perf` / lance les scénarios de perf    |
| `make worker-dispatch`                  | Déclenche manuellement la génération des récurrences dues   |
| `make worker-call task="..."`           | Déclenche manuellement une tâche Celery                     |

---

## 8. Tests et performances

### 8.1 Tests

```bash
make test-db     # une seule fois
make test        # ou : .venv/Scripts/python -m pytest -q
```

| Dossier              | Contenu                                                                                             |
|----------------------|-----------------------------------------------------------------------------------------------------|
| `tests/unit/`        | Règles du domaine (partie double, récurrences, révisions, périodes, analytics, partage…) et architecture |
| `tests/integration/` | Services et repositories sur une vraie base PostgreSQL : accès, transactions, analytics, partage, contrat JSON de l'API |
| `tests/api/`         | Gestionnaires d'erreurs HTTP, paramètre de locale                                                   |

Le test `tests/unit/test_architecture.py` garantit le respect des couches (imports autorisés, `commit` réservé aux
services) et `tests/integration/test_api_responses.py` fige le contrat JSON des réponses.

### 8.2 Performances

`scripts/perf.py` mesure les requêtes critiques sur un jeu de données volumineux (500 000 transactions générées au
premier lancement, exécution dans une transaction annulée).

```bash
make perf-db
make perf args="dashboard -v"   # scénarios : accounts, list, search, search3, dashboard, group, create
```

---

## 9. État du projet

```mermaid
flowchart LR
    subgraph done[Disponible]
        a1[Auth et sessions]
        a2[Onboarding]
        a3[Comptes et comptes joints]
        a4[Transactions en partie double]
        a5[Recherche avancée]
        a6[Récurrences et révisions]
        a7[Tableau de bord et analyse par groupe]
        a8[Groupes de partage, clôtures, virements]
    end
    subgraph wip[En cours]
        b1[Traduction en / fr de toute l'interface]
        b2[Analyses budgétaires enrichies<br/>Overview, Accounts, Sharing]
        b3[Pipeline CI/CD]
        b4[Corrections et stabilisation]
    end
    subgraph next[À venir]
        c1[Récurrences partagées]
        c2[Archivage des comptes côté interface]
        c3[Archivage / anonymisation des groupes]
        c4[Gestion multi-devises]
    end
    done --> wip --> next
```

| Chantier                                   | Statut      |
|--------------------------------------------|-------------|
| Traduction en-US / fr-FR de l'interface    | 🚧 En cours |
| Analyses budgétaires plus poussées et plus ergonomiques (Overview, Accounts, Sharing) | 🚧 En cours |
| Intégration d'un pipeline CI/CD            | 🚧 En cours |
| Recherche et correction de bugs            | 🚧 En cours |
| Récurrences dans les groupes de partage    | 📋 Prévu    |
| Archivage des comptes dans l'interface     | 📋 Prévu    |
| Archivage et anonymisation des groupes     | 📋 Prévu    |
| Multi-devises                              | 📋 Prévu    |

---

## 10. Documentation complémentaire

| Document                                   | Contenu                                                                                                  |
|--------------------------------------------|----------------------------------------------------------------------------------------------------------|
| [`docs/SHARING.md`](docs/SHARING.md)       | Fonctionnement complet du partage : notions, périodes, règles de répartition, soldes, clôtures, virements, départs, API, modèle de données, décisions et reste à faire |

**Arborescence du dépôt**

```
.
├── app/                # Backend FastAPI (voir §4.2)
├── migrations/         # Migrations Alembic
├── tests/              # unit / integration / api
├── scripts/            # perf.py, icons.py
├── frontend/           # Application Vue 3 (voir §4.6)
├── nginx/              # Configuration du reverse proxy
├── docs/               # Documentation technique
├── certs/              # Clés JWT (non versionnées)
├── docker-compose.yml
├── Dockerfile          # Image de l'API / worker / beat
├── Makefile
└── .env.example
```

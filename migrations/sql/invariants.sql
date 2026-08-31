-- ============================================================================
-- INVARIANTS QUE `alembic revision --autogenerate` NE PRODUIRA PAS
-- ============================================================================
-- Alembic autogénère les tables, les colonnes, les CheckConstraint, les
-- UniqueConstraint et les Index — y compris les index partiels déclarés avec
-- `postgresql_where`, qui couvrent déjà l'essentiel des règles du schéma.
--
-- Trois familles d'objets échappent à l'autogénération et doivent être ajoutées
-- à la main dans la migration, en collant les blocs ci-dessous dans `upgrade()`
-- via `op.execute(...)` :
--
--   1. les triggers (aucune notion de trigger dans Alembic) ;
--   2. les contraintes EXCLUDE (rendues à la création de table, mais pas
--      détectées dans un diff ultérieur) ;
--   3. les extensions PostgreSQL requises par ces contraintes.
--
-- Chaque bloc est idempotent (CREATE OR REPLACE / DROP IF EXISTS) : il peut être
-- rejoué sans dommage.
-- ============================================================================


-- ----------------------------------------------------------------------------
-- 0. EXTENSION REQUISE
-- ----------------------------------------------------------------------------
-- `btree_gist` permet de combiner un opérateur d'égalité sur un entier
-- (account_id) et un opérateur de chevauchement sur une plage (daterange) dans
-- une même contrainte EXCLUDE. Sans elle, les blocs de la section 1 échouent.
CREATE EXTENSION IF NOT EXISTS btree_gist;


-- ----------------------------------------------------------------------------
-- 1. NON-CHEVAUCHEMENT DES PÉRIODES DE VALIDITÉ
-- ----------------------------------------------------------------------------
-- Les index uniques partiels déclarés dans les modèles garantissent qu'il n'y a
-- qu'UNE ligne courante (`valid_to IS NULL`). Ils ne garantissent pas que deux
-- périodes CLOSES ne se chevauchent pas — or deux taux valables du 01/02 au
-- 01/08 et du 01/05 au 01/11 rendent indéterminé le taux applicable en juin,
-- et l'erreur ne se voit qu'au moment où un intérêt calculé est faux.
--
-- `daterange(a, b, '[)')` : borne basse incluse, borne haute exclue. C'est la
-- convention retenue partout dans le schéma — une période qui se termine le
-- 01/08 s'arrête à la fin du 31/07, et la suivante démarre le 01/08 sans
-- recouvrement d'une journée.

ALTER TABLE account_interest_rates
    DROP CONSTRAINT IF EXISTS ex_account_interest_rates_no_overlap;
ALTER TABLE account_interest_rates
    ADD CONSTRAINT ex_account_interest_rates_no_overlap
    EXCLUDE USING gist (
        account_id WITH =,
        purpose WITH =,
        COALESCE(tranche_id, 0) WITH =,
        COALESCE(tier_min_amount, 0) WITH =,
        daterange(valid_from, valid_to, '[)') WITH &&
    );
-- `tier_min_amount` fait partie de la clé : un compte à terme progressif porte
-- légitimement plusieurs taux simultanés, un par palier de montant.

ALTER TABLE account_overdrafts
    DROP CONSTRAINT IF EXISTS ex_account_overdrafts_no_overlap;
ALTER TABLE account_overdrafts
    ADD CONSTRAINT ex_account_overdrafts_no_overlap
    EXCLUDE USING gist (
        account_id WITH =,
        daterange(valid_from, valid_to, '[)') WITH &&
    );

ALTER TABLE card_limits
    DROP CONSTRAINT IF EXISTS ex_card_limits_no_overlap;
ALTER TABLE card_limits
    ADD CONSTRAINT ex_card_limits_no_overlap
    EXCLUDE USING gist (
        card_id WITH =,
        kind WITH =,
        window_type WITH =,
        daterange(valid_from, valid_to, '[)') WITH &&
    );

ALTER TABLE account_holders
    DROP CONSTRAINT IF EXISTS ex_account_holders_no_overlap;
ALTER TABLE account_holders
    ADD CONSTRAINT ex_account_holders_no_overlap
    EXCLUDE USING gist (
        account_id WITH =,
        user_id WITH =,
        daterange(added_on, removed_on, '[)') WITH &&
    );


-- ----------------------------------------------------------------------------
-- 2. INVARIANT DE PARTIE DOUBLE : LA SOMME DES JAMBES VAUT ZÉRO
-- ----------------------------------------------------------------------------
-- L'invariant central du modèle (cf. en-tête de app/models/transaction.py). Il
-- est vérifié en base et non seulement dans le service, pour trois raisons :
-- un import direct, un bug de repository et une future connexion à un
-- agrégateur peuvent tous produire une transaction déséquilibrée, et une fois
-- écrite elle fausse silencieusement tous les soldes dérivés en aval.
--
-- Le trigger est DÉFÉRÉ (`DEFERRABLE INITIALLY DEFERRED`) : c'est indispensable.
-- Une transaction s'écrit jambe par jambe, et la somme n'est équilibrée qu'à la
-- dernière. Un trigger immédiat rejetterait la première insertion.
--
-- Le même passage recalcule `transactions.gross_amount` : la valeur devient une
-- projection garantie par la base, jamais une saisie à maintenir à la main.

CREATE OR REPLACE FUNCTION assert_transaction_balanced() RETURNS TRIGGER AS $$
DECLARE
    v_transaction_id BIGINT;
    v_sum NUMERIC(18, 4);
    v_debit NUMERIC(18, 4);
    v_leg_count INT;
BEGIN
    v_transaction_id := COALESCE(NEW.transaction_id, OLD.transaction_id);

    SELECT COALESCE(SUM(amount), 0),
           COALESCE(SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END), 0),
           COUNT(*)
      INTO v_sum, v_debit, v_leg_count
      FROM postings
     WHERE transaction_id = v_transaction_id;

    -- Une transaction dont toutes les jambes ont été supprimées est en cours de
    -- suppression : ne rien vérifier, la contrainte CASCADE fera le reste.
    IF v_leg_count = 0 THEN
        RETURN NULL;
    END IF;

    -- Au moins deux jambes : une écriture seule ne peut pas être équilibrée, et
    -- une transaction à une jambe signale toujours une saisie incomplète.
    IF v_leg_count < 2 THEN
        RAISE EXCEPTION
            'Transaction % : % jambe(s) seulement. Une écriture en partie double en exige au moins deux.',
            v_transaction_id, v_leg_count;
    END IF;

    -- Tolérance de 0.0001 : la borne exacte de Numeric(18, 4). Comparer à zéro
    -- strictement rejetterait une conversion de devise arrondie à la dernière
    -- décimale.
    IF ABS(v_sum) > 0.0001 THEN
        RAISE EXCEPTION
            'Transaction % déséquilibrée : la somme des jambes vaut % au lieu de 0.',
            v_transaction_id, v_sum;
    END IF;

    UPDATE transactions
       SET gross_amount = v_debit
     WHERE id = v_transaction_id
       AND gross_amount <> v_debit;

    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_postings_balanced ON postings;
CREATE CONSTRAINT TRIGGER trg_postings_balanced
    AFTER INSERT OR UPDATE OR DELETE ON postings
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW
    EXECUTE FUNCTION assert_transaction_balanced();


-- ----------------------------------------------------------------------------
-- 3. ÉTANCHÉITÉ ENTRE UTILISATEURS
-- ----------------------------------------------------------------------------
-- Règle : une jambe ne peut viser une catégorie privée que si son propriétaire
-- est titulaire (ou mandataire) d'un compte visé par la même transaction.
--
-- Non exprimable en CheckConstraint : la vérification traverse postings ->
-- categories et postings -> accounts -> account_holders. Le service reste la
-- première ligne de défense ; ce trigger garantit qu'un import direct ou un bug
-- de repository ne peut pas faire fuir le libellé personnel d'un tiers dans les
-- statistiques d'un autre utilisateur.
--
-- Déféré pour la même raison que le précédent : les jambes de compte et de
-- catégorie s'écrivent dans un ordre quelconque.

CREATE OR REPLACE FUNCTION assert_posting_category_is_permitted() RETURNS TRIGGER AS $$
DECLARE
    v_category_owner_id BIGINT;
BEGIN
    IF NEW.category_id IS NULL THEN
        RETURN NULL;
    END IF;

    SELECT owner_id INTO v_category_owner_id FROM categories WHERE id = NEW.category_id;

    -- Catégorie système (owner_id NULL) : accessible à tous, rien à vérifier.
    IF v_category_owner_id IS NULL THEN
        RETURN NULL;
    END IF;

    IF NOT EXISTS (
        SELECT 1
          FROM postings p
          JOIN account_holders ah ON ah.account_id = p.account_id
         WHERE p.transaction_id = NEW.transaction_id
           AND p.account_id IS NOT NULL
           AND ah.user_id = v_category_owner_id
           AND ah.removed_on IS NULL
    ) THEN
        RAISE EXCEPTION
            'Écriture % : la catégorie % appartient à l''utilisateur %, qui n''est titulaire d''aucun compte de la transaction %.',
            NEW.id, NEW.category_id, v_category_owner_id, NEW.transaction_id;
    END IF;

    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_postings_category_permitted ON postings;
CREATE CONSTRAINT TRIGGER trg_postings_category_permitted
    AFTER INSERT OR UPDATE OF category_id ON postings
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW
    EXECUTE FUNCTION assert_posting_category_is_permitted();


-- ----------------------------------------------------------------------------
-- 4. COHÉRENCE DE DEVISE ENTRE UNE JAMBE ET SA CIBLE
-- ----------------------------------------------------------------------------
-- `Posting.amount` est libellé dans la devise de la cible : un compte tenu en
-- euros ne peut pas recevoir une jambe en dollars. Le montant d'origine et son
-- taux sont là pour ça (`original_amount`, `original_currency`).
--
-- Sans ce contrôle, un compte agrège des montants de devises différentes et son
-- solde devient un nombre sans signification — panne silencieuse et
-- irrattrapable a posteriori.

CREATE OR REPLACE FUNCTION assert_posting_currency_matches_target() RETURNS TRIGGER AS $$
DECLARE
    v_target_currency CHAR(3);
BEGIN
    IF NEW.account_id IS NOT NULL THEN
        SELECT currency INTO v_target_currency FROM accounts WHERE id = NEW.account_id;
    ELSIF NEW.holding_id IS NOT NULL THEN
        SELECT currency INTO v_target_currency FROM holdings WHERE id = NEW.holding_id;
    ELSE
        -- Une catégorie n'a pas de devise propre : elle accepte la devise de la
        -- transaction, quelle qu'elle soit.
        RETURN NULL;
    END IF;

    IF v_target_currency IS NOT NULL AND NEW.currency <> v_target_currency THEN
        RAISE EXCEPTION
            'Écriture % libellée en % alors que sa cible est tenue en %. Utiliser original_amount/original_currency.',
            NEW.id, NEW.currency, v_target_currency;
    END IF;

    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_postings_currency_matches_target ON postings;
CREATE CONSTRAINT TRIGGER trg_postings_currency_matches_target
    AFTER INSERT OR UPDATE OF account_id, holding_id, currency ON postings
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW
    EXECUTE FUNCTION assert_posting_currency_matches_target();


-- ----------------------------------------------------------------------------
-- 5. SOMME DES PARTS D'INDIVISION
-- ----------------------------------------------------------------------------
-- Sur un compte indivis, la somme des parts actives doit valoir 1. Règle
-- inter-lignes, donc hors de portée d'une CheckConstraint.
--
-- Ne concerne QUE `joint_indivision` : sur un compte joint la solidarité est
-- totale et non proportionnelle (cf. HolderRole), et une part y est d'ailleurs
-- interdite par ck_account_holder_share_only_indivision.

CREATE OR REPLACE FUNCTION assert_indivision_shares_sum_to_one() RETURNS TRIGGER AS $$
DECLARE
    v_account_id BIGINT;
    v_sum NUMERIC(6, 5);
    v_count INT;
BEGIN
    v_account_id := COALESCE(NEW.account_id, OLD.account_id);

    SELECT COALESCE(SUM(ownership_share), 0), COUNT(*)
      INTO v_sum, v_count
      FROM account_holders
     WHERE account_id = v_account_id
       AND role = 'joint_indivision'
       AND removed_on IS NULL;

    IF v_count = 0 THEN
        RETURN NULL;
    END IF;

    IF ABS(v_sum - 1) > 0.00001 THEN
        RAISE EXCEPTION
            'Compte % : les parts d''indivision actives totalisent % au lieu de 1.',
            v_account_id, v_sum;
    END IF;

    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_account_holders_shares_sum ON account_holders;
CREATE CONSTRAINT TRIGGER trg_account_holders_shares_sum
    AFTER INSERT OR UPDATE OR DELETE ON account_holders
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW
    EXECUTE FUNCTION assert_indivision_shares_sum_to_one();


-- ============================================================================
-- SUPPRESSION (à coller dans `downgrade()`)
-- ============================================================================
-- DROP TRIGGER IF EXISTS trg_account_holders_shares_sum ON account_holders;
-- DROP FUNCTION IF EXISTS assert_indivision_shares_sum_to_one();
-- DROP TRIGGER IF EXISTS trg_postings_currency_matches_target ON postings;
-- DROP FUNCTION IF EXISTS assert_posting_currency_matches_target();
-- DROP TRIGGER IF EXISTS trg_postings_category_permitted ON postings;
-- DROP FUNCTION IF EXISTS assert_posting_category_is_permitted();
-- DROP TRIGGER IF EXISTS trg_postings_balanced ON postings;
-- DROP FUNCTION IF EXISTS assert_transaction_balanced();
-- ALTER TABLE account_holders DROP CONSTRAINT IF EXISTS ex_account_holders_no_overlap;
-- ALTER TABLE card_limits DROP CONSTRAINT IF EXISTS ex_card_limits_no_overlap;
-- ALTER TABLE account_overdrafts DROP CONSTRAINT IF EXISTS ex_account_overdrafts_no_overlap;
-- ALTER TABLE account_interest_rates DROP CONSTRAINT IF EXISTS ex_account_interest_rates_no_overlap;

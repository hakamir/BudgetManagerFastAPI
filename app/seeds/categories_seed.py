# seeds/categories_seed.py
from sqlalchemy.orm import Session

from app.models.category import Category, CategoryGroup, CategoryGroupTranslation, CategoryTranslation, CategorySource, CategoryType
from app.models.icon import Icon

# (type, group_icon, {locale: name}, [(category_icon, {locale: name})])
# Icons are Lucide keys from app.seeds.icons_seed.ICONS, resolved to icon ids at
# seed time. A key missing from the catalogue raises rather than silently
# leaving icon_id NULL.
GROUPS: list[tuple[CategoryType, str | None, dict[str, str], list[tuple[str | None, dict[str, str]]]]] = [
    (CategoryType.EXPENSE, "utensils", {"en-US-US": "Food", "fr-FR": "Alimentation"}, [
        ("shopping-cart", {"en-US-US": "Supermarket", "fr-FR": "Supermarché"}),
        ("store", {"en-US-US": "Small retailer", "fr-FR": "Petit commerçant"}),
        ("sandwich", {"en-US-US": "Snacks / meals at work", "fr-FR": "Snacks / repas au travail"}),
        ("ellipsis", {"en-US-US": "Food, miscellaneous", "fr-FR": "Alimentation, divers"}),
    ]),
    (CategoryType.EXPENSE, "sun", {"en-US": "Daily Life", "fr-FR": "Vie quotidienne"}, [
        ("coffee", {"en-US": "Coffee / games / tobacco", "fr-FR": "Café / jeux / tabac"}),
        ("shirt", {"en-US": "Clothing", "fr-FR": "Habillement"}),
        ("banknote", {"en-US": "Cash withdrawal", "fr-FR": "Retrait d'argent"}),
        ("scissors", {"en-US": "Personal care / hairdresser / cosmetics", "fr-FR": "Soin du corps / coiffeur / cosmétique"}),
        ("shopping-bag", {"en-US": "Shopping", "fr-FR": "Shopping"}),
        ("car-taxi-front", {"en-US": "Transport / taxi / rental", "fr-FR": "Transport / taxi / location"}),
        ("ellipsis", {"en-US": "Daily life, miscellaneous", "fr-FR": "Vie quotidienne, divers"}),
    ]),
    (CategoryType.EXPENSE, "graduation-cap", {"en-US": "Children & Education", "fr-FR": "Enfants & scolarité"}, [
        ("palette", {"en-US": "Extracurricular activities", "fr-FR": "Activités extra-scolaires"}),
        ("piggy-bank", {"en-US": "Pocket money", "fr-FR": "Argent de poche"}),
        ("backpack", {"en-US": "School fees and supplies", "fr-FR": "Frais de scolarité et accessoires"}),
        ("baby", {"en-US": "Childcare / canteen", "fr-FR": "Garde / cantine"}),
        ("shirt", {"en-US": "Clothing / equipment", "fr-FR": "Habillement / équipement"}),
        ("toy-brick", {"en-US": "Toys and entertainment", "fr-FR": "Jeux et divertissement"}),
        ("building", {"en-US": "Student housing", "fr-FR": "Logement étudiant"}),
        ("hand-coins", {"en-US": "Alimony paid", "fr-FR": "Pension alimentaire versée"}),
        ("landmark", {"en-US": "Student loan", "fr-FR": "Prêt étudiant"}),
        ("ellipsis", {"en-US": "Children / education, miscellaneous", "fr-FR": "Enfants & scolarité, divers"}),
    ]),
    (CategoryType.EXPENSE, "heart-pulse", {"en-US": "Health", "fr-FR": "Santé"}, [
        ("stethoscope", {"en-US": "Doctor", "fr-FR": "Médecin"}),
        ("shield-check", {"en-US": "Insurance / mutual contributions", "fr-FR": "Cotisations assurances / mutuelles"}),
        ("glasses", {"en-US": "Glasses / devices", "fr-FR": "Lunettes / appareillages"}),
        ("leaf", {"en-US": "Alternative medicine", "fr-FR": "Médecine douce"}),
        ("pill", {"en-US": "Pharmacy", "fr-FR": "Pharmacie"}),
        ("hospital", {"en-US": "Medical services / hospitalization", "fr-FR": "Prestations médicales / hospitalisation"}),
        ("ellipsis", {"en-US": "Health, miscellaneous", "fr-FR": "Santé, divers"}),
    ]),
    (CategoryType.EXPENSE, "house", {"en-US": "Housing / Home", "fr-FR": "Logement / maison"}, [
        ("shield-check", {"en-US": "Insurance", "fr-FR": "Assurance"}),
        ("zap", {"en-US": "Energy / water", "fr-FR": "Energie / eau"}),
        ("sofa", {"en-US": "Equipment / furniture", "fr-FR": "Equipement / ameublement"}),
        ("trees", {"en-US": "Outdoor and garden", "fr-FR": "Extérieur et jardin"}),
        ("key", {"en-US": "Rent / utilities", "fr-FR": "Loyer / charges"}),
        ("landmark", {"en-US": "Mortgage", "fr-FR": "Crédit immobilier"}),
        ("hammer", {"en-US": "Renovations", "fr-FR": "Travaux"}),
        ("ellipsis", {"en-US": "Housing, miscellaneous", "fr-FR": "Logement / maison, divers"}),
    ]),
    (CategoryType.EXPENSE, "car", {"en-US": "Vehicle", "fr-FR": "Véhicule"}, [
        ("handshake", {"en-US": "Purchase / loan / leasing", "fr-FR": "Achat / crédit / leasing"}),
        ("shield-check", {"en-US": "Insurance", "fr-FR": "Assurance"}),
        ("fuel", {"en-US": "Fuel", "fr-FR": "Carburant"}),
        ("wrench", {"en-US": "Maintenance", "fr-FR": "Entretien"}),
        ("circle-parking", {"en-US": "Parking / tolls", "fr-FR": "Parking / péage"}),
        ("ellipsis", {"en-US": "Vehicle, miscellaneous", "fr-FR": "Véhicule, divers"}),
    ]),
    (CategoryType.EXPENSE, "monitor", {"en-US": "Digital", "fr-FR": "Numérique"}, [
        ("laptop", {"en-US": "High-tech purchase", "fr-FR": "Achats high tech"}),
        ("wifi", {"en-US": "Internet (or triple play)", "fr-FR": "Internet (ou triple play)"}),
        ("phone", {"en-US": "Landline phone", "fr-FR": "Téléphonie fixe"}),
        ("smartphone", {"en-US": "Mobile phone", "fr-FR": "Téléphonie mobile"}),
        ("tv", {"en-US": "TV subscription", "fr-FR": "Abonnements TV"}),
        ("ellipsis", {"en-US": "Digital, miscellaneous", "fr-FR": "Numérique, divers"}),
    ]),
    (CategoryType.EXPENSE, "party-popper", {"en-US": "Leisure", "fr-FR": "Loisirs"}, [
        ("theater", {"en-US": "Culture", "fr-FR": "Culture"}),
        ("palette", {"en-US": "Hobby", "fr-FR": "Passion"}),
        ("utensils-crossed", {"en-US": "Outings / restaurant", "fr-FR": "Sorties / restaurant"}),
        ("dumbbell", {"en-US": "Sports", "fr-FR": "Sport"}),
        ("ellipsis", {"en-US": "Leisure, miscellaneous", "fr-FR": "Loisirs, divers"}),
    ]),
    (CategoryType.EXPENSE, "tree-palm", {"en-US": "Holidays / Weekend", "fr-FR": "Vacances / weekend"}, [
        ("plane", {"en-US": "Transport", "fr-FR": "Transport"}),
        ("bed-double", {"en-US": "Accommodation / catering", "fr-FR": "Hébergement / restauration"}),
        ("ticket", {"en-US": "Activity", "fr-FR": "Activité"}),
        ("ellipsis", {"en-US": "Holidays / weekend, miscellaneous", "fr-FR": "Vacances / weekend, divers"}),
    ]),
    (CategoryType.EXPENSE, "paw-print", {"en-US": "Pets", "fr-FR": "Animaux"}, [
        ("bone", {"en-US": "Food", "fr-FR": "Alimentation"}),
        ("stethoscope", {"en-US": "Veterinary", "fr-FR": "Vétérinaire"}),
        ("ellipsis", {"en-US": "Pets, miscellaneous", "fr-FR": "Animaux, divers"}),
    ]),
    (CategoryType.EXPENSE, "landmark", {"en-US": "Taxes", "fr-FR": "Impots / taxes"}, [
        ("gem", {"en-US": "Wealth tax", "fr-FR": "Impôt sur la fortune"}),
        ("receipt-euro", {"en-US": "Income tax", "fr-FR": "Impôt sur le revenu"}),
        ("house", {"en-US": "Property and housing taxes", "fr-FR": "Taxe foncière et habitation"}),
        ("ellipsis", {"en-US": "Taxes, miscellaneous", "fr-FR": "Impots / taxes, divers"}),
    ]),
    (CategoryType.EXPENSE, "circle-ellipsis", {"en-US": "Other Expenses", "fr-FR": "Autres dépenses"}, [
        ("shield", {"en-US": "Insurance / provident / dependency", "fr-FR": "Assurances / prévoyance / dépendance"}),
        ("gift", {"en-US": "Gifts", "fr-FR": "Cadeaux"}),
        ("credit-card", {"en-US": "Credit card / consumer loans", "fr-FR": "Cartes crédit / crédits conso"}),
        ("heart-handshake", {"en-US": "Charitable donations", "fr-FR": "Dons caritatifs"}),
        ("landmark", {"en-US": "Bank fees", "fr-FR": "Frais bancaires"}),
        ("briefcase", {"en-US": "Professional expenses", "fr-FR": "Frais professionnels"}),
        ("hand-helping", {"en-US": "Home services / domestic help", "fr-FR": "Service à domicile / employé de maison"}),
        ("ellipsis", {"en-US": "Other expenses, miscellaneous", "fr-FR": "Autres dépenses, divers"}),
    ]),
    (CategoryType.EXPENSE, "piggy-bank", {"en-US": "Savings", "fr-FR": "Epargne"}, [
        ("lock", {"en-US": "Life insurance / locked savings", "fr-FR": "Assurance vie / épargne bloquée"}),
        ("trending-up", {"en-US": "Stocks / shares", "fr-FR": "Bourse / titres"}),
        ("wallet", {"en-US": "Available savings", "fr-FR": "Epargne disponible"}),
        ("building-2", {"en-US": "Employee savings", "fr-FR": "Epargne salariale"}),
        ("ellipsis", {"en-US": "Savings, miscellaneous", "fr-FR": "Epargne, divers"}),
    ]),
    (CategoryType.EXPENSE, "circle-slash", {"en-US": "Out of Budget", "fr-FR": "Hors budget"}, [
        ("arrow-right-left", {"en-US": "Internal transfers", "fr-FR": "Virements internes"}),
        ("receipt", {"en-US": "Expense report", "fr-FR": "Notes de frais"}),
        ("ellipsis", {"en-US": "Out of budget, miscellaneous", "fr-FR": "Hors budget, divers"}),
    ]),
    (CategoryType.INCOME, "briefcase", {"en-US": "Professional income", "fr-FR": "Revenus professionnels"}, [
        ("receipt", {"en-US": "Professional expenses", "fr-FR": "Frais professionnels"}),
        ("banknote", {"en-US": "Salary / bonus", "fr-FR": "Salaire / prime"}),
        ("armchair", {"en-US": "Pensions", "fr-FR": "Retraites"}),
        ("hand-coins", {"en-US": "Replacement / supplementary income", "fr-FR": "Revenus remplacement, complémentaire"}),
        ("ellipsis", {"en-US": "Miscellaneous professional income", "fr-FR": "Revenus professionnels, divers"}),
    ]),
    (CategoryType.INCOME, "users-round", {"en-US": "Family", "fr-FR": "Famille"}, [
        ("hand-coins", {"en-US": "Allowances", "fr-FR": "Allocations"}),
        ("gift", {"en-US": "Donations / gifts", "fr-FR": "Dons / cadeaux"}),
        ("heart-handshake", {"en-US": "Alimony received", "fr-FR": "Pension alimentaire reçue"}),
        ("ellipsis", {"en-US": "Miscellaneous family income", "fr-FR": "Famille, divers"}),
    ]),
    (CategoryType.INCOME, "chart-line", {"en-US": "Investment income", "fr-FR": "Revenus de placement"}, [
        ("handshake", {"en-US": "Asset disposal", "fr-FR": "Cession d'actifs"}),
        ("percent", {"en-US": "Interests", "fr-FR": "Intérêts"}),
        ("building", {"en-US": "Rental income", "fr-FR": "Revenu foncier"}),
        ("ellipsis", {"en-US": "Miscellaneous investment income", "fr-FR": "Revenus de placement, divers"}),
    ]),
    (CategoryType.INCOME, "circle-plus", {"en-US": "Other income", "fr-FR": "Autres revenus"}, [
        ("sparkles", {"en-US": "Exceptional income", "fr-FR": "Revenus exceptionnels"}),
        ("lock-open", {"en-US": "Credit release", "fr-FR": "Déblocage crédit"}),
        ("tag", {"en-US": "Sales", "fr-FR": "Ventes"}),
        ("heart-pulse", {"en-US": "Health reimbursements", "fr-FR": "Remboursements santé"}),
        ("ellipsis", {"en-US": "Miscellaneous other income", "fr-FR": "Autres revenus, divers"}),
    ]),
    (CategoryType.INCOME, "piggy-bank", {"en-US": "Savings", "fr-FR": "Epargne"}, [
        ("lock", {"en-US": "Life insurance / locked savings", "fr-FR": "Assurance vie / épargne bloquée"}),
        ("trending-up", {"en-US": "Stocks / securities", "fr-FR": "Bourse / titres"}),
        ("wallet", {"en-US": "Available savings", "fr-FR": "Epargne disponible"}),
        ("building-2", {"en-US": "Employee savings", "fr-FR": "Epargne salariale"}),
        ("ellipsis", {"en-US": "Miscellaneous savings", "fr-FR": "Epargne, divers"}),
    ]),
    (CategoryType.INCOME, "circle-slash", {"en-US": "Out of budget", "fr-FR": "Hors budget"}, [
        ("arrow-right-left", {"en-US": "Internal transfers", "fr-FR": "Virements internes"}),
        ("receipt", {"en-US": "Expense reports", "fr-FR": "Notes de frais"}),
        ("ellipsis", {"en-US": "Miscellaneous out-of-budget", "fr-FR": "Hors budget, divers"}),
    ]),
]


def referenced_icons() -> set[str]:
    """Every Lucide key GROUPS points at, groups and categories alike."""

    keys: set[str] = set()

    for _, group_icon, _, categories in GROUPS:
        if group_icon:
            keys.add(group_icon)

        keys.update(icon for icon, _ in categories if icon)

    return keys


def _resolve_icon_ids(db: Session) -> dict[str, int]:
    icon_ids: dict[str, int] = dict(db.query(Icon.src, Icon.id).all())

    missing = referenced_icons() - icon_ids.keys()
    if missing:
        raise RuntimeError(
            f"Icons referenced by GROUPS but absent from the database: {sorted(missing)}. "
            f"Add them to app.seeds.icons_seed.ICONS and re-run the seeder."
        )

    return icon_ids


def backfill_icons(db: Session) -> None:
    """
    Attach icons to system groups and categories that predate the catalogue.

    seed_categories() is skip-if-present, so rows seeded before icons existed
    keep icon_id NULL forever. Rows are matched on their English translation,
    which is unique per (type, group name) and per (group, category name).

    Only NULL icon_id values are touched, so this never overwrites a choice
    made elsewhere and is safe to re-run.
    """

    icon_ids = _resolve_icon_ids(db)

    groups_updated = 0
    categories_updated = 0
    unmatched: list[str] = []

    for group_type, group_icon, group_names, categories in GROUPS:

        group = (
            db.query(CategoryGroup)
            .join(CategoryGroupTranslation)
            .filter(
                CategoryGroup.source == CategorySource.SYSTEM,
                CategoryGroup.type == group_type,
                CategoryGroupTranslation.locale == "en-US",
                CategoryGroupTranslation.name == group_names["en-US"],
            )
            .one_or_none()
        )

        if group is None:
            unmatched.append(f"group {group_type.value}/{group_names['en-US']}")
            continue

        if group_icon and group.icon_id is None:
            group.icon_id = icon_ids[group_icon]
            groups_updated += 1

        for category_icon, category_names in categories:

            category = (
                db.query(Category)
                .join(CategoryTranslation)
                .filter(
                    Category.group_id == group.id,
                    CategoryTranslation.locale == "en-US",
                    CategoryTranslation.name == category_names["en-US"],
                )
                .one_or_none()
            )

            if category is None:
                unmatched.append(f"category {group_names['en-US']}/{category_names['en-US']}")
                continue

            if category_icon and category.icon_id is None:
                category.icon_id = icon_ids[category_icon]
                categories_updated += 1

    db.commit()

    print(f"Backfilled {groups_updated} group icons and {categories_updated} category icons.")

    if unmatched:
        print(f"{len(unmatched)} row(s) in GROUPS had no match in the database:")
        for label in unmatched:
            print(f"  - {label}")


def seed_categories(db: Session) -> None:
    """
    Seed default system categories.
    """

    existing = (
        db.query(CategoryGroup)
        .filter(CategoryGroup.source == CategorySource.SYSTEM)
        .first()
    )

    if existing:
        print("System categories already seeded, skipping.")
        return

    icon_ids = _resolve_icon_ids(db)

    group_count = 0
    category_count = 0

    for group_type, group_icon, group_names, categories in GROUPS:

        group = CategoryGroup(
            type=group_type,
            source=CategorySource.SYSTEM,
            owner_id=None,
            icon_id=icon_ids[group_icon] if group_icon else None,
        )

        db.add(group)
        db.flush()

        group_count += 1

        for locale, name in group_names.items():
            db.add(
                CategoryGroupTranslation(
                    group_id=group.id,
                    locale=locale,
                    name=name,
                )
            )

        for category_icon, category_names in categories:

            category = Category(
                group_id=group.id,
                source=CategorySource.SYSTEM,
                owner_id=None,
                icon_id=icon_ids[category_icon] if category_icon else None,
            )

            db.add(category)
            db.flush()

            category_count += 1

            for locale, name in category_names.items():
                db.add(
                    CategoryTranslation(
                        category_id=category.id,
                        locale=locale,
                        name=name,
                    )
                )

    db.commit()

    print(
        f"Seeded {group_count} category groups "
        f"and {category_count} categories."
    )

# seeds/categories_seed.py
from sqlalchemy.orm import Session

from app.models.category import Category, CategoryGroup, CategoryGroupTranslation, CategoryTranslation, CategorySource, CategoryType
from app.models.icon import Icon

# (type, group_icon, {locale: name}, [(category_icon, {locale: name})])
# Icons are Lucide keys from app.seeds.icons_seed.ICONS, resolved to icon ids at
# seed time. A key missing from the catalogue raises rather than silently
# leaving icon_id NULL.
GROUPS: list[tuple[CategoryType, str | None, dict[str, str], list[tuple[str | None, dict[str, str]]]]] = [
    (CategoryType.EXPENSE, "utensils", {"en": "Food", "fr": "Alimentation"}, [
        ("shopping-cart", {"en": "Supermarket", "fr": "Supermarché"}),
        ("store", {"en": "Small retailer", "fr": "Petit commerçant"}),
        ("sandwich", {"en": "Snacks / meals at work", "fr": "Snacks / repas au travail"}),
        ("ellipsis", {"en": "Food, miscellaneous", "fr": "Alimentation, divers"}),
    ]),
    (CategoryType.EXPENSE, "sun", {"en": "Daily Life", "fr": "Vie quotidienne"}, [
        ("coffee", {"en": "Coffee / games / tobacco", "fr": "Café / jeux / tabac"}),
        ("shirt", {"en": "Clothing", "fr": "Habillement"}),
        ("banknote", {"en": "Cash withdrawal", "fr": "Retrait d'argent"}),
        ("scissors", {"en": "Personal care / hairdresser / cosmetics", "fr": "Soin du corps / coiffeur / cosmétique"}),
        ("shopping-bag", {"en": "Shopping", "fr": "Shopping"}),
        ("car-taxi-front", {"en": "Transport / taxi / rental", "fr": "Transport / taxi / location"}),
        ("ellipsis", {"en": "Daily life, miscellaneous", "fr": "Vie quotidienne, divers"}),
    ]),
    (CategoryType.EXPENSE, "graduation-cap", {"en": "Children & Education", "fr": "Enfants & scolarité"}, [
        ("palette", {"en": "Extracurricular activities", "fr": "Activités extra-scolaires"}),
        ("piggy-bank", {"en": "Pocket money", "fr": "Argent de poche"}),
        ("backpack", {"en": "School fees and supplies", "fr": "Frais de scolarité et accessoires"}),
        ("baby", {"en": "Childcare / canteen", "fr": "Garde / cantine"}),
        ("shirt", {"en": "Clothing / equipment", "fr": "Habillement / équipement"}),
        ("toy-brick", {"en": "Toys and entertainment", "fr": "Jeux et divertissement"}),
        ("building", {"en": "Student housing", "fr": "Logement étudiant"}),
        ("hand-coins", {"en": "Alimony paid", "fr": "Pension alimentaire versée"}),
        ("landmark", {"en": "Student loan", "fr": "Prêt étudiant"}),
        ("ellipsis", {"en": "Children / education, miscellaneous", "fr": "Enfants & scolarité, divers"}),
    ]),
    (CategoryType.EXPENSE, "heart-pulse", {"en": "Health", "fr": "Santé"}, [
        ("stethoscope", {"en": "Doctor", "fr": "Médecin"}),
        ("shield-check", {"en": "Insurance / mutual contributions", "fr": "Cotisations assurances / mutuelles"}),
        ("glasses", {"en": "Glasses / devices", "fr": "Lunettes / appareillages"}),
        ("leaf", {"en": "Alternative medicine", "fr": "Médecine douce"}),
        ("pill", {"en": "Pharmacy", "fr": "Pharmacie"}),
        ("hospital", {"en": "Medical services / hospitalization", "fr": "Prestations médicales / hospitalisation"}),
        ("ellipsis", {"en": "Health, miscellaneous", "fr": "Santé, divers"}),
    ]),
    (CategoryType.EXPENSE, "house", {"en": "Housing / Home", "fr": "Logement / maison"}, [
        ("shield-check", {"en": "Insurance", "fr": "Assurance"}),
        ("zap", {"en": "Energy / water", "fr": "Energie / eau"}),
        ("sofa", {"en": "Equipment / furniture", "fr": "Equipement / ameublement"}),
        ("trees", {"en": "Outdoor and garden", "fr": "Extérieur et jardin"}),
        ("key", {"en": "Rent / utilities", "fr": "Loyer / charges"}),
        ("landmark", {"en": "Mortgage", "fr": "Crédit immobilier"}),
        ("hammer", {"en": "Renovations", "fr": "Travaux"}),
        ("ellipsis", {"en": "Housing, miscellaneous", "fr": "Logement / maison, divers"}),
    ]),
    (CategoryType.EXPENSE, "car", {"en": "Vehicle", "fr": "Véhicule"}, [
        ("handshake", {"en": "Purchase / loan / leasing", "fr": "Achat / crédit / leasing"}),
        ("shield-check", {"en": "Insurance", "fr": "Assurance"}),
        ("fuel", {"en": "Fuel", "fr": "Carburant"}),
        ("wrench", {"en": "Maintenance", "fr": "Entretien"}),
        ("circle-parking", {"en": "Parking / tolls", "fr": "Parking / péage"}),
        ("ellipsis", {"en": "Vehicle, miscellaneous", "fr": "Véhicule, divers"}),
    ]),
    (CategoryType.EXPENSE, "monitor", {"en": "Digital", "fr": "Numérique"}, [
        ("laptop", {"en": "High-tech purchase", "fr": "Achats high tech"}),
        ("wifi", {"en": "Internet (or triple play)", "fr": "Internet (ou triple play)"}),
        ("phone", {"en": "Landline phone", "fr": "Téléphonie fixe"}),
        ("smartphone", {"en": "Mobile phone", "fr": "Téléphonie mobile"}),
        ("tv", {"en": "TV subscription", "fr": "Abonnements TV"}),
        ("ellipsis", {"en": "Digital, miscellaneous", "fr": "Numérique, divers"}),
    ]),
    (CategoryType.EXPENSE, "party-popper", {"en": "Leisure", "fr": "Loisirs"}, [
        ("theater", {"en": "Culture", "fr": "Culture"}),
        ("palette", {"en": "Hobby", "fr": "Passion"}),
        ("utensils-crossed", {"en": "Outings / restaurant", "fr": "Sorties / restaurant"}),
        ("dumbbell", {"en": "Sports", "fr": "Sport"}),
        ("ellipsis", {"en": "Leisure, miscellaneous", "fr": "Loisirs, divers"}),
    ]),
    (CategoryType.EXPENSE, "tree-palm", {"en": "Holidays / Weekend", "fr": "Vacances / weekend"}, [
        ("plane", {"en": "Transport", "fr": "Transport"}),
        ("bed-double", {"en": "Accommodation / catering", "fr": "Hébergement / restauration"}),
        ("ticket", {"en": "Activity", "fr": "Activité"}),
        ("ellipsis", {"en": "Holidays / weekend, miscellaneous", "fr": "Vacances / weekend, divers"}),
    ]),
    (CategoryType.EXPENSE, "paw-print", {"en": "Pets", "fr": "Animaux"}, [
        ("bone", {"en": "Food", "fr": "Alimentation"}),
        ("stethoscope", {"en": "Veterinary", "fr": "Vétérinaire"}),
        ("ellipsis", {"en": "Pets, miscellaneous", "fr": "Animaux, divers"}),
    ]),
    (CategoryType.EXPENSE, "landmark", {"en": "Taxes", "fr": "Impots / taxes"}, [
        ("gem", {"en": "Wealth tax", "fr": "Impôt sur la fortune"}),
        ("receipt-euro", {"en": "Income tax", "fr": "Impôt sur le revenu"}),
        ("house", {"en": "Property and housing taxes", "fr": "Taxe foncière et habitation"}),
        ("ellipsis", {"en": "Taxes, miscellaneous", "fr": "Impots / taxes, divers"}),
    ]),
    (CategoryType.EXPENSE, "circle-ellipsis", {"en": "Other Expenses", "fr": "Autres dépenses"}, [
        ("shield", {"en": "Insurance / provident / dependency", "fr": "Assurances / prévoyance / dépendance"}),
        ("gift", {"en": "Gifts", "fr": "Cadeaux"}),
        ("credit-card", {"en": "Credit card / consumer loans", "fr": "Cartes crédit / crédits conso"}),
        ("heart-handshake", {"en": "Charitable donations", "fr": "Dons caritatifs"}),
        ("landmark", {"en": "Bank fees", "fr": "Frais bancaires"}),
        ("briefcase", {"en": "Professional expenses", "fr": "Frais professionnels"}),
        ("hand-helping", {"en": "Home services / domestic help", "fr": "Service à domicile / employé de maison"}),
        ("ellipsis", {"en": "Other expenses, miscellaneous", "fr": "Autres dépenses, divers"}),
    ]),
    (CategoryType.EXPENSE, "piggy-bank", {"en": "Savings", "fr": "Epargne"}, [
        ("lock", {"en": "Life insurance / locked savings", "fr": "Assurance vie / épargne bloquée"}),
        ("trending-up", {"en": "Stocks / shares", "fr": "Bourse / titres"}),
        ("wallet", {"en": "Available savings", "fr": "Epargne disponible"}),
        ("building-2", {"en": "Employee savings", "fr": "Epargne salariale"}),
        ("ellipsis", {"en": "Savings, miscellaneous", "fr": "Epargne, divers"}),
    ]),
    (CategoryType.EXPENSE, "circle-slash", {"en": "Out of Budget", "fr": "Hors budget"}, [
        ("arrow-right-left", {"en": "Internal transfers", "fr": "Virements internes"}),
        ("receipt", {"en": "Expense report", "fr": "Notes de frais"}),
        ("ellipsis", {"en": "Out of budget, miscellaneous", "fr": "Hors budget, divers"}),
    ]),
    (CategoryType.INCOME, "briefcase", {"en": "Professional income", "fr": "Revenus professionnels"}, [
        ("receipt", {"en": "Professional expenses", "fr": "Frais professionnels"}),
        ("banknote", {"en": "Salary / bonus", "fr": "Salaire / prime"}),
        ("armchair", {"en": "Pensions", "fr": "Retraites"}),
        ("hand-coins", {"en": "Replacement / supplementary income", "fr": "Revenus remplacement, complémentaire"}),
        ("ellipsis", {"en": "Miscellaneous professional income", "fr": "Revenus professionnels, divers"}),
    ]),
    (CategoryType.INCOME, "users-round", {"en": "Family", "fr": "Famille"}, [
        ("hand-coins", {"en": "Allowances", "fr": "Allocations"}),
        ("gift", {"en": "Donations / gifts", "fr": "Dons / cadeaux"}),
        ("heart-handshake", {"en": "Alimony received", "fr": "Pension alimentaire reçue"}),
        ("ellipsis", {"en": "Miscellaneous family income", "fr": "Famille, divers"}),
    ]),
    (CategoryType.INCOME, "chart-line", {"en": "Investment income", "fr": "Revenus de placement"}, [
        ("handshake", {"en": "Asset disposal", "fr": "Cession d'actifs"}),
        ("percent", {"en": "Interests", "fr": "Intérêts"}),
        ("building", {"en": "Rental income", "fr": "Revenu foncier"}),
        ("ellipsis", {"en": "Miscellaneous investment income", "fr": "Revenus de placement, divers"}),
    ]),
    (CategoryType.INCOME, "circle-plus", {"en": "Other income", "fr": "Autres revenus"}, [
        ("sparkles", {"en": "Exceptional income", "fr": "Revenus exceptionnels"}),
        ("lock-open", {"en": "Credit release", "fr": "Déblocage crédit"}),
        ("tag", {"en": "Sales", "fr": "Ventes"}),
        ("heart-pulse", {"en": "Health reimbursements", "fr": "Remboursements santé"}),
        ("ellipsis", {"en": "Miscellaneous other income", "fr": "Autres revenus, divers"}),
    ]),
    (CategoryType.INCOME, "piggy-bank", {"en": "Savings", "fr": "Epargne"}, [
        ("lock", {"en": "Life insurance / locked savings", "fr": "Assurance vie / épargne bloquée"}),
        ("trending-up", {"en": "Stocks / securities", "fr": "Bourse / titres"}),
        ("wallet", {"en": "Available savings", "fr": "Epargne disponible"}),
        ("building-2", {"en": "Employee savings", "fr": "Epargne salariale"}),
        ("ellipsis", {"en": "Miscellaneous savings", "fr": "Epargne, divers"}),
    ]),
    (CategoryType.INCOME, "circle-slash", {"en": "Out of budget", "fr": "Hors budget"}, [
        ("arrow-right-left", {"en": "Internal transfers", "fr": "Virements internes"}),
        ("receipt", {"en": "Expense reports", "fr": "Notes de frais"}),
        ("ellipsis", {"en": "Miscellaneous out-of-budget", "fr": "Hors budget, divers"}),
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
                CategoryGroupTranslation.locale == "en",
                CategoryGroupTranslation.name == group_names["en"],
            )
            .one_or_none()
        )

        if group is None:
            unmatched.append(f"group {group_type.value}/{group_names['en']}")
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
                    CategoryTranslation.locale == "en",
                    CategoryTranslation.name == category_names["en"],
                )
                .one_or_none()
            )

            if category is None:
                unmatched.append(f"category {group_names['en']}/{category_names['en']}")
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

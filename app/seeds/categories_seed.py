# seeds/categories_seed.py
from sqlalchemy.orm import Session

from app.models.category import Category, CategoryGroup, CategoryGroupTranslation, CategoryTranslation, CategorySource, CategoryType

# (type, {locale: name}, [(icon_id, {locale: name})])
GROUPS: list[tuple[CategoryType, dict[str, str], list[tuple[int | None, dict[str, str]]]]] = [
    (CategoryType.EXPENSE, {"en": "Food", "fr": "Alimentation"}, [
        (None, {"en": "Supermarket", "fr": "Supermarché"}),
        (None, {"en": "Small retailer", "fr": "Petit commerçant"}),
        (None, {"en": "Snacks / meals at work", "fr": "Snacks / repas au travail"}),
        (None, {"en": "Food, miscellaneous", "fr": "Alimentation, divers"}),
    ]),
    (CategoryType.EXPENSE, {"en": "Daily Life", "fr": "Vie quotidienne"}, [
        (None, {"en": "Coffee / games / tobacco", "fr": "Café / jeux / tabac"}),
        (None, {"en": "Clothing", "fr": "Habillement"}),
        (None, {"en": "Cash withdrawal", "fr": "Retrait d'argent"}),
        (None, {"en": "Personal care / hairdresser / cosmetics", "fr": "Soin du corps / coiffeur / cosmétique"}),
        (None, {"en": "Shopping", "fr": "Shopping"}),
        (None, {"en": "Transport / taxi / rental", "fr": "Transport / taxi / location"}),
        (None, {"en": "Daily life, miscellaneous", "fr": "Vie quotidienne, divers"}),
    ]),
    (CategoryType.EXPENSE, {"en": "Children & Education", "fr": "Enfants & scolarité"}, [
        (None, {"en": "Extracurricular activities", "fr": "Activités extra-scolaires"}),
        (None, {"en": "Pocket money", "fr": "Argent de poche"}),
        (None, {"en": "School fees and supplies", "fr": "Frais de scolarité et accessoires"}),
        (None, {"en": "Childcare / canteen", "fr": "Garde / cantine"}),
        (None, {"en": "Clothing / equipment", "fr": "Habillement / équipement"}),
        (None, {"en": "Toys and entertainment", "fr": "Jeux et divertissement"}),
        (None, {"en": "Student housing", "fr": "Logement étudiant"}),
        (None, {"en": "Alimony paid", "fr": "Pension alimentaire versée"}),
        (None, {"en": "Student loan", "fr": "Prêt étudiant"}),
        (None, {"en": "Children / education, miscellaneous", "fr": "Enfants & scolarité, divers"}),
    ]),
    (CategoryType.EXPENSE, {"en": "Health", "fr": "Santé"}, [
        (None, {"en": "Doctor", "fr": "Médecin"}),
        (None, {"en": "Insurance / mutual contributions", "fr": "Cotisations assurances / mutuelles"}),
        (None, {"en": "Glasses / devices", "fr": "Lunettes / appareillages"}),
        (None, {"en": "Alternative medicine", "fr": "Médecine douce"}),
        (None, {"en": "Pharmacy", "fr": "Pharmacie"}),
        (None, {"en": "Medical services / hospitalization", "fr": "Prestations médicales / hospitalisation"}),
        (None, {"en": "Health, miscellaneous", "fr": "Santé, divers"}),
    ]),
    (CategoryType.EXPENSE, {"en": "Housing / Home", "fr": "Logement / maison"}, [
        (None, {"en": "Insurance", "fr": "Assurance"}),
        (None, {"en": "Energy / water", "fr": "Energie / eau"}),
        (None, {"en": "Equipment / furniture", "fr": "Equipement / ameublement"}),
        (None, {"en": "Outdoor and garden", "fr": "Extérieur et jardin"}),
        (None, {"en": "Rent / utilities", "fr": "Loyer / charges"}),
        (None, {"en": "Mortgage", "fr": "Crédit immobilier"}),
        (None, {"en": "Renovations", "fr": "Travaux"}),
        (None, {"en": "Housing, miscellaneous", "fr": "Logement / maison, divers"}),
    ]),
    (CategoryType.EXPENSE, {"en": "Vehicle", "fr": "Véhicule"}, [
        (None, {"en": "Purchase / loan / leasing", "fr": "Achat / crédit / leasing"}),
        (None, {"en": "Insurance", "fr": "Assurance"}),
        (None, {"en": "Fuel", "fr": "Carburant"}),
        (None, {"en": "Maintenance", "fr": "Entretien"}),
        (None, {"en": "Parking / tolls", "fr": "Parking / péage"}),
        (None, {"en": "Vehicle, miscellaneous", "fr": "Véhicule, divers"}),
    ]),
    (CategoryType.EXPENSE, {"en": "Digital", "fr": "Numérique"}, [
        (None, {"en": "High-tech purchase", "fr": "Achats high tech"}),
        (None, {"en": "Internet (or triple play)", "fr": "Internet (ou triple play)"}),
        (None, {"en": "Landline phone", "fr": "Téléphonie fixe"}),
        (None, {"en": "Mobile phone", "fr": "Téléphonie mobile"}),
        (None, {"en": "TV subscription", "fr": "Abonnements TV"}),
        (None, {"en": "Digital, miscellaneous", "fr": "Numérique, divers"}),
    ]),
    (CategoryType.EXPENSE, {"en": "Leisure", "fr": "Loisirs"}, [
        (None, {"en": "Culture", "fr": "Culture"}),
        (None, {"en": "Hobby", "fr": "Passion"}),
        (None, {"en": "Outings / restaurant", "fr": "Sorties / restaurant"}),
        (None, {"en": "Sports", "fr": "Sport"}),
        (None, {"en": "Leisure, miscellaneous", "fr": "Loisirs, divers"}),
    ]),
    (CategoryType.EXPENSE, {"en": "Holidays / Weekend", "fr": "Vacances / weekend"}, [
        (None, {"en": "Transport", "fr": "Transport"}),
        (None, {"en": "Accommodation / catering", "fr": "Hébergement / restauration"}),
        (None, {"en": "Activity", "fr": "Activité"}),
        (None, {"en": "Holidays / weekend, miscellaneous", "fr": "Vacances / weekend, divers"}),
    ]),
    (CategoryType.EXPENSE, {"en": "Pets", "fr": "Animaux"}, [
        (None, {"en": "Food", "fr": "Alimentation"}),
        (None, {"en": "Veterinary", "fr": "Vétérinaire"}),
        (None, {"en": "Pets, miscellaneous", "fr": "Animaux, divers"}),
    ]),
    (CategoryType.EXPENSE, {"en": "Taxes", "fr": "Impots / taxes"}, [
        (None, {"en": "Wealth tax", "fr": "Impôt sur la fortune"}),
        (None, {"en": "Income tax", "fr": "Impôt sur le revenu"}),
        (None, {"en": "Property and housing taxes", "fr": "Taxe foncière et habitation"}),
        (None, {"en": "Taxes, miscellaneous", "fr": "Impots / taxes, divers"}),
    ]),
    (CategoryType.EXPENSE, {"en": "Other Expenses", "fr": "Autres dépenses"}, [
        (None, {"en": "Insurance / provident / dependency", "fr": "Assurances / prévoyance / dépendance"}),
        (None, {"en": "Gifts", "fr": "Cadeaux"}),
        (None, {"en": "Credit card / consumer loans", "fr": "Cartes crédit / crédits conso"}),
        (None, {"en": "Charitable donations", "fr": "Dons caritatifs"}),
        (None, {"en": "Bank fees", "fr": "Frais bancaires"}),
        (None, {"en": "Professional expenses", "fr": "Frais professionnels"}),
        (None, {"en": "Home services / domestic help", "fr": "Service à domicile / employé de maison"}),
        (None, {"en": "Other expenses, miscellaneous", "fr": "Autres dépenses, divers"}),
    ]),
    (CategoryType.EXPENSE, {"en": "Savings", "fr": "Epargne"}, [
        (None, {"en": "Life insurance / locked savings", "fr": "Assurance vie / épargne bloquée"}),
        (None, {"en": "Stocks / shares", "fr": "Bourse / titres"}),
        (None, {"en": "Available savings", "fr": "Epargne disponible"}),
        (None, {"en": "Employee savings", "fr": "Epargne salariale"}),
        (None, {"en": "Savings, miscellaneous", "fr": "Epargne, divers"}),
    ]),
    (CategoryType.EXPENSE, {"en": "Out of Budget", "fr": "Hors budget"}, [
        (None, {"en": "Internal transfers", "fr": "Virements internes"}),
        (None, {"en": "Expense report", "fr": "Notes de frais"}),
        (None, {"en": "Out of budget, miscellaneous", "fr": "Hors budget, divers"}),
    ]),
    (CategoryType.INCOME, {"en": "Professional income", "fr": "Revenus professionnels"}, [
        (None, {"en": "Professional expenses", "fr": "Frais professionnels"}),
        (None, {"en": "Salary / bonus", "fr": "Salaire / prime"}),
        (None, {"en": "Pensions", "fr": "Retraites"}),
        (None, {"en": "Replacement / supplementary income", "fr": "Revenus remplacement, complémentaire"}),
        (None, {"en": "Miscellaneous professional income", "fr": "Revenus professionnels, divers"}),
    ]),
    (CategoryType.INCOME, {"en": "Family", "fr": "Famille"}, [
        (None, {"en": "Allowances", "fr": "Allocations"}),
        (None, {"en": "Donations / gifts", "fr": "Dons / cadeaux"}),
        (None, {"en": "Alimony received", "fr": "Pension alimentaire reçue"}),
        (None, {"en": "Miscellaneous family income", "fr": "Famille, divers"}),
    ]),
    (CategoryType.INCOME, {"en": "Investment income", "fr": "Revenus de placement"}, [
        (None, {"en": "Asset disposal", "fr": "Cession d'actifs"}),
        (None, {"en": "Interests", "fr": "Intérêts"}),
        (None, {"en": "Rental income", "fr": "Revenu foncier"}),
        (None, {"en": "Miscellaneous investment income", "fr": "Revenus de placement, divers"}),
    ]),
    (CategoryType.INCOME, {"en": "Other income", "fr": "Autres revenus"}, [
        (None, {"en": "Exceptional income", "fr": "Revenus exceptionnels"}),
        (None, {"en": "Credit release", "fr": "Déblocage crédit"}),
        (None, {"en": "Sales", "fr": "Ventes"}),
        (None, {"en": "Health reimbursements", "fr": "Remboursements santé"}),
        (None, {"en": "Miscellaneous other income", "fr": "Autres revenus, divers"}),
    ]),
    (CategoryType.INCOME, {"en": "Savings", "fr": "Epargne"}, [
        (None, {"en": "Life insurance / locked savings", "fr": "Assurance vie / épargne bloquée"}),
        (None, {"en": "Stocks / securities", "fr": "Bourse / titres"}),
        (None, {"en": "Available savings", "fr": "Epargne disponible"}),
        (None, {"en": "Employee savings", "fr": "Epargne salariale"}),
        (None, {"en": "Miscellaneous savings", "fr": "Epargne, divers"}),
    ]),
    (CategoryType.INCOME, {"en": "Out of budget", "fr": "Hors budget"}, [
        (None, {"en": "Internal transfers", "fr": "Virements internes"}),
        (None, {"en": "Expense reports", "fr": "Notes de frais"}),
        (None, {"en": "Miscellaneous out-of-budget", "fr": "Hors budget, divers"}),
    ]),
]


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

    group_count = 0
    category_count = 0

    for group_type, group_names, categories in GROUPS:

        group = CategoryGroup(
            type=group_type,
            source=CategorySource.SYSTEM,
            owner_id=None,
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

        for icon_id, category_names in categories:

            category = Category(
                group_id=group.id,
                source=CategorySource.SYSTEM,
                owner_id=None,
                icon_id=icon_id,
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
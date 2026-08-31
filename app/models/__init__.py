"""
Enregistrement des modèles.

L'ORDRE DES IMPORTS COMPTE. SQLAlchemy résout les relations par nom de classe au
moment de `configure_mappers()` : une classe non importée ici est absente du
registre, et deux échecs en découlent — les relations qui la citent lèvent
`InvalidRequestError`, et surtout `alembic revision --autogenerate` ne voit pas sa
table et génère une migration silencieusement incomplète.

C'est précisément ce qui manquait : `account.py` existait mais n'était pas importé,
donc invisible d'Alembic.

Ordre retenu : des tables sans dépendance vers les tables qui en dépendent. Ce
n'est pas strictement nécessaire (SQLAlchemy résout les références tardives par
chaîne) mais cela rend l'ordre de création des tables déterministe dans les
migrations, et donc les diffs lisibles.
"""

# 1. Référentiels autonomes
from app.models.icon import Icon
from app.models.institution import Institution, InstitutionKind
from app.models.fx import ExchangeRate, RateQuoteKind

# 2. Utilisateurs
from app.models.user import User, UserRole
from app.models.profile import UserProfile

# 3. Plan de classement
from app.models.category import (
    Category,
    CategoryGroup,
    CategoryGroupTranslation,
    CategorySource,
    CategoryTranslation,
    CategoryType,
)
from app.models.merchant import Merchant

# 4. Comptes et leurs extensions
from app.models.account import (
    Account,
    AccountBalanceSnapshot,
    AccountHolder,
    AccountKind,
    AccountNature,
    AccountOverdraft,
    BalanceSource,
    HolderRole,
)
from app.models.interest import (
    AccountInterestRate,
    CeilingBasis,
    CompoundingFrequency,
    DayCountConvention,
    InterestCalculationMethod,
    InterestTerms,
    RatePurpose,
    RateType,
    TaxRegime,
)
from app.models.card import (
    CardLimit,
    CardNetwork,
    CardStatus,
    DebitMode,
    LimitKind,
    LimitWindow,
    PaymentCard,
)
from app.models.loan import (
    AmortizationType,
    DeferralType,
    EarlyRepaymentPenaltyKind,
    GuaranteeType,
    InsurancePremiumBasis,
    Loan,
    LoanInsurance,
    LoanScheduleEntry,
    LoanTranche,
    LoanType,
)
from app.models.investment import (
    Distribution,
    DistributionKind,
    Holding,
    Instrument,
    InstrumentKind,
    InstrumentPrice,
    PriceSource,
    TradeSide,
    Trade,
)

# 5. Récurrences — avant Transaction, qui porte une FK vers recurring_rules
from app.models.recurring import (
    AmountKind,
    BusinessDayAdjustment,
    Frequency,
    RecurringPostingTemplate,
    RecurringRule,
)

# 6. Flux
from app.models.transaction import (
    Attachment,
    PaymentMethod,
    Posting,
    Tag,
    Transaction,
    TransactionKind,
    TransactionStatus,
    TransactionTag,
)

__all__ = [
    # Référentiels
    "Icon",
    "Institution",
    "InstitutionKind",
    "ExchangeRate",
    "RateQuoteKind",
    # Utilisateurs
    "User",
    "UserRole",
    "UserProfile",
    # Catégories
    "Category",
    "CategoryGroup",
    "CategoryGroupTranslation",
    "CategorySource",
    "CategoryTranslation",
    "CategoryType",
    "Merchant",
    # Comptes
    "Account",
    "AccountBalanceSnapshot",
    "AccountHolder",
    "AccountKind",
    "AccountNature",
    "AccountOverdraft",
    "BalanceSource",
    "HolderRole",
    # Intérêts
    "AccountInterestRate",
    "CeilingBasis",
    "CompoundingFrequency",
    "DayCountConvention",
    "InterestCalculationMethod",
    "InterestTerms",
    "RatePurpose",
    "RateType",
    "TaxRegime",
    # Cartes
    "CardLimit",
    "CardNetwork",
    "CardStatus",
    "DebitMode",
    "LimitKind",
    "LimitWindow",
    "PaymentCard",
    # Prêts
    "AmortizationType",
    "DeferralType",
    "EarlyRepaymentPenaltyKind",
    "GuaranteeType",
    "InsurancePremiumBasis",
    "Loan",
    "LoanInsurance",
    "LoanScheduleEntry",
    "LoanTranche",
    "LoanType",
    # Investissement
    "Distribution",
    "DistributionKind",
    "Holding",
    "Instrument",
    "InstrumentKind",
    "InstrumentPrice",
    "PriceSource",
    "Trade",
    "TradeSide",
    # Récurrences
    "AmountKind",
    "BusinessDayAdjustment",
    "Frequency",
    "RecurringPostingTemplate",
    "RecurringRule",
    # Flux
    "Attachment",
    "PaymentMethod",
    "Posting",
    "Tag",
    "Transaction",
    "TransactionKind",
    "TransactionStatus",
    "TransactionTag",
]

"""Shape of a full-database backup file (see services/backup_service.py)."""

from datetime import date as date_
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    AccountType,
    AssetClass,
    CapitalRole,
    CategoryKind,
    ImportSource,
    RecurringFrequency,
    RiskLevel,
    TransactionType,
)


class AccountBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    type: AccountType
    currency: str
    color: str | None
    is_archived: bool


class CategoryBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    kind: CategoryKind
    icon: str | None
    color: str
    sort_order: int
    is_default: bool
    # Defaulted so a backup exported before subcategories existed still
    # imports cleanly under the same format version.
    parent_id: int | None = None


class TagBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class TransactionBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    category_id: int | None
    transfer_account_id: int | None
    type: TransactionType
    amount: Decimal
    description: str
    merchant: str | None
    notes: str | None
    date: date_
    # Defaulted so a backup exported before tags existed still imports
    # cleanly under the same format version. Not a plain column — populated
    # explicitly in build_backup() from the `tags` relationship, since
    # from_attributes can't map a `tags` relationship to a `tag_ids` field.
    tag_ids: list[int] = Field(default_factory=list)
    # Import dedup key + provenance (backup format v2).
    import_fingerprint: str | None = None
    import_source: ImportSource = ImportSource.MANUAL


class AssetBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    asset_class: AssetClass
    currency: str
    notes: str | None
    # Defaulted so a backup exported before capital_role/monthly_cash_flow
    # existed still imports cleanly under the same format version.
    capital_role: CapitalRole = CapitalRole.NEUTRAL
    monthly_cash_flow: Decimal | None = None
    # Defaulted so a backup exported before risk_level existed still
    # imports cleanly under the same format version.
    risk_level: RiskLevel = RiskLevel.MEDIUM


class AssetValuationBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    value: Decimal
    as_of_date: date_


class BudgetBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int
    monthly_limit: Decimal


class GoalBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    target_amount: Decimal
    target_date: date_ | None
    # Optional linked savings/investment account (full backup v2 — block 03).
    linked_account_id: int | None = None


class GoalContributionBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    goal_id: int
    amount: Decimal
    date: date_
    note: str | None
    # Transfer created for this contribution, if any (full backup v2 — block 03).
    transaction_id: int | None = None


class RecurringTransactionBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    category_id: int | None
    transfer_account_id: int | None
    type: TransactionType
    amount: Decimal
    description: str
    merchant: str | None
    notes: str | None
    frequency: RecurringFrequency
    anchor_date: date_
    last_posted_date: date_ | None
    is_active: bool


class AppSettingsBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    currency: str
    # Defaulted so a backup exported before these thresholds existed still
    # imports cleanly under the same format version.
    negative_cash_flow_threshold_months: int = 2
    net_worth_decline_threshold_months: int = 2
    # Defaulted so a backup exported before this threshold existed still
    # imports cleanly under the same format version.
    risky_allocation_threshold_percent: int = 20
    # Defaulted so a backup exported before idle-cash thresholds existed
    # still imports cleanly under the same format version.
    idle_cash_threshold_amount: Decimal = Decimal("1000")
    idle_cash_threshold_days: int = 60


class ReceiptImportBackup(BaseModel):
    """Fiscal receipt journal row — prevents double-import after restore."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    fn: str
    fd: str
    fp: str
    merchant: str | None
    receipt_date: date_
    total: Decimal
    account_id: int
    item_count: int


class ProductCategoryRuleBackup(BaseModel):
    """Learned receipt product → category mapping."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    product_key: str
    category_id: int
    hit_count: int
    last_used_at: datetime


class BankImportBackup(BaseModel):
    """Bank statement upload journal row."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    file_hash: str
    file_name: str | None
    bank: str
    period_from: date_ | None
    period_to: date_ | None
    created_count: int
    skipped_count: int


class MerchantCategoryRuleBackup(BaseModel):
    """Learned bank merchant → category mapping."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    merchant_key: str
    category_id: int
    hit_count: int
    last_used_at: datetime


class BankProductMappingBackup(BaseModel):
    """Bank product marker (e.g. card last-4) → Aurum account."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    bank: str
    product_key: str
    account_id: int


class BackupPayload(BaseModel):
    """A full, portable snapshot of every table. `aurum_backup_version` is
    checked on import so an incompatible/future file is rejected cleanly
    instead of half-applied."""

    aurum_backup_version: int
    exported_at: datetime
    app_version: str
    accounts: list[AccountBackup]
    categories: list[CategoryBackup]
    # Defaulted so a backup exported before tags existed still imports
    # cleanly under the same format version.
    tags: list[TagBackup] = Field(default_factory=list)
    transactions: list[TransactionBackup]
    assets: list[AssetBackup]
    asset_valuations: list[AssetValuationBackup]
    # Defaulted so a backup exported before budgets existed still imports
    # cleanly under the same format version.
    budgets: list[BudgetBackup] = Field(default_factory=list)
    # Defaulted so a backup exported before goals existed still imports
    # cleanly under the same format version.
    goals: list[GoalBackup] = Field(default_factory=list)
    goal_contributions: list[GoalContributionBackup] = Field(default_factory=list)
    # Defaulted so a backup exported before recurring transactions existed
    # still imports cleanly under the same format version.
    recurring_transactions: list[RecurringTransactionBackup] = Field(
        default_factory=list
    )
    # Learning / import-audit tables (backup format v2). Default empty so
    # partial in-memory fixtures still validate under the same version.
    receipt_imports: list[ReceiptImportBackup] = Field(default_factory=list)
    product_category_rules: list[ProductCategoryRuleBackup] = Field(
        default_factory=list
    )
    bank_imports: list[BankImportBackup] = Field(default_factory=list)
    merchant_category_rules: list[MerchantCategoryRuleBackup] = Field(
        default_factory=list
    )
    bank_product_mappings: list[BankProductMappingBackup] = Field(default_factory=list)
    # Defaulted so a backup exported before the currency setting existed
    # still imports cleanly under the same format version.
    app_settings: AppSettingsBackup = Field(
        default_factory=lambda: AppSettingsBackup(currency="USD")
    )

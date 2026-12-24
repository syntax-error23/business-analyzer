"""Import all ORM models so Alembic and SQLAlchemy metadata register every table."""

from app.models.access import ConsentRecord, Outlet, Tenant, TenantMembership, User
from app.models.base import Base
from app.models.decisions import (
    ActionRecommendation,
    AnalysisSnapshot,
    CustomerFeedback,
    FeedbackAspect,
    WeeklyReport,
)
from app.models.ingestion import (
    BackgroundJob,
    DailyControlTotal,
    DataUpload,
    UploadMapping,
    UploadRowError,
)
from app.models.operations import (
    CalendarNote,
    ItemCostSnapshot,
    MenuItem,
    MenuItemAlias,
    Order,
    OrderAdjustment,
    OrderItem,
)

__all__ = [
    "Base",
    "Tenant",
    "Outlet",
    "User",
    "TenantMembership",
    "ConsentRecord",
    "UploadMapping",
    "DataUpload",
    "UploadRowError",
    "DailyControlTotal",
    "BackgroundJob",
    "MenuItem",
    "MenuItemAlias",
    "ItemCostSnapshot",
    "Order",
    "OrderItem",
    "OrderAdjustment",
    "CalendarNote",
    "CustomerFeedback",
    "FeedbackAspect",
    "AnalysisSnapshot",
    "ActionRecommendation",
    "WeeklyReport",
]

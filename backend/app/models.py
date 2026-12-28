# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Aggregator importing every ORM model so Base.metadata holds all tables."""

from app.core.db import Base
from app.modules.v1.asset.models import Asset, AssetConsent, AssetVersion, Upload
from app.modules.v1.audit.models import AuditLog
from app.modules.v1.auth.models import AppUser, AuthToken, UserSession
from app.modules.v1.billing.models import CreditHold, CreditLedger
from app.modules.v1.generation.models import (
    GenerationAttempt,
    GenerationTask,
    ModelPrice,
    ModelRoute,
    Provider,
    ProviderCredential,
    ProviderModel,
)
from app.modules.v1.moderation.models import ModerationRecord
from app.modules.v1.notification.models import Notification
from app.modules.v1.project.models import Episode, Project, ProjectMember
from app.modules.v1.render.models import RenderJob, VideoTextOverlay
from app.modules.v1.review.models import Review
from app.modules.v1.storyboard.models import (
    Scene,
    Shot,
    ShotComment,
    ShotDialogue,
    ShotVersion,
)
from app.modules.v1.system.models import FeatureSwitch
from app.modules.v1.tenant.models import (
    BillingAccount,
    Plan,
    QuotaUsage,
    Subscription,
    Tenant,
    TenantInvite,
    TenantMember,
)

__all__ = [
    "AppUser",
    "Asset",
    "AssetConsent",
    "AssetVersion",
    "AuditLog",
    "AuthToken",
    "Base",
    "BillingAccount",
    "CreditHold",
    "CreditLedger",
    "Episode",
    "FeatureSwitch",
    "GenerationAttempt",
    "GenerationTask",
    "ModelPrice",
    "ModelRoute",
    "ModerationRecord",
    "Notification",
    "Plan",
    "Project",
    "ProjectMember",
    "Provider",
    "ProviderCredential",
    "ProviderModel",
    "QuotaUsage",
    "RenderJob",
    "Review",
    "Scene",
    "Shot",
    "ShotComment",
    "ShotDialogue",
    "ShotVersion",
    "Subscription",
    "Tenant",
    "TenantInvite",
    "TenantMember",
    "Upload",
    "UserSession",
    "VideoTextOverlay",
]

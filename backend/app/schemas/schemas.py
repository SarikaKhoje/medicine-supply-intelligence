from datetime import date, datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    facility_id: int = Field(gt=0)

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        """Enforce uppercase, lowercase, and numeric complexity on passwords."""
        if not any(c.isupper() for c in v) or not any(c.islower() for c in v) or not any(c.isdigit() for c in v):
            raise ValueError("Password must include uppercase, lowercase, and a digit.")
        return v


class AdminUserCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role_name: str = Field(pattern="^(System Administrator|Hospital Administrator|Inventory Manager|Authorized Staff)$")
    facility_id: Optional[int] = Field(default=None, gt=0)


class AdminUserUpdate(BaseModel):
    is_active: Optional[bool] = None
    role_name: Optional[str] = Field(
        default=None,
        pattern="^(System Administrator|Hospital Administrator|Inventory Manager|Authorized Staff)$",
    )
    facility_id: Optional[int] = Field(default=None, gt=0)


class UserProfile(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    role: str
    facility_id: Optional[int] = None
    facility_name: Optional[str] = None
    permissions: Dict[str, Any]
    is_active: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserProfile


class FacilityCreate(BaseModel):
    code: str = Field(min_length=3, max_length=32)
    name: str = Field(min_length=3, max_length=160)
    facility_type: str = Field(min_length=3, max_length=80)
    city: str = Field(min_length=2, max_length=80)
    state: str = Field(min_length=2, max_length=80)
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    bed_capacity: int = Field(ge=0, le=10000)
    storage_capacity_units: int = Field(ge=100, le=10000000)


class FacilityUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=3, max_length=160)
    facility_type: Optional[str] = Field(default=None, min_length=3, max_length=80)
    city: Optional[str] = Field(default=None, min_length=2, max_length=80)
    state: Optional[str] = Field(default=None, min_length=2, max_length=80)
    bed_capacity: Optional[int] = Field(default=None, ge=0, le=10000)
    storage_capacity_units: Optional[int] = Field(default=None, ge=100, le=10000000)
    is_active: Optional[bool] = None


class InventoryAdjustCreate(BaseModel):
    facility_id: int = Field(gt=0)
    medicine_id: int = Field(gt=0)
    batch_number: str = Field(min_length=3, max_length=64)
    expiry_date: date
    quantity_delta: int
    safety_stock: Optional[int] = Field(default=None, ge=0)
    movement_type: str = Field(default="receipt", pattern="^(receipt|consumption|adjustment)$")
    notes: Optional[str] = Field(default=None, max_length=255)

    @field_validator("quantity_delta")
    @classmethod
    def check_nonzero(cls, v: int) -> int:
        """Reject zero-quantity inventory adjustments."""
        if v == 0:
            raise ValueError("quantity_delta must be non-zero")
        return v


class RedistributionOptimizeRequest(BaseModel):
    horizon_days: int = Field(default=14, ge=7, le=30)
    transport_disruption_pct: float = Field(default=0.0, ge=0.0, le=90.0)


class TransferDecisionRequest(BaseModel):
    decision_notes: Optional[str] = Field(default=None, max_length=255)


class SimulationRunRequest(BaseModel):
    name: str = Field(default="Crisis Stress Simulation", min_length=3, max_length=160)
    facility_id: Optional[int] = Field(default=None, gt=0)
    medicine_id: Optional[int] = Field(default=None, gt=0)
    demand_multiplier: float = Field(default=1.3, ge=0.5, le=3.0)
    supplier_delay_days: int = Field(default=0, ge=0, le=30)
    stock_depletion_pct: float = Field(default=0.0, ge=0.0, le=90.0)
    transport_disruption_pct: float = Field(default=0.0, ge=0.0, le=90.0)


class AssistantQueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    facility_id: Optional[int] = Field(default=None, gt=0)

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from retailiq.reviews import normalize


class Inputs(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)


Choice = Annotated[str, Field(min_length=1, max_length=80)]


class SpendingInputs(Inputs):
    age: int = Field(ge=0, le=120)
    previous_purchases: int = Field(ge=0, le=100_000)
    gender: Choice
    location: Choice
    season: Choice
    model_id: str | None = None


class SegmentInputs(Inputs):
    purchase_amount_usd: float = Field(gt=0, le=1_000_000)
    previous_purchases: int = Field(ge=0, le=100_000)
    purchase_frequency_days: int | None = Field(default=None, ge=1, le=365)
    review_rating: float | None = Field(default=None, ge=1, le=5)
    discount_applied: Literal["Yes", "No"]
    subscription_status: Literal["Yes", "No"]
    category: Choice


class AnomalyInputs(Inputs):
    purchase_amount_usd: float = Field(gt=0, le=1_000_000)
    previous_purchases: int = Field(ge=0, le=100_000)
    purchase_frequency_days: int = Field(ge=1, le=365)
    model_id: str | None = None


class ChurnInputs(Inputs):
    recency_days: int = Field(ge=0, le=180)
    frequency: int = Field(ge=1, le=100_000)
    monetary_gbp: float = Field(gt=0, le=100_000_000)
    average_order_gbp: float = Field(gt=0, le=100_000_000)
    tenure_days: int = Field(ge=0, le=180)
    product_diversity: int = Field(ge=1, le=100_000)
    average_gap_days: float = Field(ge=0, le=180)
    recent_invoice_share: float = Field(ge=0, le=1)
    recent_spend_share: float = Field(ge=0, le=1)
    model_id: str | None = None


class SentimentInputs(Inputs):
    text: str = Field(min_length=1, max_length=4000)
    model_id: str | None = None

    @field_validator("text")
    @classmethod
    def valid_words(cls, value):
        if not any(character.isalnum() for character in normalize(value)):
            raise ValueError("Enter a review containing words")
        return value


class ReviewStatus(Inputs):
    status: Literal["pending", "reviewed", "dismissed"]

from typing import Optional

from pydantic import BaseModel, Field


class LineItem(BaseModel):
    description: str
    quantity: float = Field(description="Number of units. Use 1 if not stated.")
    unit_price: float
    amount: float = Field(description="Line total as printed on the document.")


class Invoice(BaseModel):
    vendor_name: str
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = Field(
        default=None, description="Date in ISO format YYYY-MM-DD."
    )
    currency: Optional[str] = Field(
        default=None, description="ISO 4217 code such as INR, USD, EUR."
    )
    line_items: list[LineItem]
    subtotal: Optional[float] = None
    tax: Optional[float] = None
    total: Optional[float] = None

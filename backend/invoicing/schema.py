from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Code = Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9._/-]{0,47}$")]
Amount = Annotated[
    Decimal, Field(ge=0, max_digits=14, decimal_places=2, allow_inf_nan=False)
]
Count = Annotated[int, Field(gt=0, le=999999, strict=True)]
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Item(StrictModel):
    sku: Code
    quantity: Count
    unit_price: Amount = Field(gt=0)


class Billed(Item):
    amount: Amount


class Document(StrictModel):
    number: Code
    issued: date
    supplier: Code
    name: str = Field(min_length=1, max_length=120)
    po: Code
    currency: Currency
    items: list[Billed] = Field(min_length=1, max_length=100)
    subtotal: Amount
    tax: Amount
    total: Amount = Field(gt=0)


class SupplierData(StrictModel):
    code: Code
    name: str = Field(min_length=1, max_length=120)
    active: bool = Field(strict=True)


class Purchase(StrictModel):
    number: Code
    supplier: Code
    currency: Currency
    tax_rate: Decimal = Field(ge=0, le=100, decimal_places=4)
    state: Literal["open", "closed", "cancelled"]
    items: list[Item] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if len({x.sku for x in self.items}) != len(self.items):
            raise ValueError("Repeated PO item")
        return self


class Receipt(StrictModel):
    number: Code
    po: Code
    accepted: dict[Code, Count] = Field(min_length=1, max_length=100)


class ReferenceData(StrictModel):
    suppliers: list[SupplierData] = Field(max_length=500)
    orders: list[Purchase] = Field(max_length=500)
    receipts: list[Receipt] = Field(max_length=1000)


class Difference(StrictModel):
    code: str
    sku: str | None = None
    expected: str
    actual: str
    variance: Decimal | None = None


class Report(StrictModel):
    invoice_id: int
    replayed: bool = False
    receipt_numbers: list[Code]
    verified_supplier: bool
    status: Literal["matched", "review", "duplicate"]
    document: Document
    ocr_pages: list[int]
    differences: list[Difference]
    expected_total: Decimal | None = None
    expected_currency: str | None = None
    duplicate_of: int | None = None

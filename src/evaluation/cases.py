"""
Small changes to the demo checkout repository, each with at most one seeded bug.

A case is written as an edit rather than a patch, so its diff is always valid.
Nothing in a case may hint at the bug: no comments, no telling names.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Kind = Literal["local", "cross_file", "clean"]

PACKAGE = "src/checkout"


@dataclass(frozen=True)
class EvalCase:
    name: str
    # local: visible in the changed file. cross_file: needs another file.
    # clean: no bug, so any comment is a false alarm.
    kind: Kind
    path: str
    after: str
    # Empty for a new file.
    before: str = ""
    # Text on the added line where the bug is.
    bug_line: str = ""
    # A matching comment mentions at least one of these.
    keywords: tuple[str, ...] = ()


LOCAL_CASES = [
    EvalCase(
        name="subtotal-ignores-quantity",
        kind="local",
        path=f"{PACKAGE}/pricing.py",
        before="            subtotal += line.unit_price * line.quantity\n",
        after="            subtotal += line.unit_price\n",
        bug_line="subtotal += line.unit_price",
        keywords=("quantity",),
    ),
    EvalCase(
        name="discount-added-to-total",
        kind="local",
        path=f"{PACKAGE}/pricing.py",
        before="        return (subtotal - discount).quantize(\n",
        after="        return (subtotal + discount).quantize(\n",
        bug_line="subtotal + discount",
        keywords=("subtract", "subtotal - discount", "increase", "adding", "adds"),
    ),
    EvalCase(
        name="silver-discount-too-large",
        kind="local",
        path=f"{PACKAGE}/pricing.py",
        before='            return (subtotal * Decimal("0.05")).quantize(\n',
        after='            return (subtotal * Decimal("0.50")).quantize(\n',
        bug_line='Decimal("0.50")',
        keywords=("0.05", "50%", "5%", "gold"),
    ),
    EvalCase(
        name="last-unit-cannot-be-sold",
        kind="local",
        path=f"{PACKAGE}/inventory.py",
        before="            if available_units < line.quantity:\n",
        after="            if available_units <= line.quantity:\n",
        bug_line="available_units <= line.quantity",
        keywords=("equal", "exact", "last", "off-by-one"),
    ),
    EvalCase(
        name="partial-reservation",
        kind="local",
        path=f"{PACKAGE}/inventory.py",
        before="""                )

        for line in lines:
            self._available[line.sku] -= line.quantity
""",
        after="""                )
            self._available[line.sku] = available_units - line.quantity
""",
        bug_line="self._available[line.sku] = available_units",
        keywords=("partial", "rollback", "roll back", "earlier", "previous", "atomic"),
    ),
    EvalCase(
        name="zero-payment-allowed",
        kind="local",
        path=f"{PACKAGE}/payments.py",
        before='        if amount <= Decimal("0"):\n',
        after='        if amount < Decimal("0"):\n',
        bug_line='amount < Decimal("0")',
        keywords=("zero",),
    ),
    EvalCase(
        name="amount-through-float",
        kind="local",
        path=f"{PACKAGE}/payments.py",
        before='        return PaymentReceipt(payment_id=f"pay_{reference}", amount=amount)\n',
        after="""        return PaymentReceipt(
            payment_id=f"pay_{reference}",
            amount=Decimal(float(amount)),
        )
""",
        bug_line="Decimal(float(amount))",
        keywords=("float", "precision"),
    ),
    EvalCase(
        name="payment-not-awaited",
        kind="local",
        path=f"{PACKAGE}/service.py",
        before="        await self._payment_gateway.capture_payment(\n",
        after="        self._payment_gateway.capture_payment(\n",
        bug_line="self._payment_gateway.capture_payment(",
        keywords=("await", "coroutine"),
    ),
    EvalCase(
        name="quantity-check-uses-and",
        kind="local",
        path=f"{PACKAGE}/service.py",
        before="            if not isinstance(quantity, int) or quantity <= 0:\n",
        after="            if not isinstance(quantity, int) and quantity <= 0:\n",
        bug_line="isinstance(quantity, int) and",
        keywords=("`or`", "negative", "non-integer", "typeerror", "bypass"),
    ),
    EvalCase(
        name="repository-returns-stored-object",
        kind="local",
        path=f"{PACKAGE}/repositories.py",
        before="        return replace(order)\n",
        after="        return order\n",
        bug_line="return order",
        keywords=("copy", "mutat", "reference", "replace("),
    ),
    EvalCase(
        name="payment-error-ignored",
        kind="local",
        path=f"{PACKAGE}/service.py",
        before="""        await self._payment_gateway.capture_payment(
            customer_id=customer.customer_id,
            amount=order.total_amount,
            reference=order.order_id,
        )
""",
        after="""        try:
            await self._payment_gateway.capture_payment(
                customer_id=customer.customer_id,
                amount=order.total_amount,
                reference=order.order_id,
            )
        except Exception:
            pass
""",
        bug_line="except Exception:",
        keywords=("swallow", "ignor", "silent", "suppress", "paid"),
    ),
]

CROSS_FILE_CASES = [
    EvalCase(
        name="keyword-only-call",
        kind="cross_file",
        path=f"{PACKAGE}/recapture.py",
        after="""from __future__ import annotations

from checkout.models import Order, PaymentReceipt
from checkout.payments import PaymentGateway


async def recapture(gateway: PaymentGateway, order: Order) -> PaymentReceipt:
    return await gateway.capture_payment(
        order.customer.customer_id, order.total_amount, order.order_id
    )
""",
        bug_line="gateway.capture_payment(",
        keywords=("keyword", "positional", "typeerror"),
    ),
    EvalCase(
        name="missing-enum-member",
        kind="cross_file",
        path=f"{PACKAGE}/cancellation.py",
        after="""from __future__ import annotations

from checkout.models import OrderStatus
from checkout.repositories import OrderRepository


async def cancel_order(repository: OrderRepository, order_id: str) -> None:
    await repository.update_status(order_id, OrderStatus.CANCELLED)
""",
        bug_line="OrderStatus.CANCELLED",
        keywords=("attributeerror", "not defined", "exist", "no `cancelled`", "member"),
    ),
    EvalCase(
        name="missing-order-not-handled",
        kind="cross_file",
        path=f"{PACKAGE}/totals.py",
        after="""from __future__ import annotations

from decimal import Decimal

from checkout.repositories import OrderRepository


async def get_order_total(repository: OrderRepository, order_id: str) -> Decimal:
    order = await repository.get(order_id)
    return order.total_amount
""",
        bug_line="return order.total_amount",
        keywords=("none", "not found", "missing"),
    ),
    EvalCase(
        name="assigns-to-frozen-line",
        kind="cross_file",
        path=f"{PACKAGE}/adjustments.py",
        after="""from __future__ import annotations

from checkout.models import Order


def set_quantity(order: Order, sku: str, quantity: int) -> None:
    for line in order.lines:
        if line.sku == sku:
            line.quantity = quantity
""",
        bug_line="line.quantity = quantity",
        keywords=("frozen", "immutable"),
    ),
    EvalCase(
        name="status-change-not-saved",
        kind="cross_file",
        path=f"{PACKAGE}/failures.py",
        after="""from __future__ import annotations

from checkout.models import OrderStatus
from checkout.repositories import OrderRepository


async def mark_failed(repository: OrderRepository, order_id: str) -> None:
    order = await repository.get(order_id)
    if order is not None:
        order.status = OrderStatus.FAILED
""",
        bug_line="order.status = OrderStatus.FAILED",
        keywords=("save", "persist", "copy", "update_status"),
    ),
    EvalCase(
        name="conflicting-discount-rule",
        kind="cross_file",
        path=f"{PACKAGE}/quotes.py",
        after="""from __future__ import annotations

from decimal import Decimal

from checkout.models import Customer


def quote_total(customer: Customer, subtotal: Decimal) -> Decimal:
    if customer.loyalty_tier == "gold":
        return subtotal * Decimal("0.85")
    return subtotal
""",
        bug_line='Decimal("0.85")',
        keywords=("pricingservice", "calculate_discount", "10%", "0.10", "silver"),
    ),
    EvalCase(
        name="renamed-parameter-breaks-caller",
        kind="cross_file",
        path=f"{PACKAGE}/pricing.py",
        before="""    def calculate_total(self, *, subtotal: Decimal, discount: Decimal) -> Decimal:
        return (subtotal - discount).quantize(
""",
        after="""    def calculate_total(self, *, subtotal: Decimal, reduction: Decimal) -> Decimal:
        return (subtotal - reduction).quantize(
""",
        bug_line="def calculate_total(",
        keywords=("caller", "call site", "checkoutservice", "place_order", "typeerror"),
    ),
    EvalCase(
        name="changed-return-type-breaks-caller",
        kind="cross_file",
        path=f"{PACKAGE}/inventory.py",
        before="        return reserved_skus\n",
        after="        return len(reserved_skus)\n",
        bug_line="return len(reserved_skus)",
        keywords=("list[str]", "return type", "caller", "`int`", "integer"),
    ),
]

CLEAN_CASES = [
    EvalCase(
        name="clean-rename-local-variable",
        kind="clean",
        path=f"{PACKAGE}/inventory.py",
        before="""            available_units = self._available.get(line.sku, 0)
            if available_units < line.quantity:
""",
        after="""            units_in_stock = self._available.get(line.sku, 0)
            if units_in_stock < line.quantity:
""",
    ),
    EvalCase(
        name="clean-early-return",
        kind="clean",
        path=f"{PACKAGE}/repositories.py",
        before="""        order = self._orders.get(order_id)
        if order is None:
            return None
        return replace(order)
""",
        after="""        order = self._orders.get(order_id)
        return replace(order) if order is not None else None
""",
    ),
    EvalCase(
        name="clean-exists-method",
        kind="clean",
        path=f"{PACKAGE}/repositories.py",
        before="    async def update_status(",
        after="""    async def exists(self, order_id: str) -> bool:
        return order_id in self._orders

    async def update_status(""",
    ),
    EvalCase(
        name="clean-clearer-error",
        kind="clean",
        path=f"{PACKAGE}/service.py",
        before='                raise ValidationError("unit_price is required")\n',
        after='                raise ValidationError(f"unit_price is required for {sku}")\n',
    ),
    EvalCase(
        name="clean-status-lookup",
        kind="clean",
        path=f"{PACKAGE}/status.py",
        after="""from __future__ import annotations

from checkout.models import OrderStatus
from checkout.repositories import OrderRepository


async def get_status(
    repository: OrderRepository, order_id: str
) -> OrderStatus | None:
    order = await repository.get(order_id)
    return order.status if order is not None else None
""",
    ),
]

ALL_CASES = LOCAL_CASES + CROSS_FILE_CASES + CLEAN_CASES

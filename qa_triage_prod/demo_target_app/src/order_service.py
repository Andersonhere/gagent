"""订单创建服务。"""

from src.coupon_service import apply_coupon
from src.inventory_client import reserve_stock


def create_order(user_id: str, sku_id: str, unit_price_cents: int, qty: int, coupon_code: str | None = None) -> dict:
    """创建订单：校验库存并计算优惠后总价。"""
    if qty <= 0:
        raise ValueError("购买数量必须大于 0")

    reserve_stock(sku_id=sku_id, qty=qty)
    subtotal_cents = unit_price_cents * qty
    payable_cents = apply_coupon(subtotal_cents, coupon_code)

    return {
        "order_id": f"ORD-{user_id}-{sku_id}",
        "subtotal_cents": subtotal_cents,
        "payable_cents": payable_cents,
        "coupon_code": coupon_code,
    }

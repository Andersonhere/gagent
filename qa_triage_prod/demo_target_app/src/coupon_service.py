"""优惠券计算服务。"""

COUPON_CATALOG = {
    "NEW_USER_20": {"type": "fixed", "threshold_cents": 10000, "amount_cents": 2000},
    "VIP_85": {"type": "percent", "threshold_cents": 0, "rate": 0.85},
}


def apply_coupon(subtotal_cents: int, coupon_code: str | None) -> int:
    """根据优惠券编码计算折后金额（单位：分）。"""
    if not coupon_code:
        return subtotal_cents

    coupon = COUPON_CATALOG.get(coupon_code)
    if coupon is None:
        raise ValueError(f"无效优惠券: {coupon_code}")

    if subtotal_cents < coupon["threshold_cents"]:
        raise ValueError("未满足优惠券使用门槛")

    # BUG: 当优惠券为 percent 类型（如 VIP_85）时，配置里只有 rate 没有 amount_cents，
    # 此处未按 coupon["type"] 分支处理，直接读取 coupon["amount_cents"] 会触发 KeyError。
    if coupon["type"] == "fixed":
        return max(1, subtotal_cents - coupon["amount_cents"])
    if coupon["type"] == "percent":
        discount = coupon["amount_cents"]
        return max(1, subtotal_cents - discount)

    return subtotal_cents

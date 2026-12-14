"""库存服务客户端。"""


def reserve_stock(sku_id: str, qty: int) -> bool:
    """调用远程库存服务预占库存。"""
    if not sku_id:
        raise ValueError("sku_id 不能为空")
    # 模拟调用 inventory-svc.internal:8080/api/v1/reserve
    return True

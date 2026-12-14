"""支付发起服务。"""

import json
from pathlib import Path

MERCHANTS_FILE = Path(__file__).resolve().parent.parent / "config" / "merchants.json"


def initiate_payment(order_id: str, merchant_id: str, amount_cents: int) -> dict:
    """校验商户配置并发起支付请求。"""
    merchants = json.loads(MERCHANTS_FILE.read_text(encoding="utf-8"))
    merchant = merchants.get(merchant_id)
    if not merchant or not merchant.get("enabled"):
        return {"code": 400, "err_code": "ERR_MERCHANT_DISABLED", "message": "商户不存在或已停用"}

    callback_url = (merchant.get("callback_url") or "").strip()
    if not callback_url:
        return {
            "code": 400,
            "err_code": "ERR_MERCHANT_CALLBACK_MISSING",
            "message": f"商户 {merchant_id} 未配置 callback_url，请在 config/merchants.json 中补充回调地址",
        }

    return {"code": 200, "pay_url": f"https://pay.example.com/checkout/{order_id}", "amount_cents": amount_cents}

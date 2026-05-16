def get_ticker(trade):
    aliases = trade.get("shareAliases", [])
    return (aliases[0].get("ticker") or aliases[0].get("isin") or "UNKNOWN") if aliases else "UNKNOWN"

def get_asset_type(trade):
    aliases = trade.get("shareAliases", [])
    return aliases[0].get("preferredType", "") if aliases else ""

def classify_calculation(trade):
    nkd = trade.get("nkd")
    money = float(trade.get("moneyAmount") or 0)
    facevalue = trade.get("facevalue")
    qty = float(trade.get("quantity") or 0)

    if nkd is not None and float(nkd) > 0:
        return "COUPON"
    if facevalue and qty and abs(money - float(facevalue) * qty) < 1.0:
        return "REPAYMENT"
    if get_asset_type(trade) == "BOND":
        return "COUPON"
    return "DIVIDEND"

def calc_coupon_income(trade):
    """Считает купонный доход: moneyAmount приоритетен, nkd*qty как fallback."""
    money = float(trade.get("moneyAmount") or 0)
    if money > 0:
        return money
    nkd = trade.get("nkd")
    if nkd is not None:
        qty = float(trade.get("quantity") or 0)
        per_one = trade.get("perOne", True)
        return float(nkd) * qty if per_one else float(nkd)
    return 0.0

def calc_nkd_paid(trade):
    """НКД, уплаченный при покупке облигации — реальный расход."""
    nkd = trade.get("nkd")
    if nkd is None:
        return 0.0
    qty = float(trade.get("quantity") or 0)
    per_one = trade.get("perOne", True)
    return float(nkd) * qty if per_one else float(nkd)

def calculate_metrics(transactions):
    buy = sell = income = repayment = fees = nkd_paid_total = 0.0
    # positions хранит количество бумаг и среднюю цену покупки
    positions = {}  # ticker -> {"qty": float, "avg_price": float}
    op_counts = {}

    for t in transactions:
        op = t.get("operation", "UNKNOWN")
        ticker = get_ticker(t)
        price = float(t.get("price") or 0)
        qty = float(t.get("quantity") or 0)
        money = float(t.get("moneyAmount") or 0)
        fee = float(t.get("fee") or 0)

        op_counts[op] = op_counts.get(op, 0) + 1
        fees += fee

        if op == "BUY":
            nkd_paid = calc_nkd_paid(t)
            amt = price * qty + nkd_paid
            buy += amt
            nkd_paid_total += nkd_paid
            pos = positions.get(ticker, {"qty": 0.0, "avg_price": 0.0})
            total_qty = pos["qty"] + qty
            if total_qty > 0:
                pos["avg_price"] = (pos["qty"] * pos["avg_price"] + price * qty) / total_qty
            pos["qty"] = total_qty
            positions[ticker] = pos

        elif op == "SELL":
            amt = price * qty
            sell += amt
            pos = positions.get(ticker, {"qty": 0.0, "avg_price": 0.0})
            pos["qty"] = max(0.0, pos["qty"] - qty)
            positions[ticker] = pos

        elif op == "COUPON":
            income += calc_coupon_income(t)

        elif op == "DIVIDEND":
            income += money

        elif op == "AMORTIZATION":
            # частичный возврат номинала — не доход, а возврат капитала
            repayment += money

        elif op == "REPAYMENT":
            repayment += money

        elif op == "CALCULATION":
            kind = classify_calculation(t)
            if kind == "COUPON":
                income += calc_coupon_income(t)
            elif kind == "DIVIDEND":
                income += money
            elif kind == "REPAYMENT":
                repayment += money

        elif op in ("DEPOSIT", "INCOME"):
            income += money

    open_pos = {k: v for k, v in positions.items() if v["qty"] > 0}
    # стоимость открытых позиций по средней цене покупки
    open_pos_value = {k: v["qty"] * v["avg_price"] for k, v in open_pos.items()}
    top3 = sorted(open_pos_value.items(), key=lambda x: x[1], reverse=True)[:3]
    portfolio_size = sum(open_pos_value.values()) or 1.0

    has_bonds = any(get_asset_type(t) == "BOND" for t in transactions)
    has_stocks = any(get_asset_type(t) == "STOCK" for t in transactions)
    profile = (
        "conservative" if (has_bonds and not has_stocks)
        else "aggressive" if (has_stocks and not has_bonds)
        else "mixed"
    )

    unrealized = sum(v["qty"] * v["avg_price"] for v in positions.values() if v["qty"] > 0)
    pnl = sell - buy + income + repayment - fees + unrealized

    return {
        "pnl": round(pnl, 2),
        "buy_total": round(buy, 2),
        "sell_total": round(sell, 2),
        "income_total": round(income, 2),
        "repayment_total": round(repayment, 2),
        "nkd_paid_total": round(nkd_paid_total, 2),
        "fee_total": round(fees, 2),
        "top3_positions": top3,
        "operation_counts": op_counts,
        "turnover_ratio": round((buy + sell) / portfolio_size, 2),
        "portfolio_profile": profile,
    }
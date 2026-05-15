import json
import os
import requests
from dotenv import load_dotenv

load_dotenv()

LLM_ENDPOINT = os.getenv("LLM_ENDPOINT", "http://localhost:11434/v1/chat/completions")
LLM_MODEL    = os.getenv("LLM_MODEL", "llama3")
LLM_API_KEY  = os.getenv("LLM_API_KEY", "none")


# ─────────────────────────────────────────
# ЧАСТЬ 1: КЛАССИФИКАЦИЯ OPERATION.CALCULATION
# ─────────────────────────────────────────

def classify_calculation(trade: dict) -> str:
    """
    CALCULATION — системный тип, объединяющий COUPON, DIVIDEND, REPAYMENT.
    Реальный контракт имеет отдельные типы COUPON и DIVIDEND,
    но CALCULATION встречается когда источник не может их различить.

    Алгоритм:
    1. nkd > 0 → COUPON (облигационный купон)
    2. preferredType актива = BOND → скорее всего COUPON или REPAYMENT
    3. иначе → DIVIDEND
    """
    nkd     = trade.get("nkd")
    money   = trade.get("moneyAmount") or 0.0
    price   = trade.get("price") or 0.0
    qty     = trade.get("quantity") or 0

    # Проверяем тип бумаги из shareAliases
    aliases = trade.get("shareAliases", [])
    preferred_type = aliases[0].get("preferredType", "") if aliases else ""

    if nkd is not None and float(nkd) > 0:
        return "COUPON"

    # Погашение: moneyAmount близок к facevalue × quantity
    facevalue = trade.get("facevalue")
    if facevalue and qty:
        if abs(money - float(facevalue) * float(qty)) < 1.0:
            return "REPAYMENT"

    if preferred_type == "BOND":
        return "COUPON"

    return "DIVIDEND"


# ─────────────────────────────────────────
# ЧАСТЬ 2: РАСЧЁТ МЕТРИК
# ─────────────────────────────────────────

def get_ticker(trade: dict) -> str:
    """Извлекаем тикер из shareAliases (реальная структура контракта)."""
    aliases = trade.get("shareAliases", [])
    if aliases:
        return aliases[0].get("ticker") or aliases[0].get("isin") or "UNKNOWN"
    return "UNKNOWN"


def get_preferred_type(trade: dict) -> str:
    aliases = trade.get("shareAliases", [])
    if aliases:
        return aliases[0].get("preferredType", "")
    return ""


def calculate_metrics(transactions: list) -> dict:
    """
    Ключевые правила из контракта:
    - BUY/SELL: объём = price × quantity (moneyAmount у них null)
    - COUPON/DIVIDEND/CALCULATION: доход из moneyAmount
    - perOne=True (дефолт): nkd указан на 1 бумагу → умножаем на quantity
    - perOne=False: nkd уже общая сумма
    - REPAYMENT/AMORTIZATION: возврат капитала, не доход
    - fee учитываем в расходах
    """
    buy_total        = 0.0
    sell_total       = 0.0
    income_total     = 0.0
    repayment_total  = 0.0
    fee_total        = 0.0
    position_weights: dict[str, float] = {}
    op_counts:        dict[str, int]   = {}

    for t in transactions:
        op     = t.get("operation", "UNKNOWN")
        ticker = get_ticker(t)
        price  = float(t.get("price") or 0)
        qty    = float(t.get("quantity") or 0)
        money  = float(t.get("moneyAmount") or 0)
        fee    = float(t.get("fee") or 0)
        nkd    = t.get("nkd")

        op_counts[op] = op_counts.get(op, 0) + 1
        fee_total += fee

        if op == "BUY":
            amt = price * qty
            buy_total += amt
            position_weights[ticker] = position_weights.get(ticker, 0) + amt

        elif op == "SELL":
            amt = price * qty
            sell_total += amt
            position_weights[ticker] = position_weights.get(ticker, 0) - amt

        elif op in ("COUPON", "DIVIDEND", "INCOME", "AMORTIZATION"):
            # Прямые типы из контракта — обрабатываем напрямую
            if op in ("COUPON", "AMORTIZATION") and nkd is not None:
                per_one = t.get("perOne", True)
                coupon = float(nkd) * qty if per_one else float(nkd)
                income_total += coupon
            else:
                income_total += money

        elif op == "REPAYMENT":
            # Возврат номинала — не доход
            repayment_total += money

        elif op == "CALCULATION":
            # Системный тип — классифицируем
            kind = classify_calculation(t)
            if kind == "COUPON":
                per_one = t.get("perOne", True)
                nkd_val = float(nkd) if nkd is not None else 0
                income_total += nkd_val * qty if per_one else nkd_val
            elif kind == "DIVIDEND":
                income_total += money
            elif kind == "REPAYMENT":
                repayment_total += money

        elif op in ("DEPOSIT", "INCOME"):
            income_total += money

        elif op in ("WITHDRAW", "LOSS"):
            pass  # расходы, не включаем в P&L портфеля

    # P&L = продажи - покупки + доход - комиссии
    pnl = sell_total - buy_total + income_total - fee_total

    open_pos = {k: v for k, v in position_weights.items() if v > 0}
    top3     = sorted(open_pos.items(), key=lambda x: x[1], reverse=True)[:3]

    portfolio_size = sum(open_pos.values()) or 1.0
    turnover = (buy_total + sell_total) / portfolio_size

    # Профиль портфеля по типу бумаг
    has_bonds  = any(get_preferred_type(t) == "BOND"  for t in transactions)
    has_stocks = any(get_preferred_type(t) == "STOCK" for t in transactions)
    profile = ("conservative" if has_bonds and not has_stocks
               else "aggressive" if has_stocks and not has_bonds
               else "mixed")

    return {
        "pnl":              round(pnl, 2),
        "buy_total":        round(buy_total, 2),
        "sell_total":       round(sell_total, 2),
        "income_total":     round(income_total, 2),
        "repayment_total":  round(repayment_total, 2),
        "fee_total":        round(fee_total, 2),
        "top3_positions":   top3,
        "operation_counts": op_counts,
        "turnover_ratio":   round(turnover, 2),
        "portfolio_profile": profile,
    }


# ─────────────────────────────────────────
# ЧАСТЬ 3: ФОРМИРОВАНИЕ ПРОМПТА
# ─────────────────────────────────────────

def build_prompt(metrics: dict) -> str:
    with open("prompts/v2.txt", encoding="utf-8") as f:
        template = f.read()

    top3_str = ", ".join(f"{t[0]}: {t[1]:,.0f}₽" for t in metrics["top3_positions"]) or "нет открытых позиций"
    op_str   = ", ".join(f"{k}: {v}" for k, v in metrics["operation_counts"].items())

    return template.format(
        profile        = metrics["portfolio_profile"],
        pnl            = f"{metrics['pnl']:,.2f}",
        buy_total      = f"{metrics['buy_total']:,.2f}",
        sell_total     = f"{metrics['sell_total']:,.2f}",
        income_total   = f"{metrics['income_total']:,.2f}",
        turnover_ratio = metrics["turnover_ratio"],
        top3           = top3_str,
        op_counts      = op_str,
    )


# ─────────────────────────────────────────
# ЧАСТЬ 4: ВЫЗОВ LLM
# ─────────────────────────────────────────
def call_llm(prompt: str) -> str:
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {LLM_API_KEY}",
    }
    payload = {
        "model": LLM_MODEL,
        "messages": [
            {
                "role": "system",
                "content": "Ты финансовый аналитик. Отвечай только на русском языке. Никаких размышлений вслух. Только готовый ответ в указанном формате."
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        "temperature": 0.1,
        "max_tokens": 2000,
        "chat_template_kwargs": {"thinking": False},
    }
    try:
        resp = requests.post(LLM_ENDPOINT, headers=headers, json=payload, timeout=60)
        resp.raise_for_status()
        data = resp.json()

        choices = data.get("choices", [])
        if not choices:
            return "[Ошибка: пустой choices]"

        message = choices[0].get("message", {})
        content = message.get("content")
        reasoning = message.get("reasoning", "") or ""

        if content and content.strip():
            return content.strip()

        # Ищем "Главный вывод:" в reasoning — последнее вхождение
        if reasoning:
            marker = "Главный вывод:"
            idx = reasoning.rfind(marker)
            if idx != -1:
                return reasoning[idx:].strip()

        return "[Модель не вернула ответ]"

    except requests.exceptions.ConnectionError:
        return "[LLM недоступна: проверь endpoint в .env]"
    except Exception as e:
        return f"[Ошибка LLM: {e}]"


# ─────────────────────────────────────────
# ЧАСТЬ 5: ОСНОВНОЙ ПАЙПЛАЙН
# ─────────────────────────────────────────

def run_pipeline(json_path: str, save_output: bool = True) -> str:
    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)

    name         = data.get("portfolioName", "Портфель")
    # Реальный контракт: поле называется transactions
    transactions = data.get("transactions", data.get("trades", []))

    metrics = calculate_metrics(transactions)
    prompt  = build_prompt(metrics)
    insight = call_llm(prompt)

    out_path = json_path.replace(".json", "_out.txt")
    if save_output:
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(f"Портфель: {name}\n")
            f.write("=" * 50 + "\n")
            f.write("МЕТРИКИ:\n")
            f.write(json.dumps(metrics, ensure_ascii=False, indent=2))
            f.write("\n\nИНСАЙТ LLM:\n")
            f.write(insight)

    print(f"\n{'='*50}")
    print(f"Портфель: {name}")
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print(f"\nИнсайт:\n{insight}")
    return insight


def run_all():
    for path in [
        "examples/conservative.json",
        "examples/aggressive.json",
        "examples/mixed.json",
    ]:
        run_pipeline(path)


if __name__ == "__main__":
    run_all()
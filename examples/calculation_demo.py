import json
import sys
sys.path.insert(0, "..")
from calculator import classify_calculation, calc_coupon_income

with open("calculation_demo.json", encoding="utf-8") as f:
    data = json.load(f)

print("Демонстрация классификации Operation.CALCULATION")
print("=" * 60)

income_if_naive = 0.0
income_correct  = 0.0
repayment       = 0.0

for t in data["transactions"]:
    kind = classify_calculation(t)
    money = float(t.get("moneyAmount") or 0)

    # Наивный подход: всё считаем доходом
    income_if_naive += money

    # Правильный подход
    if kind == "COUPON":
        earned = calc_coupon_income(t)
        income_correct += earned
        result_str = f"income += {earned} ₽  (купонный доход)"
    elif kind == "DIVIDEND":
        income_correct += money
        result_str = f"income += {money} ₽  (дивиденд)"
    elif kind == "REPAYMENT":
        repayment += money
        result_str = f"repayment += {money} ₽  (возврат номинала, НЕ доход)"

    print(f"\nТикер:        {t['shareAliases'][0]['ticker']}")
    print(f"Комментарий:  {t.get('_case', '')[:60]}")
    print(f"Классификация: {kind}")
    print(f"Результат:    {result_str}")

print("\n" + "=" * 60)
print("ИТОГ — в чём разница подходов:")
print(f"  Наивный (всё = доход):   income = {income_if_naive} ₽")
print(f"  Правильный:              income = {income_correct} ₽,  repayment = {repayment} ₽")
print(f"  Ошибка наивного:         +{income_if_naive - income_correct} ₽  (погашение посчитано как прибыль)")
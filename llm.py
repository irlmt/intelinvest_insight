import re
import os
import requests
from dotenv import load_dotenv

load_dotenv()

ENDPOINT = os.getenv("LLM_ENDPOINT")
MODEL    = os.getenv("LLM_MODEL")
API_KEY  = os.getenv("LLM_API_KEY", "none")

if not ENDPOINT or not MODEL:
    raise ValueError("LLM_ENDPOINT и LLM_MODEL должны быть заданы в .env")

LABELS = ("Главный вывод:", "Предупреждение:", "Совет:", "Дополнительно:")


def _clean(text):
    idx = text.find("Главный вывод:")
    if idx == -1:
        return text.strip()
    text = text[idx:]
    result = {}
    for line in text.splitlines():
        line = re.sub(r'\*+', '', line).strip()
        for label in LABELS:
            if line.startswith(label) and label not in result:
                result[label] = line
                break
    return "\n".join(result[l] for l in LABELS if l in result)


def _check_conservative_violation(insight, profile):
    if profile != "conservative":
        return False
    forbidden = ["купить акци", "перейти в акци", "рассмотреть акци", 
                 "добавить акци", "вложить в акци", "диверсификац в акци"]
    return any(w in insight.lower() for w in forbidden)

def build_prompt(metrics):
    with open("prompts/v3.txt", encoding="utf-8") as f:
        template = f.read()
    top3 = ", ".join(f"{t[0]}: {t[1]:,.0f}₽" for t in metrics["top3_positions"]) or "нет открытых позиций"
    ops  = ", ".join(f"{k}: {v}" for k, v in metrics["operation_counts"].items())
    return template.format(
        profile=metrics["portfolio_profile"],
        pnl=f"{metrics['pnl']:,.2f}",
        buy_total=f"{metrics['buy_total']:,.2f}",
        sell_total=f"{metrics['sell_total']:,.2f}",
        income_total=f"{metrics['income_total']:,.2f}",
        turnover_ratio=metrics["turnover_ratio"],
        top3=top3,
        op_counts=ops,
    )

def call_llm(prompt):
    try:
        resp = requests.post(
            ENDPOINT,
            headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
            json={
                "model": MODEL,
                "messages": [
                    {"role": "system", "content": "You are a financial analyst. Reply strictly in Russian. Output only the final answer in the requested format. No thinking, no explanations, no extra text."},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.1,
                "max_tokens": 4000,
                "chat_template_kwargs": {"thinking": False},
            },
            timeout=120,
        )
        resp.raise_for_status()
        msg = resp.json()["choices"][0]["message"]
        raw = msg.get("content") or msg.get("reasoning") or ""
        return _clean(raw)
    except requests.exceptions.ConnectionError:
        return "[LLM недоступна]"
    except Exception as e:
        return f"[Ошибка: {e}]"
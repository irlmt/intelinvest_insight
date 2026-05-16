import re
import os
import requests
from dotenv import load_dotenv

load_dotenv()

ENDPOINT = os.getenv("LLM_ENDPOINT")
MODEL    = os.getenv("LLM_MODEL")
# для локальных моделей без авторизации можно оставить пустым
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

def build_prompt(metrics):
    with open("prompts/v2.txt", encoding="utf-8") as f:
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
                    {
                        "role": "system",
                        "content": "Ты финансовый аналитик. Отвечай только на русском. Только готовый ответ, без размышлений. Каждый пункт ровно одно предложение."
                    },
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.1,
                "max_tokens": 4000,
                # chat_template_kwargs и thinking — специфика локальной модели,
                # игнорируется если модель не поддерживает
                "chat_template_kwargs": {"thinking": False},
            },
            timeout=120,
        )
        resp.raise_for_status()
        msg = resp.json()["choices"][0]["message"]
        # content — стандартное поле, reasoning — fallback для локальных моделей
        # которые возвращают цепочку рассуждений в отдельном поле
        # raw = msg.get("content") or msg.get("reasoning") or ""
        # if not raw:
        #     print(f"[LLM] пустой ответ, полное сообщение: {msg}")
        #     return "[LLM вернула пустой ответ]"
        # return _clean(raw)
        raw = msg.get("content") or msg.get("reasoning") or ""
        # print(f"[DEBUG RAW]: {repr(raw[:300])}")    

        # модель пишет thinking вместо ответа — ищем финальный блок
        if "Главный вывод:" not in raw:
            for marker in ["Главный вывод:", "главный вывод:"]:
                idx = raw.find(marker)
                if idx != -1:
                    raw = raw[idx:]
                    break
            else:
                return "[LLM вернула только thinking без финального ответа]"

        return _clean(raw)
        
    except requests.exceptions.ConnectionError:
        return "[LLM недоступна]"
    except Exception as e:
        return f"[Ошибка: {e}]"
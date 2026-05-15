import requests
import os
from dotenv import load_dotenv

load_dotenv()

ENDPOINT = os.getenv("LLM_ENDPOINT")
MODEL    = os.getenv("LLM_MODEL")
API_KEY  = os.getenv("LLM_API_KEY")

def chat(user_message: str, system: str = None):
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": user_message})

    resp = requests.post(
        ENDPOINT,
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={
            "model": MODEL,
            "messages": messages,
            "temperature": 0.1,
            "max_tokens": 2000,
            "chat_template_kwargs": {"thinking": False},
        },
        timeout=60,
    )
    data = resp.json()
    msg = data["choices"][0]["message"]
    content  = msg.get("content") or ""
    reasoning = msg.get("reasoning") or ""
    return content.strip() if content.strip() else reasoning.strip()

# ── Тесты ──────────────────────────────────────────
print("=== ТЕСТ 1: просто вопрос ===")
print(chat("Сколько будет 2+2? Ответь одним словом."))

print("\n=== ТЕСТ 2: с системным промптом ===")
print(chat(
    user_message="Опиши мой портфель: куплено ОФЗ на 10000 руб, купонный доход 200 руб.",
    system="Ты финансовый аналитик. Отвечай только на русском. Без markdown."
))

print("\n=== ТЕСТ 3: строгий формат ===")
print(chat(
    user_message="""Портфель: ОФЗ на 10000 руб, доход 200 руб, убыток -9800 руб.
Ответь строго в формате:
Вывод: [одно предложение]
Риск: [одно предложение]"""
))
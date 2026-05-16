import json
from calculator import calculate_metrics
from llm import build_prompt, call_llm

def run_pipeline(json_path, save_output=True):
    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)

    # portfolioName убран из контракта, используем имя файла как fallback
    name = json_path.split("/")[-1].replace(".json", "")
    transactions = data.get("transactions", [])

    if not transactions:
        print(f"[{name}] нет транзакций, пропускаем")
        return None

    metrics = calculate_metrics(transactions)
    prompt = build_prompt(metrics)
    insight = call_llm(prompt)

    print(f"\n{'='*50}\nПортфель: {name}")
    # print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print(f"\nИнсайт:\n{insight}")

    if save_output:
        out = json_path.replace(".json", "_out.txt")
        with open(out, "w", encoding="utf-8") as f:
            f.write(f"Портфель: {name}\n{'='*50}\n")
            f.write("МЕТРИКИ:\n")
            f.write(json.dumps(metrics, ensure_ascii=False, indent=2))
            f.write(f"\n\nИНСАЙТ LLM:\n{insight}")

    return insight
import time

def run_all():
    for path in ["examples/conservative.json", "examples/aggressive.json", "examples/mixed.json", "examples/extended.json" ]:
        run_pipeline(path)
        time.sleep(10)

if __name__ == "__main__":
    run_all()
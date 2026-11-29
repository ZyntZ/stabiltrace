#!/usr/bin/env sh
# Полная проверка проекта одной командой: тесты, сверка с эталонами, подготовка образцов, пакет расчёта.
set -e
cd "$(dirname "$0")/.."

echo "== 1/4 тесты"
python -m pytest -q

echo "== 2/4 сверка с эталонами, посчитанными в R"
python scripts/verify_all_references.py

echo "== 3/4 подготовка повторных инъекций"
python scripts/utility_benchmark.py > /dev/null && echo "ok"

echo "== 4/4 пакет расчёта и повторный прогон"
python -m stabiltrace --input prototype/data/synthetic_linear.csv --context prototype/data/synthetic_context.json --spec 95 --out /tmp/stabiltrace_check > /dev/null
echo "отчёт: /tmp/stabiltrace_check.html"

echo "все проверки пройдены"

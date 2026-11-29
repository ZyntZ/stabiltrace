# Примеры вывода

`synthetic_demo.html` и `synthetic_demo.json` — отчёт и паспорт расчёта, которые инструмент выдаёт на синтетических данных из `prototype/data/synthetic_linear.csv`. Их не нужно генерировать, достаточно открыть HTML в браузере: видно, как выглядит результат и что попадает в паспорт.

Пересобрать самому:

```sh
python -m pip install -e ".[test]"
cd prototype
python -m stabiltrace --input data/synthetic_linear.csv --context data/synthetic_context.json --spec 95 --out ../examples/synthetic_demo
```

Данные синтетические. Ни один результат здесь не является оценкой реального препарата.

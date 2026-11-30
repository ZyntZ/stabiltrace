# Мутационная кампания

Кампания отвечает на вопрос, который обычно задают к тестам: падают ли они, если испортить код. Ошибки вносятся не в тесты, а в исходник: скрипт `scripts/mutation_campaign.py` копирует `prototype`, по очереди подставляет одну изменённую строку в `stabiltrace/engine.py` из `qa/mutation_definitions.json` и прогоняет `tests/test_engine.py`, `tests/test_audit_regressions.py`, `tests/test_risk_scenarios.py`. Кампания считается пройденной, если каждая мутация обнаружена падением тестов.

Запуск:

```
python scripts/mutation_campaign.py
```

Машиночитаемый результат — `qa/mutation_campaign.json`, логи прогонов пишутся заново командой `python scripts/mutation_campaign.py` и в репозиторий не коммитятся. Ниже снимок последнего прогона (6 мутаций, обнаружено 6).

| Мутация в `engine.py` | Результат | Последние строки лога |
|---|---|---|
| `one_sided_alpha` | обнаружена | `FAILED tests/test_audit_regressions.py::test_published_external_reference[pavcnik2024_sugammadex_upright]; 31 failed, 134 passed in 8.67s` |
| `pooling_threshold_loosened` | обнаружена | `FAILED tests/test_audit_regressions.py::test_published_external_reference[pavcnik2024_docetaxel_inverted]; 3 failed, 162 passed in 8.61s` |
| `degenerate_check_removed` | обнаружена | `FAILED tests/test_audit_regressions.py::test_degenerate_no_numeric_crossing[100000000.0]; 4 failed, 161 passed, 2 warnings in 8.66s` |
| `direction_sign_flipped` | обнаружена | `FAILED tests/test_risk_scenarios.py::test_challenge_goes_to_review - Assertio...; 32 failed, 133 passed in 8.58s` |
| `independence_gate_removed` | обнаружена | `FAILED tests/test_engine.py::test_independence_not_assumed - AssertionError: ...; 1 failed, 164 passed in 7.92s` |
| `out_of_spec_diagnostic_removed` | обнаружена | `FAILED tests/test_risk_scenarios.py::test_observed_out_of_spec_forces_review; 1 failed, 164 passed in 8.11s` |

Что именно ломается в каждой мутации:

- `one_sided_alpha` — односторонний квантиль 95 % заменён двусторонним: граница становится шире, срок годности длиннее, чем допускает ICH Q1E;
- `pooling_threshold_loosened` — порог объединения серий поднят с 0,25 до 0,5: объединение выбирается чаще, ложная общность наклона перестаёт отсекаться;
- `degenerate_check_removed` — снят контроль вырожденной остаточной дисперсии: на почти идеальных данных выдаётся численный срок вместо отказа;
- `direction_sign_flipped` — знак направления спецификации перевёрнут: для убывающего показателя ищется пересечение сверху;
- `independence_gate_removed` — снят отказ по неподтверждённой независимости наблюдений;
- `out_of_spec_diagnostic_removed` — снята диагностика выхода наблюдения за спецификацию.

Шестая мутация в первой версии кампании выжила: ветвь диагностики `OBSERVED_OUT_OF_SPEC` тестами не проверялась. Добавлен тест `test_observed_out_of_spec_forces_review`, после чего кампания даёт 6/6. Это и есть польза кампании: она находит не ошибки в коде, а места, где тесты ничего не утверждают.

## Воспроизведение приложенного прогона

Кампания прогоняет три модуля (`test_engine.py`, `test_audit_regressions.py`, `test_risk_scenarios.py`) и не включает тесты пакета и интерфейса. Собственный прогон даёт те же шесть обнаружений и те же суммы упавших проверок; различается только время выполнения. Время в таблице — снимок конкретной машины, сравнивать нужно признак обнаружения.

Ограничение: кампания покрывает отбор модели, расчёт границы и отказы в `engine.py`. Подготовка образцов (`samples.py`), пакет расчёта (`bundle.py`) и локальный интерфейс (`app.py`) мутациями не покрыты — для них есть отдельные тесты, но не мутационная оценка.

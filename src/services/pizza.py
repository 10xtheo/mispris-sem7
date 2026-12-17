from decimal import Decimal

from src.core.errors import BusinessRuleError


def check_pizza(nodes, values, topping):
    """Проверяем состав одной пиццы до масштабирования на партию."""
    lines = [row for row in nodes if row["lvl"] == 1]

    def require(numbers, label, expected=None):
        matching = [r for r in lines if r["component_number"] in numbers]
        if len(matching) != 1 or (expected is not None and matching[0]["norm"] != expected):
            raise BusinessRuleError(
                f"Проверьте рецептуру. Для позиции «{label}» нужна одна подходящая норма."
            )

    require({"SF-001"}, "Тесто")
    require({"SF-002"}, "Соус")
    require({"RM-010"}, "Моцарелла", Decimal(str(values["cheese_g"])) / 1000)
    require({"PK-001", "PK-CONF-35"}, "Коробка", 1)
    expected_box = {30: "PK-001", 35: "PK-CONF-35"}.get(Decimal(str(values["diameter"])))
    if not expected_box:
        raise BusinessRuleError("Нет упаковки для выбранного диаметра.")
    require({expected_box}, "Коробка по диаметру")
    require({"RM-021", "RM-030"}, "Добавка")
    expected_topping = {"basil": "RM-030", "chili": "RM-021"}.get(topping)
    require({expected_topping}, "Выбранная добавка")

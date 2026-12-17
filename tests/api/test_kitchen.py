from sqlmodel import select

from data.seed import seed
from src.models.configuration import ClassConfigurationParameter
from src.models.items import Item
from src.models.parameters import Parameter


def test_kitchen(client, session):
    seed(session)
    small = client.get("/")
    assert small.status_code == 200
    assert "4,55 г" in small.text and "130 г" in small.text
    assert "Халапеньо" in small.text.split('id="result"')[0]
    assert "Халапеньо" not in small.text.split('id="result"')[1]
    large = session.exec(select(Item.id).where(Item.number == "PZ-CONF-35")).one()
    batch = client.get("/", params={"item": large, "qty": 3})
    assert batch.status_code == 200
    assert "480 г" in batch.text and "Халапеньо" in batch.text
    assert "Коробка для пиццы 35 см" in batch.text
    assert "Коробка для пиццы 30 см" not in batch.text
    for qty in ("0", "-1", "1.5", "100000", "abc"):
        assert client.get("/", params={"qty": qty}).status_code == 422
    assert client.get("/?item=999999").status_code == 422

def test_recipe_editor_and_missing_norm(client, session):
    seed(session)
    page = client.get("/recipes")
    assert page.status_code == 200 and "Диаметр 35 см" in page.text
    template = session.exec(select(Item.id).where(Item.number == "PZ-CONF")).one()
    variant = session.exec(select(Item.id).where(Item.number == "PZ-CONF-30")).one()
    values = client.get(f"/api/configuration/items/{variant}/variant").json()["values"]
    values["cheese_g"] = 145
    result = client.post(f"/api/configured-bom/items/{template}/preview", json={"values": values})
    assert result.status_code >= 400 and "Моцарелла" in result.text
    functions = client.get("/api/configured-bom/functions").json()
    rule = next(f for f in functions if f["code"] == "cheese130")
    rule["conjunctions"][0][0]["value_number"] = 145
    rule.pop("id")
    rule.update(code="cheese145", name="Сыр 145 г")
    saved = client.post("/api/configured-bom/functions", json=rule)
    assert saved.status_code == 201
    cheese = session.exec(select(Item.id).where(Item.number == "RM-010")).one()
    added = client.post(f"/api/configured-bom/items/{template}/positions", json={
        "component_item_id": cheese, "quantity": "0.145", "function_id": saved.json()["id"],
    })
    assert added.status_code == 201
    result = client.post(f"/api/configured-bom/items/{template}/preview", json={"values": values})
    assert result.status_code == 200
    assert "130 г" in client.get("/").text


def test_invalid_edits_roll_back(client, session):
    seed(session)
    variant = session.exec(select(Item.id).where(Item.number == "PZ-CONF-30")).one()
    root = "/api/configured-bom"
    url = f"{root}/items/{variant}/specification"
    result = client.get(url).json()
    template = result["source_item_id"]
    cheese = next(n for n in result["nodes"] if n["component_number"] == "RM-010")
    deleted = client.delete(f"{root}/items/{template}/positions/{cheese['bom_id']}")
    assert deleted.status_code == 409
    assert client.get(url).status_code == 200
    rule_url = f"{root}/functions/{cheese['function_id']}"
    data = client.get(rule_url).json()
    data.pop("id")
    data["conjunctions"] = []
    assert client.put(rule_url, json=data).status_code == 409
    assert client.get(rule_url).json()["conjunctions"]
    values = client.get(f"/api/configuration/items/{variant}/variant").json()["values"]
    values["cheese_g"] = 147
    response = client.post(f"/api/configuration/items/{template}/variants",
                           json={"name": "Проверка", "number": "BAD147", "values": values})
    assert response.status_code == 400
    assert not session.exec(select(Item).where(Item.number == "BAD147")).first()


def test_pizza_reports_missing_optional_topping_as_domain_error(client, session):
    seed(session)
    template = session.exec(select(Item.id).where(Item.number == "PZ-CONF")).one()
    topping = session.exec(select(Parameter.id).where(Parameter.code == "topping")).one()
    setting = session.exec(select(ClassConfigurationParameter).where(
        ClassConfigurationParameter.parameter_id == topping
    )).one()
    setting.required = False
    session.flush()
    reply = client.post(f"/api/configured-bom/items/{template}/preview",
                        json={"values": {"diameter": 30, "cheese_g": 130}})
    assert reply.status_code == 400
    assert "диаметр, масса сыра и добавка" in reply.json()["detail"]

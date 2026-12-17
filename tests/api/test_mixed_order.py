from sqlmodel import select

from data.seed import seed
from src.models.items import Item


def test_mixed_order_combines_ingredients_and_keeps_boxes_separate(client, session):
    seed(session)
    small, large = session.exec(select(Item.id).where(
        Item.number.in_(["PZ-CONF-30", "PZ-CONF-35"])
    ).order_by(Item.number)).all()
    params = {f"qty_{small}": "2", f"qty_{large}": "3", "mode": "ready"}
    ready = client.get("/order", params=params)
    assert ready.status_code == 200
    assert ready.text.count("740 г") == 1
    assert "Тесто для пиццы" in ready.text
    assert "Мука пшеничная" not in ready.text
    for diameter, count in [(30, 2), (35, 3)]:
        assert f"Коробка для пиццы {diameter} см</label></td><td class=\"total\">{count} шт" in ready.text
    raw = client.get("/order", params={**params, "mode": "raw"})
    assert raw.status_code == 200
    assert "Мука пшеничная" in raw.text and "740 г" in raw.text
    assert "Тесто для пиццы" not in raw.text
    for invalid in ("-1", "1.5", "100000"):
        error = client.get("/order", params={**params, f"qty_{small}": invalid})
        assert error.status_code == 422 and 'id="order-totals"' not in error.text
    assert client.get("/order?mode=ready").status_code == 422
    assert client.get("/order", params={**params, "qty_987654": "1"}).status_code == 422
    for query in (
        [(f"qty_{small}", "2")],
        [(f"qty_{small}", "2"), ("mode", "other")],
        [*params.items(), ("mode", "raw")],
        [*params.items(), (f"qty_{small}", "1")],
    ):
        error = client.get("/order", params=query)
        assert error.status_code == 422 and 'id="order-totals"' not in error.text

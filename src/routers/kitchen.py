from decimal import Decimal
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlmodel import select

from src.core.errors import DomainError
from src.database.database import get_session
from src.models.items import Item
from src.models.configuration import ItemConfiguration, VariantParameterValue
from src.models.parameters import Parameter
from src.models.enums import EnumValue
from src.routers.configured_bom import get_service

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).parent.parent / "templates")


def amount(value, unit):
    if unit in ("кг", "л") and value < 1:
        value *= 1000
        unit = {"кг": "г", "л": "мл"}[unit]
    return f"{value.normalize():f}".replace(".", ",") + " " + (unit or "")


templates.env.filters["amount"] = amount


def menu_labels(session, variants):
    """Получаем параметры всего меню без отдельного запроса для каждой пиццы."""
    values = {v.id: {} for v in variants}
    rows = session.exec(select(VariantParameterValue.item_id, Parameter.code,
                               VariantParameterValue.value)
                        .join(Parameter, Parameter.id == VariantParameterValue.parameter_id)
                        .where(VariantParameterValue.item_id.in_(list(values))))
    for item_id, code, value in rows:
        values[item_id][code] = value
    ids = {row["topping"] for row in values.values() if "topping" in row}
    toppings = {v.id: v.name for v in session.exec(select(EnumValue).where(EnumValue.id.in_(ids)))}
    labels = {}
    for item in variants:
        row = values[item.id]
        parts = [toppings.get(row.get("topping"))]
        if "cheese_g" in row:
            parts.append(f'{row["cheese_g"]} г сыра')
        if "diameter" in row:
            parts.insert(0, f'{row["diameter"]} см')
        labels[item.id] = " · ".join(x for x in parts if x and x not in item.name) or item.number
    return labels


def kitchen_variants(session):
    return session.exec(select(Item).join(
        ItemConfiguration, Item.id == ItemConfiguration.item_id
    ).where(ItemConfiguration.kind == "variant").order_by(Item.number)).all()


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def kitchen(request: Request, item: str = "", qty: str = "1", session=Depends(get_session)):
    variants = kitchen_variants(session)
    selected = next((v for v in variants if str(v.id) == item), None)
    if not item and variants:
        selected = variants[0]
    details = []
    result = error = None
    if not selected:
        error = "Вариант не найден. Выберите блюдо из списка."
    elif not qty.isascii() or not qty.isdecimal() or len(qty) > 5 or int(qty) < 1:
        error = "Введите целое количество от 1 до 99 999."
    else:
        try:
            service = get_service(session)
            result = service.build(selected.id, Decimal(qty))
            details = service.variant_document(selected.id)["parameter_details"]
        except DomainError as exc:
            error = exc.detail
    return templates.TemplateResponse(request=request, name="kitchen.html", context={
        "labels": menu_labels(session, variants), "details": details, "variants": variants, "selected": selected, "qty": qty, "result": result, "error": error,
    }, status_code=422 if error else 200)

def merge_quantities(rows):
    totals = {}
    for row in rows:
        key = (row["component_item_id"], row["base_unit_symbol"])
        if key not in totals:
            totals[key] = row.copy()
        else:
            totals[key]["total_quantity"] += row["total_quantity"]
    return sorted(totals.values(), key=lambda row: row["component_name"].casefold())


@router.get("/order", response_class=HTMLResponse, include_in_schema=False)
def order(request: Request, session=Depends(get_session)):
    variants = kitchen_variants(session)
    menu = {f"qty_{item.id}": item for item in variants}
    quantities = {}
    selected = []
    errors = {}
    message = None
    ready = raw = None
    modes = request.query_params.getlist("mode")
    mode = "raw" if modes == ["raw"] else "ready"
    if modes or any(key.startswith("qty_") for key in request.query_params):
        if modes not in (["ready"], ["raw"]):
            message = "Выберите один способ приготовления и пересчитайте заказ."
        for key, quantity in request.query_params.multi_items():
            if not key.startswith("qty_"):
                continue
            if key not in menu:
                message = "Одно из блюд больше недоступно. Проверьте заказ и пересчитайте."
                continue
            if key in quantities:
                errors[key] = "Укажите одно количество."
                continue
            quantities[key] = quantity
            if quantity == "":
                continue
            if not quantity.isascii() or not quantity.isdecimal() or len(quantity) > 5:
                errors[key] = "Введите целое число от 0 до 99 999."
            elif int(quantity):
                selected.append((menu[key], int(quantity)))
        if not (errors or message):
            if not selected:
                message = "Укажите количество хотя бы для одной пиццы."
            else:
                service = get_service(session)
                now = datetime.now(timezone.utc)
                try:
                    results = [service.build(item.id, Decimal(qty), at=now)
                               for item, qty in selected]
                except DomainError as exc:
                    message = f"Список не рассчитан. {exc.detail}"
                else:
                    ready = merge_quantities(row for result in results for row in result["nodes"]
                                             if row["lvl"] == 1)
                    raw = merge_quantities(row for result in results for row in result["norms"])
    return templates.TemplateResponse(request=request, name="order.html", context={
        "menu": menu, "labels": menu_labels(session, variants), "quantities": quantities,
        "selected": selected, "errors": errors, "message": message,
        "rows": raw if mode == "raw" else ready, "mode": mode,
    }, status_code=422 if errors or message else 200)


@router.get("/recipes", response_class=HTMLResponse, include_in_schema=False)
def recipes(request: Request, variant: str = "", session=Depends(get_session)):
    from src.models.bom import ItemBom
    from src.models.items import UnitQuantity
    from src.models.units import UnitSimple

    service = get_service(session)
    items = {i.id: i for i in session.exec(select(Item).order_by(Item.name))}
    template = next((i for i in items.values() if i.number == "PZ-CONF"), None)
    if template is None:
        return HTMLResponse("Загрузите учебные данные через scripts/run_course.py.", 404)
    units = {u.id: u.cond_symbol_1 for u in session.exec(select(UnitSimple))}
    measures = [{"id": u.id, "item": u.item_id, "symbol": units[u.unit_simple_id]}
                for u in session.exec(select(UnitQuantity).order_by(UnitQuantity.is_base.desc()))]
    params = service.config_params(template.id)
    for param in params:
        param["unit"] = units.get(param["unit_simple_id"], "")
        param["choices"] = [{"id": v.id, "name": v.name} for v in
                            service.repo.rows(EnumValue, enum_type_id=param["enum_type_id"])] if param["enum_type_id"] else []
    lines = session.exec(select(ItemBom).where(ItemBom.parent_item_id == template.id)
                         .order_by(ItemBom.order_number, ItemBom.id)).all()
    active = [r for r in lines if r.valid_to is None]
    variants = [items[v.item_id] for v in service.repo.rows(ItemConfiguration, template_id=template.id)]
    variants.sort(key=lambda item: item.number)
    selected = next((v for v in variants if str(v.id) == variant), None)
    visible = active
    error = None
    if variant:
        if selected is None:
            error = "Вариант не найден. Показана общая рецептура."
        else:
            try:
                result = service.build(selected.id)
                ids = {node["bom_id"] for node in result["nodes"] if node["lvl"] == 1}
                visible = [row for row in active if row.id in ids]
            except DomainError as exc:
                error = f"{exc.detail} Показана общая рецептура."
    history = sorted((r for r in lines if r.valid_to), key=lambda r: r.valid_to, reverse=True)
    symbols = {u["id"]: u["symbol"] for u in measures}
    functions = service.functions()
    return templates.TemplateResponse(request=request, name="recipes.html", context={
        "template": template, "items": items, "params": jsonable_encoder(params), "measures": measures,
        "cheese_id": next((p["parameter_id"] for p in params if p["code"] == "cheese_g"), None),
        "symbols": symbols, "rules": jsonable_encoder(functions), "names": {f["id"]: f["name"] for f in functions},
        "lines": active, "history": history, "visible": visible, "variants": variants,
        "selected": selected if not error else None, "filter_error": error,
    })

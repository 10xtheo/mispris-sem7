const $ = selector => document.querySelector(selector);
const root = "/api/configured-bom";
const positions = root + "/items/" + templateId + "/positions";
const functionsUrl = root + "/functions";
const ops = {eq:"=", ne:"≠", lt:"<", le:"≤", gt:">", ge:"≥"};
const byId = (rows,id) => rows.find(row=>row.id===Number(id));
const parameter = id => params.find(p=>p.parameter_id===Number(id));

async function request(url,method,body) {
    const response = await fetch(url,{method,headers:{"Content-Type":"application/json"},
        body: JSON.stringify(body)});
    if(response.status===204) return;
    const data = await response.json().catch(()=>({}));
    if(!response.ok) {
        const detail = data.detail;
        if(typeof detail!=="string") throw Error("Проверьте значения полей и точность чисел.");
        if(detail.includes("целостности БД")) throw Error("Проверьте уникальность кода или сочетания компонента и условия.");
        throw Error(detail);
    }
    return data;
}

function openEditor(id, save, remove) {
    const dialog = $(id);
    const form = dialog.querySelector("form");
    const error = form.querySelector("[role=alert]");
    form.reset();
    form.querySelectorAll("[aria-invalid]").forEach(el=>el.removeAttribute("aria-invalid"));
    form.oninput=()=>error.textContent="";
    dialog.oncancel=event=>{
        if(form.hasAttribute("aria-busy")) event.preventDefault();
    };
    error.textContent="";
    async function run(action) {
        if(form.hasAttribute("aria-busy")) return;
        error.textContent="";
        const controls = [...form.querySelectorAll("button:enabled,input:enabled,select:enabled")];
        try {
            // Validate before disabling controls, otherwise reportValidity skips them.
            const pending = action();
            form.setAttribute("aria-busy","true");
            controls.forEach(control=>control.disabled=true);
            try {
                await pending;
            } finally {
                form.removeAttribute("aria-busy");
                controls.forEach(control=>control.disabled=false);
            }
        }
        catch(e) {
            error.textContent=e instanceof TypeError ? "Нет ответа сервера. Обновите страницу перед повторной записью." : e.message;
            if(id==="#variantDialog") {
                const name=/обозначени|артикул/i.test(e.message) ? "number"
                    : /моцарелл|сыр/i.test(e.message) ? "cheese_g"
                    : /диаметр/i.test(e.message) ? "diameter" : null;
                if(name) {
                    const field=form.elements.namedItem(name);
                    field.setAttribute("aria-invalid","true");
                    field.focus();
                }
            }
        }

    }
    form.onsubmit = event=>{event.preventDefault();run(save)};
    form.querySelector("[data-close]").onclick=()=>dialog.close();
    const del=form.querySelector("[data-remove]");
    if(del) {
        del.hidden=!remove;
        del.onclick=()=>{if(confirm("Удалить запись?")) run(remove)};
    }
    dialog.showModal();
    return {fields:form.elements, run};
}

async function change(url,id,body) {
    await request(url+(id?"/"+id:""),body?(id?"PUT":"POST"):"DELETE",body);
    const noun=url===positions?"Позиция":"Условие";
    rememberSave(body ? "Изменения сохранены" : noun + (url === positions ? " удалена" : " удалено"));
    location.reload();
}

function editLine(row={}) {
    const {fields:f}=openEditor("#lineDialog",()=>change(positions,row.id,{
        component_item_id:+f.component.value,quantity:f.quantity.value,for_quantity:f.batch.value,
        unit_quantity_id:+f.unit.value,function_id:+f.condition.value||null,
        order_number:row.order??lines.length+1,is_base:row.base??true,reason:f.reason.value||null
    }),row.id && (()=>change(positions,row.id)));
    function units(){
        f.unit.replaceChildren();
        for(const m of measures.filter(m=>m.item===+f.component.value))
            f.unit.add(new Option(m.symbol,m.id));
    }
    f.component.onchange=units;
    if(row.id) {
        for(const key of ["component","quantity","batch","condition"]) f[key].value=row[key]??"";
    }
    units();
    if(row.unit) f.unit.value=row.unit;
}

function button(label,action) {
    const b=document.createElement("button");
    b.type="button"; b.className="secondary"; b.textContent=label; b.onclick=action;
    return b;
}

function field(tag,name) {
    const el=document.createElement(tag);
    el.setAttribute("aria-label",name);
    el.required=true;
    return el;
}

function addPredicate(group,p={}) {
    const row=document.createElement("div");
    row.className="predicate";
    const key=field("select","Параметр"), op=field("select","Сравнение");
    for(const spec of params) key.add(new Option(spec.name+" "+spec.unit,spec.parameter_id));
    if(p.parameter_id) key.value=p.parameter_id;
    function values(initial={}) {
        const spec=parameter(key.value);
        const enumeration=spec.choices.length>0;
        op.replaceChildren();
        for(const [code,label] of Object.entries(ops))
            if(!enumeration || ["eq","ne"].includes(code)) op.add(new Option(label,code));
        op.value=initial.operator||"eq";
        const input=field(enumeration?"select":"input","Значение");
        if(enumeration) {
            for(const v of spec.choices) input.add(new Option(v.name,v.id));
            if(initial.enum_value_id) input.value=initial.enum_value_id;
        } else {
            input.type="number"; input.step="any"; input.value=initial.value_number??"";
        }
        const remove=button("×",()=>{
            if(group.querySelectorAll(".predicate").length>1) row.remove();
            else if($("#groups").children.length>1) group.remove();
        });
        remove.setAttribute("aria-label","Убрать условие");
        row.replaceChildren(key,op,input,remove);
        row.read=()=>({parameter_id:+key.value,operator:op.value,
            ...(enumeration?{enum_value_id:+input.value}:{value_number:input.value})});
    }
    key.onchange=()=>values();
    values(p);
    group.insertBefore(row,group.lastElementChild);
}

function addGroup(predicates=[{}]) {
    const group=document.createElement("fieldset");
    group.append(button("+ И",()=>addPredicate(group)));
    $("#groups").append(group);
    predicates.forEach(p=>addPredicate(group,p));
}

function editRule(rule={}) {
    const {fields:f}=openEditor("#ruleDialog",()=>change(functionsUrl,rule.id,{
        code:f.namedItem("code").value,name:f.namedItem("title").value,
        conjunctions:[...$("#groups").children].map(g=>[...g.querySelectorAll(".predicate")].map(r=>r.read()))
    }),rule.id && (()=>change(functionsUrl,rule.id)));
    f.namedItem("title").value=rule.name||"";
    f.code.value=rule.code||"";
    $("#groups").replaceChildren();
    (rule.conjunctions||[[{}]]).forEach(addGroup);
}

function describe(p) {
    const spec=parameter(p.parameter_id);
    const val=byId(spec?.choices||[],p.enum_value_id)?.name??p.value_number??p.value_text;
    return [spec?.name||"Параметр "+p.parameter_id,ops[p.operator],val,spec?.unit].join(" ");
}

for(const rule of rules) {
    $("#expr"+rule.id).textContent=rule.conjunctions.map(group=>group.map(describe).join(" и ")||"Всегда").join(" или ")||"Никогда";
    const b=$('[data-rule="'+rule.id+'"]');
    if(rule.conjunctions.flat().some(p=>!parameter(p.parameter_id))) {
        b.disabled=true;
        b.title="Параметры этого условия относятся к другому изделию";
    }
    b.onclick=()=>editRule(rule);
}
for(const b of document.querySelectorAll("[data-line]")) b.onclick=()=>editLine(byId(lines,b.dataset.line));
$("#add").onclick=()=>editLine();
$("#newRule").onclick=()=>editRule();
$("#or").onclick=()=>addGroup();

function formatPortion(row){
    const value=Number(row.total_quantity);
    const smaller={"кг":"г","л":"мл"}[row.base_unit_symbol];
    const convert=smaller && value<1;
    return (convert?value*1000:value).toLocaleString("ru",{maximumFractionDigits:6})+" "+(convert?smaller:row.base_unit_symbol);
}

$("#variant").onclick=()=>{
    const output=$("#output");
    output.replaceChildren();
    const {fields:f,run}=openEditor("#variantDialog",async()=>{
        const values=await preview();
        const result=await request("/api/configuration/items/"+templateId+"/variants","POST",{
            name:f.namedItem("title").value,number:f.number.value,values});
        rememberSave("Вариант добавлен в меню");
        location.assign("/?item="+result.item.id);
    });
    const title=f.namedItem("title");
    f.number.value="PZ-"+Date.now().toString(36).toUpperCase();
    f.diameter.value=30;
    f.cheese_g.value=130;
    let manual=false;
    title.oninput=()=>manual=Boolean(title.value.trim());
    function suggestName(){
        if(!manual) title.value="Пицца "+f.diameter.value+" см · "+f.topping.selectedOptions[0].text+" · "+f.cheese_g.value+" г сыра";
    }
    suggestName();
    async function preview() {
        output.replaceChildren();
        for(const param of params) {
            if(!f[param.code].reportValidity()) throw Error("Проверьте поле «"+param.name+"».");
        }
        const values=Object.fromEntries(params.map(p=>[p.code,+f[p.code].value]));
        const result=await request(root+"/items/"+templateId+"/preview","POST",{values});
        for(const row of result.nodes.filter(r=>r.lvl===1)) {
            const li=document.createElement("li");
            li.textContent=row.component_name+" · "+formatPortion(row);
            output.append(li);
        }
        return values;
    }
    $("#variantDialog form").oninput=()=>{
        suggestName();
        output.replaceChildren();
        $("#variantDialog [role=alert]").textContent="";
        $("#variantDialog [aria-invalid]")?.removeAttribute("aria-invalid");
    };
    $("#preview").onclick=()=>run(preview);
};

if(location.hash==="#new"){
    history.replaceState(null,"",location.pathname);
    $("#variant").click();
}

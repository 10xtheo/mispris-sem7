const order=document.querySelector("#order"), qty=order.elements.qty;
const result=document.querySelector("#result"), statusLine=document.querySelector("#status");
let mode="ready", timer, pending, sequence=0;
const query=()=>new URLSearchParams(new FormData(order)).toString();
let shown=query();

// Keep marks on reload only for the same order and the same ingredient quantities.
const stateKey="kitchen:preparation";
const ingredients=()=>[...result.querySelectorAll(".checklist input")];
function fingerprint(){
    return JSON.stringify([shown,ingredients().map(b=>[b.dataset.product,b.dataset.total])]);
}
function restore(){
    try{
        const saved=JSON.parse(sessionStorage.getItem(stateKey));
        if(performance.getEntriesByType("navigation")[0]?.type!=="reload" ||
           saved?.recipe!==fingerprint()) return;
        mode=saved.mode==="raw"?"raw":"ready";
        precise=!!saved.precise;
        ingredients().forEach((box,i)=>box.checked=!!saved.marks[i]);
    }catch{ /* Storage may be disabled. */ }
}
function progress(){
    const boxes=[...result.querySelectorAll(".checklist:not([hidden]) input")];
    if(!boxes.length) return;
    const count=boxes.filter(b=>b.checked).length;
    const bar=result.querySelector("#done");
    bar.max=boxes.length;
    bar.value=count;
    try{
        sessionStorage.setItem(stateKey,JSON.stringify({
            recipe:fingerprint(),mode,precise,marks:ingredients().map(b=>b.checked)
        }));
    }catch{ /* The current page still works without storage. */ }
    result.querySelector(".progress span").textContent=count===boxes.length?
        "Всё подготовлено ✓":count?"Готово "+count+" из "+boxes.length:"Отмечайте, что уже подготовили";
    result.querySelector("#clear").hidden=!count;
}
let precise=false;
function display(){
    const toggle=result.querySelector(".precision input");
    if(toggle) toggle.checked=precise;
    for(const cell of result.querySelectorAll("td:last-child:not(:has(.exact))")){
        const [amount,unit]=cell.textContent.trim().split(" ");
        const value=Number(amount.replace(",","."));
        if(!Number.isFinite(value) || !unit) continue;
        const places=unit==="кг" || unit==="л" ? 3 : 2;
        if(Number(value.toFixed(places))===value || Number(value.toFixed(places))===0) continue;
        const exact=document.createElement("span"), rounded=document.createElement("span");
        exact.className="exact";
        exact.textContent=cell.textContent;
        rounded.className="rounded";
        rounded.textContent="≈ "+value.toLocaleString("ru",{maximumFractionDigits:places})+" "+unit;
        cell.replaceChildren(rounded,exact);
    }
    result.querySelectorAll("[data-mode]").forEach(b=>b.setAttribute("aria-pressed",b.dataset.mode===mode));
    result.querySelectorAll(".checklist").forEach(div=>div.hidden=div.id!==mode);
    progress();
}
function updateButtons(){
    order.querySelectorAll("[data-count]").forEach(b=>b.setAttribute("aria-pressed",b.dataset.count===qty.value));
    order.querySelector(".step button:first-child").disabled=+qty.value<=1;
    order.querySelector(".step button:last-child").disabled=+qty.value>=99999;
}
function refresh(jump=false){
    clearTimeout(timer);
    pending?.abort();
    const id=++sequence, key=query();
    updateButtons();
    const valid=order.checkValidity() && /^[0-9]{1,5}$/.test(qty.value);
    const changed=key!==shown;
    result.inert=changed;
    result.classList.toggle("waiting",changed);
    statusLine.textContent=valid?"":"Введите целое число от 1 до 99 999.";
    if(!valid) return;
    if(!changed){
        if(jump) result.focus();
        return;
    }
    statusLine.textContent="Считаем продукты…";
    timer=setTimeout(async()=>{
        pending=new AbortController();
        try{
            const response=await fetch("/?"+key,{signal:pending.signal});
            const doc=new DOMParser().parseFromString(await response.text(),"text/html");
            if(sequence!==id) return;
            const next=doc.querySelector("#result");
            if(!next) throw Error();
            result.replaceChildren(...next.childNodes);
            shown=key;
            history.replaceState(null,"","/?"+key);
            result.inert=false;
            result.classList.remove("waiting");
            display();
            statusLine.textContent=response.ok?"":"Проверьте выбранный рецепт.";
            if(jump) result.focus();
        }catch(e){
            if(id===sequence) statusLine.textContent="Не удалось обновить список. Повторите расчёт.";
        }
    },jump?0:180);
}
order.oninput=()=>refresh();
order.onclick=e=>{
    const button=e.target.closest("button[type=button]");
    if(!button) return;
    if(button.dataset.count) qty.value=button.dataset.count;
    else if(button===qty.previousElementSibling) qty.stepDown();
    else qty.stepUp();
    refresh();
};
order.onsubmit=e=>{e.preventDefault();refresh(true)};
result.onchange=e=>{
    if(e.target.closest(".precision")) precise=e.target.checked;
    progress();
};
result.onclick=e=>{
    const b=e.target.closest("button");
    if(!b) return;
    if(b.dataset.mode){mode=b.dataset.mode;display()}
    if(b.id==="clear"){
        result.querySelectorAll(".checklist:not([hidden]) input").forEach(el=>el.checked=false);
        progress();
    }
    if(b.id==="print") window.print();
};
let treeWasOpen=false;
window.onbeforeprint=()=>{
    const tree=result.querySelector("details");
    if(tree){treeWasOpen=tree.open;tree.open=true}
};
window.onafterprint=()=>{
    const tree=result.querySelector("details");
    if(tree) tree.open=treeWasOpen;
};
window.addEventListener("pageshow",()=>refresh());
restore();
display();
updateButtons();

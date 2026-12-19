"use strict";
const $ = (selector, scope = document) => scope.querySelector(selector);
const main = $("#main");
const editor = $("#editor");
const form = $("#book-form");
const detail = $("#detail");
const search = $("#search");
const confirmDialog = $("#confirm");
let books = [], categories = {}, route = "inicio", view, sort = "titulo";

// Enquadramentos da prancha de ilustrações, na ordem das estantes.
const art = [
  [3, 3, 378, 330], [394, 0, 357, 323], [794, 9, 333, 324], [1206, 2, 281, 326],
  [1, 356, 378, 313], [426, 347, 314, 329], [757, 365, 392, 315], [1183, 370, 349, 300],
  [6, 692, 382, 326], [426, 687, 331, 331], [782, 706, 351, 311], [1142, 709, 387, 293]
];

function spot(slug) {
  const [x, y, w, h] = art[Object.keys(categories).indexOf(slug)];
  return `<span class="illustration" aria-hidden="true" style="aspect-ratio:${w}/${h};background-size:${153600/w}% ${102400/h}%;background-position:${x*100/(1536-w)}% ${y*100/(1024-h)}%"></span>`;
}

function icon(name) {
  return `<svg class="icon" aria-hidden="true"><use href="#${name}"/></svg>`;
}

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"}[c]));
}

function count(n) {
  return n === 1 ? "1 livro" : `${n} livros`;
}

async function api(path, method = "GET", data, signal) {
  const response = await fetch("/api/" + path, {
    method, signal, headers: {"X-Ex-Libris":"1", "Content-Type":"application/json"},
    body: data ? JSON.stringify(data) : undefined
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.erro || "Não foi possível concluir a ação.");
  return result;
}

function home() {
  const cards = Object.entries(categories).map(([slug, name]) => {
    const total = books.filter(b => b.estante === slug).length;
    return `<a class="category" href="#${slug}">
      <span class="vignette">${spot(slug)}</span>
      <h2>${name}</h2>
      <span class="count">${count(total)}</span>
    </a>`;
  });
  main.innerHTML = `<h1 class="sr-only">Estantes</h1><div class="categories">${cards.join("")}</div>`;
}

function render() {
  const homeTab = route === "inicio";
  document.title = "Ex Libris — " + (categories[route] || {inicio:"Estantes",todos:"Todos os livros",favoritos:"Favoritos"}[route]);
  const active = categories[route] ? "inicio" : route;
  document.querySelectorAll("nav a").forEach(a => {
    if (a.hash === "#" + active) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  if (homeTab) home();
  else collection();
  $("footer").hidden = false;
  $("#summary").textContent = `${Object.keys(categories).length} estantes  ·  ${count(books.length)}`;
  $("#clear-examples").hidden = !books.some(b => b.exemplo);
  $("#export").hidden = books.length === 0;
}

function navigate() {
  document.querySelectorAll("dialog[open]").forEach(d => d.close());
  const hash = location.hash.slice(1);
  route = Object.hasOwn(categories, hash) || ["todos","favoritos"].includes(hash) ? hash : "inicio";
  view = categories[route] ? "estantes" : "lista";
  window.scrollTo(0, 0);
  render();
}

async function start() {
  try {
    const data = await api("acervo");
    categories = data.estantes;
    books = data.livros;
    navigate();
    window.addEventListener("hashchange", navigate);
    bindActions();
  } catch (err) {
    console.error(err);
    main.innerHTML = '<div class="empty"><h1>Não foi possível abrir o acervo.</h1><button class="primary">Tentar novamente</button></div>';
    $("button", main).onclick = () => location.reload();
  }
}

const colors = {
  azul: ["Azul-marinho", "#274866"], telha: ["Vermelho-telha", "#b53c25"],
  areia: ["Areia", "#e7d7ae"], verde: ["Verde-garrafa", "#25574a"],
  ocre: ["Amarelo-ocre", "#dfa742"], vinho: ["Vinho", "#7b3436"],
  celeste: ["Azul-claro", "#acc8d4"], preto: ["Preto", "#2d2c29"],
  rosa: ["Rosa", "#dca68f"], oliva: ["Verde-oliva", "#5a643c"]
};
const titles = {titulo:"Título (A–Z)", autor:"Autor (A–Z)", recentes:"Mais recentes", ano:"Ano de publicação"};
const compare = new Intl.Collator("pt-BR", {sensitivity: "base", numeric: true}).compare;
const bookById = id => books.find(b => b.id === Number(id));
const paint = b => `--cover:${colors[b.cor][1]};--type:${["ocre","areia","celeste","rosa"].includes(b.cor) ? "#201f1c" : "#fff7e2"}`;

function visibleBooks() {
  const selected = books.filter(b => route === "todos" || (route === "favoritos" ? b.favorito : b.estante === route));
  return selected.sort((a,b) => {
    if (sort === "recentes") return b.id - a.id;
    if (sort === "ano") return (b.ano || b.original || 0) - (a.ano || a.original || 0) || compare(a.titulo, b.titulo);
    return compare(a[sort], b[sort]) || compare(a.titulo,b.titulo);
  });
}

function bookRow(b, compact = false) {
  return `<div class="book-row">
    <button class="row-open" data-book="${b.id}">
      <span class="mini" style="${paint(b)}"></span>
      <span class="row-info"><strong>${esc(b.titulo)}</strong><span>${esc(b.autor)}${b.ano || b.original ? " · " + (b.ano || b.original) : ""}</span></span>
      <span class="row-category">${categories[b.estante]}</span>
      ${compact ? icon("seta") : ""}
    </button>
    ${compact ? "" : favoriteButton(b)}
  </div>`;
}

function favoriteButton(b) {
  return `<button class="icon-button favorite" data-favorite="${b.id}" aria-pressed="${b.favorito}" title="${b.favorito ? "Remover dos favoritos" : "Adicionar aos favoritos"}" aria-label="${b.favorito ? "Remover dos favoritos" : "Adicionar aos favoritos"}">${icon("favoritos")}</button>`;
}

function spine(b, width, height) {
  const motif = ["✦","❦","◆","✥","✧"][b.id % 5];
  const size = Math.min(21, Math.max(13, (height - 62) / (b.titulo.length * .46)));
  const author = b.autor.split(" e ")[0].split(/\s+/).at(-1);
  return `<button data-book="${b.id}" class="spine binding-${b.id%4}" style="${paint(b)};--w:${width}px;--h:${height}px;--size:${size}px"
    title="${esc(b.titulo)} — ${esc(b.autor)}" aria-label="${esc(b.titulo)}, ${esc(b.autor)}">
      <span class="spine-type"><strong>${esc(b.titulo)}</strong><small>${esc(author)}</small></span>
      <span class="motif" aria-hidden="true">${motif}</span>
      ${b.favorito ? '<span class="ribbon"></span>' : ""}
  </button>`;
}

// Cada fileira é dimensionada pela largura real da prateleira, inclusive no celular.
function arrangeShelves() {
  const target = $(".shelves");
  if (!target) return;
  const rows = [];
  let current = "", used = 0;
  const small = target.clientWidth < 660;
  const gap = small ? 10 : 34;
  const available = target.clientWidth - 2 * gap;
  const heights = [321, 298, 338, 324, 302, 350, 312, 340, 293, 327, 314];
  const widths = [64, 58, 71, 56, 68, 62, 72, 61, 64, 74, 63, 60, 70];
  for (const b of visibleBooks()) {
    const width = Math.round(widths[b.id % widths.length] * (small ? .82 : 1));
    const height = Math.round(heights[b.id % heights.length] * (small ? .88 : 1));
    if (current && used + width > available) {
      rows.push(current);
      current = "";
      used = 0;
    }
    current += spine(b, width, height);
    used += width;
  }
  if (available - used >= 175) current += `<img class="cat" src="/arte/gato.webp" alt="" style="width:${Math.min(270, available - used - 26)}px">`;
  rows.push(current);
  target.innerHTML = rows.map(row => `<div class="row" style="padding-inline:${gap}px">${row}</div>`).join("");
}

function collection() {
  const group = visibleBooks();
  const title = categories[route] || (route === "todos" ? "Todos os livros" : "Favoritos");
  const favoriteEmpty = route === "favoritos";
  main.innerHTML = `<section class="collection">
    <div class="toolbar">
      <a class="back" href="#inicio">${icon("voltar")} Estantes</a>
      ${group.length ? `<div class="controls">
        <select id="order" aria-label="Ordenar livros">${Object.entries(titles).map(([key,name]) => `<option value="${key}" ${sort === key ? "selected" : ""}>${name}</option>`).join("")}</select>
        <div class="view-switch" role="group" aria-label="Visualização">
          ${["estantes", "lista"].map(m => `<button data-view="${m}" class="icon-button" title="Ver em ${m}" aria-label="Ver em ${m}" aria-pressed="${view === m}">${icon(m)}</button>`).join("")}
        </div>
      </div>` : ""}
    </div>
    <div class="collection-title">
      ${categories[route] ? `<div class="vignette">${spot(route)}</div>` : ""}
      <div><h1>${title}</h1><p class="count">${count(group.length)}</p></div>
    </div>
    ${group.length ? (view === "estantes" ? '<div class="shelves"></div>' : `<div class="index">${group.map(b => bookRow(b)).join("")}</div>`) : `
      <div class="empty">
        <img class="cat" src="/arte/gato.webp" width="260" alt="">
        <h2>${favoriteEmpty ? "Nenhum favorito ainda" : "Ainda não há livros aqui"}</h2>
        ${favoriteEmpty ? `<p>Use o marcador ${icon("favoritos")} na ficha de um livro para encontrá-lo aqui.</p><a class="secondary" href="#todos">Ver todos os livros</a>` :
          `<button class="primary" data-add>${icon("mais")} Adicionar livro</button>`}
      </div>`}
  </section>`;
  arrangeShelves();
  if ($("#order")) $("#order").onchange = e => {
    sort = e.target.value;
    collection();
    $("#order").focus({preventScroll:true});
  };
}

function citation(b) {
  const end = s => s && (/[.?!]$/.test(s) ? s : s + ".");
  const ed = b.edicao && (/ed(ição)?\.?$/i.test(b.edicao) ? b.edicao : b.edicao + " ed.");
  const place = [b.cidade, b.editora].filter(Boolean).join(": ");
  const imprint = [place, b.ano].filter(Boolean).join(", ");
  const date = b.original && !b.ano ? (imprint ? "Publicação original em " + b.original : String(b.original)) : "";
  return [b.autor, b.titulo, ed, imprint, date].filter(Boolean).map(end).join(" ");
}

function bookLink(link) {
  if (!link) return "";
  let url;
  try {
    url = new URL(link);
  } catch {
    return "";
  }
  if (!["https:", "http:"].includes(url.protocol)) return "";
  return `<div class="book-link">
    <a class="secondary" href="${esc(link)}" target="_blank" rel="noopener noreferrer">
      ${icon("externo")} Abrir livro<span class="sr-only"> em nova aba</span>
    </a>
    <span>${esc(url.host)}</span>
  </div>`;
}

function showBook(id) {
  const b = bookById(id);
  const fields = [
    ["Publicação original", b.original], ["Ano da edição", b.ano],
    ["Editora", b.editora], ["Cidade", b.cidade], ["Edição", b.edicao], ["ISBN", b.isbn]
  ].filter(([,v]) => v);
  detail.innerHTML = `
    <div class="modal-head">
      <a class="eyebrow" href="#${b.estante}">${categories[b.estante]}</a>
      <div>${favoriteButton(b)}
      <button type="button" class="icon-button close" aria-label="Fechar">${icon("fechar")}</button></div>
    </div>
    <div class="book-header">
      ${b.capa ? `<button class="detail-cover" id="open-cover" aria-label="Abrir livro no leitor" title="Abrir no leitor"><img src="${coverURL(b)}" alt="Capa de ${esc(b.titulo)}"></button>` : ""}
      <div>
        <div class="book-name" style="${paint(b)}">
          <h2 id="detail-title">${esc(b.titulo)}</h2><p>${esc(b.autor)}</p>
        </div>
        <button class="primary" id="open-reader">${icon("livros")} Ler livro</button>
      </div>
    </div>
    ${bookLink(b.link)}
    ${fields.length ? `<dl>${fields.map(([name,v]) => `<div><dt>${name}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>` : ""}
    ${b.notas ? `<div class="notes"><h3>Notas</h3><p>${esc(b.notas)}</p></div>` : ""}
    <div class="citation"><p>${esc(citation(b))}</p>
      <button class="text-button" id="copy">${icon("copiar")} Copiar referência</button>
    </div>
    <div class="actions">
      <button class="text-button remove" id="delete-book">${icon("remover")} Excluir</button>
      <button class="primary" id="edit-book">${icon("editar")} Editar livro</button>
    </div>`;
  if (!detail.open) detail.showModal();
  $("#open-reader").onclick = () => openReader(b);
  if (b.capa) $("#open-cover").onclick = () => openReader(b);
  $("#edit-book").onclick = () => edit(b);
  $("#delete-book").onclick = () => confirmDelete(b);
  $(".eyebrow", detail).onclick = () => {
    detail.close();
    search.close();
  };
  $("#copy").onclick = async e => {
    const btn = e.currentTarget;
    const text = citation(b);
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const range = document.createRange();
      range.selectNodeContents($(".citation p", detail));
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      if (!document.execCommand("copy")) {
        btn.textContent = "Texto selecionado. Use a opção Copiar.";
        return;
      }
      selection.removeAllRanges();
    }
    btn.innerHTML = icon("ok") + " Referência copiada";
    setTimeout(() => { btn.innerHTML = icon("copiar") + " Copiar referência"; }, 2200);
  };
}

const review = $("#metadata");
const verify = $("#verify");
const linkStatus = $("#link-status");
const linkHint = linkStatus.textContent;
const fieldNames = {
  titulo:"Título", autor:"Autoria", editora:"Editora", ano:"Ano da edição",
  cidade:"Cidade", edicao:"Edição", isbn:"ISBN"
};
let request = null;

function linkMessage(text, state = "") {
  linkStatus.textContent = text;
  linkStatus.dataset.state = state;
}

function resetVerification() {
  request?.abort();
  request = null;
  verify.innerHTML = icon("buscar") + "Verificar link";
  linkMessage(linkHint);
}

function reviewFields({formato, campos, capa}) {
  const fields = Object.keys(fieldNames).filter(k => campos[k]);
  if (!fields.length && !capa) {
    linkMessage(`${formato} aberto. Não encontrei dados bibliográficos para preencher a ficha.`);
    return;
  }
  const changes = fields.filter(k => campos[k] !== form.elements[k].value.trim());
  if (!changes.length && !capa) {
    linkMessage(`Os dados encontrados no ${formato} já constam na ficha.`, "success");
    return;
  }
  linkMessage(`${formato} verificado. A ficha ainda não foi alterada.`);
  $("#metadata-title").textContent = "Dados do " + formato;
  const list = $("#suggestions");
  list.innerHTML = changes.map(k => {
    const current = form.elements[k].value.trim();
    return `<label>
      <input type="checkbox" value="${k}" ${current ? "" : "checked"}>
      <span><small>${fieldNames[k]}</small><strong>${esc(campos[k])}</strong>
      ${current ? `<small>Valor atual: ${esc(current)}</small>` : ""}</span>
    </label>`;
  }).join("");
  if (capa) {
    const exists = !$("#cover-preview").hidden;
    list.insertAdjacentHTML("beforeend", `<label>
      <input type="checkbox" value="capa" ${exists ? "" : "checked"}>
      <img class="cover-suggestion" src="${esc(capa)}" alt="Primeira página">
      <span><small>Capa do livro</small><strong>Usar a primeira página</strong>
      ${exists ? "<small>Substituir a capa atual</small>" : ""}</span></label>`);
  }
  const apply = $("#apply-data");
  list.onchange = () => { apply.disabled = !$("input:checked", list); };
  list.onchange();
  apply.onclick = () => {
    for (const item of list.querySelectorAll("input:checked")) {
      if (item.value === "capa") setCover(capa);
      else form.elements[item.value].value = campos[item.value];
    }
    review.close();
    linkMessage(`Dados do ${formato} aplicados. Confira a ficha e salve o livro.`, "success");
  };
  review.showModal();
}

async function verifyLink() {
  if (request) return resetVerification();
  const input = form.elements.link;
  const link = input.value.trim();
  if (!link || !input.validity.valid || !/^https?:\/\//i.test(link)) {
    linkMessage("Cole um endereço completo que comece com https:// ou http://.", "error");
    input.focus();
    return;
  }
  const controller = new AbortController();
  request = controller;
  verify.innerHTML = icon("fechar") + "Cancelar leitura";
  linkMessage("Abrindo o arquivo e procurando os dados do livro…");
  try {
    const result = await api("verificar-link", "POST", {link}, controller.signal);
    if (request === controller && editor.open) reviewFields(result);
  } catch (error) {
    if (!controller.signal.aborted) linkMessage(errorMessage(error), "error");
  } finally {
    if (request === controller) {
      request = null;
      verify.innerHTML = icon("buscar") + "Verificar link";
    }
  }
}

let editing = null;
function edit(book = null) {
  editing = book;
  resetVerification();
  form.reset();
  setCover(undefined, book);
  $("#form-title").textContent = book ? "Editar livro" : "Adicionar livro";
  $('button[type="submit"]', form).textContent = book ? "Salvar alterações" : "Salvar livro";
  $(".error", editor).hidden = true;
  if (book) {
    for (const [key, val] of Object.entries(book)) {
      if (form.elements.namedItem(key)) form.elements.namedItem(key).value = val ?? "";
    }
  } else {
    form.elements.estante.value = categories[route] ? route : "";
    const palette = Object.keys(colors);
    form.elements.cor.value = palette[books.length % palette.length];
  }
  editor.showModal();
  editor.scrollTop = 0;
  form.elements.titulo.focus();
}

let toastTimer;
function notify(message) {
  clearTimeout(toastTimer);
  const toast = $("#toast");
  toast.textContent = message;
  toast.hidden = false;
  toastTimer = setTimeout(() => { toast.hidden = true; }, 3200);
}

function errorMessage(e) {
  return e instanceof TypeError ? "Não foi possível acessar a biblioteca. Verifique a conexão." : e.message;
}

async function withButton(button, action) {
  const dialog = button.closest("dialog");
  const error = dialog && $(".error", dialog);
  if (button.disabled) return;
  button.disabled = true;
  if (error) error.hidden = true;
  try {
    await action();
  } catch (e) {
    if (error) {
      error.textContent = errorMessage(e);
      error.hidden = false;
      error.scrollIntoView({block:"nearest"});
    } else if (dialog) {
      const alert = document.createElement("p");
      alert.className = "error";
      alert.setAttribute("role", "alert");
      alert.textContent = errorMessage(e);
      dialog.append(alert);
    } else notify(errorMessage(e));
  } finally {
    button.disabled = false;
  }
}

function updateBook(saved) {
  const i = books.findIndex(b => b.id === saved.id);
  if (i < 0) books.push(saved);
  else books[i] = saved;
  render();
  if (search.open) results();
}

async function save(e) {
  e.preventDefault();
  if (request) resetVerification();
  const current = editing;
  const data = Object.fromEntries(new FormData(form));
  if (coverChange !== undefined) data.imagem = coverChange;
  data.favorito = current ? current.favorito : route === "favoritos";
  await withButton($('button[type="submit"]', form), async () => {
    const saved = current ? await api("livros/"+current.id, "PUT", data) : await api("livros", "POST", data);
    editor.close();
    if (!current && route !== "favoritos") sort = "recentes";
    updateBook(saved);
    if (current) {
      showBook(saved.id);
    } else if (route !== "favoritos") {
      if (route !== saved.estante) location.hash = saved.estante;
      else window.scrollTo(0,0);
    }
    notify(current ? "Alterações salvas." : "Livro adicionado em " + categories[saved.estante] + ".");
  });
}

function confirmDelete(book = null) {
  const n = books.filter(b => b.exemplo).length;
  $("#confirm-title").textContent = book ? "Excluir livro?" : "Remover exemplos?";
  $("#confirm-text").textContent = book
    ? `A referência de “${book.titulo}” e suas notas serão excluídas permanentemente.`
    : `Serão removidos ${count(n)} de exemplo. Os livros que você cadastrou, editou ou marcou como favoritos serão mantidos.`;
  const action = $("#confirm-action");
  action.textContent = book ? "Excluir livro" : "Remover exemplos";
  $(".error", confirmDialog).hidden = true;
  action.onclick = () => withButton(action, async () => {
    await api(book ? "livros/" + book.id : "exemplos", "DELETE");
    books = books.filter(b => book ? b.id !== book.id : !b.exemplo);
    confirmDialog.close();
    detail.close();
    if (search.open) results();
    render();
    notify(book ? "Livro excluído." : "Exemplos removidos.");
  });
  confirmDialog.showModal();
}

function toggleFavorite(button) {
  const b = bookById(button.dataset.favorite);
  withButton(button, async () => {
    const saved = await api("livros/" + b.id, "PUT", {...b, favorito:!b.favorito});
    updateBook(saved);
    if (detail.open) showBook(saved.id);
    const next = $(`[data-favorite="${b.id}"]`, detail.open ? detail : main);
    if (next) next.focus({preventScroll:true});
    if (!detail.open) notify(saved.favorito ? "Adicionado aos favoritos." : "Removido dos favoritos.");
  });
}

function normalize(value) {
  return value.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim();
}

function results() {
  const query = normalize($("#query").value);
  const terms = query.split(/\s+/);
  const matches = query ? books.filter(b => {
    const haystack = normalize([b.titulo,b.autor,b.editora,b.isbn,b.isbn.replace(/\D/g,""),categories[b.estante],b.ano,b.original,b.notas].join(" "));
    return terms.every(t => haystack.includes(t));
  }).sort((a,b) => compare(a.titulo,b.titulo)) : books.slice(-6).reverse();
  $("#search-count").textContent = query ? count(matches.length) : "Últimos adicionados";
  $("#results").innerHTML = matches.length ? matches.map(b => bookRow(b, true)).join("") :
    '<p class="no-results">' + (books.length ? 'Nenhum livro encontrado. Tente outro título ou autor.' : "Seu acervo está vazio.") + '</p>';
  $("#results").scrollTop = 0;
}

function openSearch() {
  $("#query").value = "";
  results();
  search.showModal();
  $("#query").focus();
}

function exportCSV() {
  const cell = val => {
    const text = String(val ?? "");
    const safe = /^[=+@-]/.test(text.trimStart()) ? "'" + text : text;
    return '"' + safe.replaceAll('"','""') + '"';
  };
  const rows = [["Estante","Título","Autoria","Ano original","Cidade","Editora","Edição","Ano da edição","ISBN","Notas","Favorito","Referência","Link do livro"],
    ...books.map(b => [categories[b.estante],b.titulo,b.autor,b.original,b.cidade,b.editora,b.edicao,b.ano,b.isbn,b.notas,b.favorito ? "Sim" : "Não",citation(b),b.link])];
  const text = rows.map(row => row.map(cell).join(";")).join("\r\n");
  const blob = new Blob(["\ufeff",text], {type:"text/csv;charset=utf-8"});
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "ex-libris.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}

function bindActions() {
  form.elements.estante.innerHTML = '<option value="" disabled>Selecione uma estante</option>' +
    Object.entries(categories).map(([slug,name]) => `<option value="${slug}">${name}</option>`).join("");
  $("#colors").innerHTML = Object.entries(colors).map(([key,[name,hex]]) =>
    `<label style="--cover:${hex}" title="${name}"><input type="radio" name="cor" value="${key}" aria-label="${name}" required><span></span></label>`
  ).join("");
  $("#add-book").onclick = () => edit();
  $("#open-search").onclick = openSearch;
  $("#query").oninput = results;
  $("#query").onkeydown = e => {
    if (e.key === "Enter") $("#results .row-open")?.click();
    if (e.key === "Escape") { e.preventDefault(); search.close(); }
  };
  $("#clear-examples").onclick = () => confirmDelete();
  $("#export").onclick = exportCSV;
  verify.onclick = verifyLink;
  form.elements.link.oninput = resetVerification;
  form.elements.link.onkeydown = e => {
    if (e.key === "Enter") {
      e.preventDefault();
      verifyLink();
    }
  };
  editor.onclose = resetVerification;
  form.onsubmit = save;
  document.addEventListener("keydown", e => {
    if (e.key === "/" && !$("dialog[open]") && !e.ctrlKey && !e.metaKey && !e.altKey) {
      e.preventDefault();
      openSearch();
    }
  });
  document.addEventListener("click", e => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.classList.contains("close")) b.closest("dialog").close();
    else if (b.dataset.book) showBook(b.dataset.book);
    else if (b.dataset.favorite) toggleFavorite(b);
    else if (b.hasAttribute("data-add")) edit();
    else if (b.dataset.view) {
      view = b.dataset.view;
      render();
      $(`[data-view="${view}"]`).focus({preventScroll:true});
    }
  });
  for (const d of [search, detail, confirmDialog]) {
    d.addEventListener("click", e => {
      if (e.target !== d) return;
      const r = d.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) d.close();
    });
  }
  let width = main.clientWidth;
  new ResizeObserver(() => {
    if (main.clientWidth === width) return;
    width = main.clientWidth;
    arrangeShelves();
  }).observe(main);
}
start();

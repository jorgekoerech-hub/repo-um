"use strict";

// A miniatura é a única imagem que entra no acervo. O livro inteiro é temporário.
let coverChange, coverVersion = 0;
const coverURL = b => "/api/livros/" + b.id + "/capa?v=" + b.capa;

function setCover(image, book) {
  coverVersion++;
  coverChange = image;
  const src = image || (book?.capa ? coverURL(book) : "");
  const preview = $("#cover-preview");
  if (src) preview.src = src;
  else preview.removeAttribute("src");
  preview.hidden = $("#clear-cover").hidden = !src;
  $("#cover-file").value = "";
}

$("#choose-cover").onclick = () => $("#cover-file").click();
$("#clear-cover").onclick = () => setCover(null);
$("#cover-file").onchange = async e => {
  const file = e.target.files[0];
  if (!file) return;
  const version = ++coverVersion;
  const error = $(".error", editor);
  const save = $('button[type="submit"]', form);
  error.hidden = true;
  save.disabled = true;
  const url = URL.createObjectURL(file);
  try {
    if (!["image/jpeg","image/png","image/webp"].includes(file.type) || file.size > 12*1024*1024) {
      throw new Error("Escolha uma capa JPG, PNG ou WebP de até 12 MB.");
    }
    const img = new Image();
    img.src = url;
    await img.decode();
    const canvas = document.createElement("canvas");
    const scale = Math.min(1, 900 / Math.max(img.naturalWidth, img.naturalHeight));
    canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
    const pen = canvas.getContext("2d");
    pen.fillStyle = "#fff";
    pen.fillRect(0, 0, canvas.width, canvas.height);
    pen.drawImage(img, 0, 0, canvas.width, canvas.height);
    if (version === coverVersion) setCover(canvas.toDataURL("image/jpeg", .87));
  } catch (ex) {
    if (version === coverVersion) {
      error.textContent = ex instanceof DOMException ? "Não consegui abrir essa imagem." : ex.message;
      error.hidden = false;
      error.scrollIntoView({block:"nearest"});
    }
  } finally {
    URL.revokeObjectURL(url);
    save.disabled = false;
  }
};

const settings = $("#settings"), ttsForm = $("#tts-form");
const model = $("#tts-model"), voice = $("#tts-voice"), keyInput = $("#tts-key");
const forget = $("#forget-key"), catalogStatus = $("#catalog-status");
const chatVoices = ["alloy", "ash", "ballad", "coral", "echo", "sage", "shimmer", "verse"];
const chatModels = ["openai/gpt-audio-mini", "openai/gpt-audio"];
let models = [
  {id:"google/gemini-2.5-flash-preview-tts", vozes:["Kore","Aoede","Charon","Puck","Fenrir"]},
  {id:"openai/gpt-4o-mini-tts", vozes:["alloy","coral","nova","onyx","sage","shimmer"]}
];

function updateVoices() {
  const id = model.value.trim().toLowerCase().split(":")[0];
  const chat = chatModels.includes(id.replace(/-\d{4}-\d{2}-\d{2}$/, ""));
  const current = models.find(m => m.id === id);
  const voices = chat ? chatVoices : (current?.vozes || []);
  voice.placeholder = chat ? "alloy (padrão)" : "Voz padrão do modelo";
  $("#voice-help").hidden = !chat;
  $("#voices").replaceChildren(...voices.map(v => new Option(v, v)));
}

function updateModelList() {
  const ids = new Set([...chatModels, ...models.map(m => m.id)]);
  $("#models").replaceChildren(...Array.from(ids, id => new Option(id, id)));
  updateVoices();
}
updateModelList();
model.oninput = () => {
  voice.value = "";
  updateVoices();
};
forget.onchange = () => {
  keyInput.value = "";
  keyInput.disabled = forget.checked;
};
$("#catalog").onclick = () => withButton($("#catalog"), async () => {
  catalogStatus.textContent = "Consultando modelos de voz…";
  try {
    models = await api("tts/modelos");
    updateModelList();
    catalogStatus.textContent = "Catálogo atualizado. Digite ou selecione um identificador.";
    model.focus();
    model.select();
  } catch {
    catalogStatus.textContent = "Catálogo indisponível. Use as sugestões locais ou digite o identificador do modelo.";
  }
});

async function openSettings() {
  stopSpeech();
  ttsForm.reset();
  catalogStatus.textContent = "";
  $(".error", settings).hidden = true;
  keyInput.disabled = false;
  $(".forget").hidden = true;
  const button = $('button[type="submit"]', ttsForm);
  settings.showModal();
  await withButton(button, async () => {
    const cfg = await api("tts/config");
    if (!settings.open) return;
    keyInput.placeholder = cfg.temChave ? "Chave salva · deixe em branco para manter" : "sk-or-…";
    $(".forget").hidden = !cfg.temChave;
    model.value = cfg.modelo;
    voice.value = cfg.voz;
    updateVoices();
    (cfg.temChave ? model : keyInput).focus();
  });
}
for (const b of document.querySelectorAll(".open-settings")) b.onclick = openSettings;
settings.onclose = () => { keyInput.value = ""; };
ttsForm.onsubmit = e => {
  e.preventDefault();
  withButton($('button[type="submit"]', ttsForm), async () => {
    const config = await api("tts/config", "PUT", {
      chave:keyInput.value.trim(), modelo:model.value.trim(), voz:voice.value.trim(), remover:forget.checked
    });
    settings.close();
    const msg = config.temChave ? "Configurações de voz salvas." : "Configurações salvas sem chave.";
    if (reader.open) voiceStatus.textContent = msg;
    else notify(msg);
  });
};

const reader = $("#reader"), pageArea = $("#page-area"), pageIndex = $("#page-index");
const pageImage = $("#page-image"), pageText = $("#page-text"), voiceStatus = $("#voice-status");
const speak = $("#speak"), stop = $("#stop"), mode = $("#display-mode");
let currentBook, pageData, loadingPage = false, generation = 0, textMode = false, zoom = 100;
let playback = null;
function stopSpeech() {
  if (playback) {
    playback.controller.abort();
    playback.audio.onended = null;
    playback.audio.pause();
    playback.audio.removeAttribute("src");
    if (playback.src) URL.revokeObjectURL(playback.src);
    playback = null;
  }
  speak.innerHTML = icon("som") + "Ouvir página";
  speak.disabled = !pageData?.partes || loadingPage;
  stop.hidden = true;
  voiceStatus.textContent = pageData && !pageData.partes ? "Esta página não tem texto para narrar." : "";
}

async function playPart(player) {
  if (playback !== player) return;
  if (player.part === pageData.partes) return stopSpeech();
  speak.disabled = true;
  speak.textContent = "Gerando voz…";
  stop.hidden = false;
  voiceStatus.textContent = pageData.partes > 1 ? "Trecho " + (player.part+1) + " de " + pageData.partes : "";
  try {
    const response = await fetch("/api/tts/narrar", {
      method:"POST", signal:player.controller.signal,
      headers:{"Content-Type":"application/json","X-Ex-Libris":"1"},
      body:JSON.stringify({sessao:pageData.sessao, pagina:pageData.pagina, parte:player.part})
    });
    if (!response.ok) throw new Error((await response.json()).erro);
    const data = await response.blob();
    if (playback !== player) return;
    if (player.src) URL.revokeObjectURL(player.src);
    player.src = URL.createObjectURL(data);
    player.audio.src = player.src;
    player.audio.onended = () => {
      player.part++;
      playPart(player);
    };
    await resumeSpeech(player);
  } catch (e) {
    if (playback !== player) return;
    stopSpeech();
    voiceStatus.textContent = errorMessage(e);
  }
}

async function resumeSpeech(player) {
  try {
    await player.audio.play();
    if (playback === player) speak.innerHTML = icon("pausa") + "Pausar";
  } catch (e) {
    if (playback !== player) return;
    if (e.name === "NotAllowedError") speak.innerHTML = icon("som") + "Reproduzir";
    else {
      stopSpeech();
      voiceStatus.textContent = "Não foi possível reproduzir o áudio recebido.";
    }
  }
  if (playback === player) speak.disabled = false;
}

speak.onclick = async () => {
  if (!pageData?.partes || loadingPage) return;
  if (playback) {
    if (playback.audio.paused) return resumeSpeech(playback);
    playback.audio.pause();
    speak.innerHTML = icon("som") + "Continuar";
    return;
  }
  const page = pageData;
  speak.disabled = true;
  try {
    const cfg = await api("tts/config");
    if (page !== pageData || !reader.open || loadingPage) return;
    if (!cfg.temChave || !cfg.modelo) return openSettings();
    playback = {audio:new Audio(), controller:new AbortController(), part:0};
    await playPart(playback);
  } catch (error) {
    stopSpeech();
    voiceStatus.textContent = errorMessage(error);
  }
};
stop.onclick = stopSpeech;

function refreshView() {
  const asText = textMode && pageData?.texto;
  pageImage.hidden = !pageData || !!asText;
  pageText.hidden = !pageData || !asText;
  mode.textContent = asText ? "Original" : "Texto";
  mode.disabled = !pageData?.texto || loadingPage;
  pageImage.style.width = `min(${zoom}%, ${zoom*7.5}px)`;
  pageText.style.fontSize = (zoom * .215) + "px";
  $("#scale").textContent = zoom + "%";
  $("#larger").disabled = zoom >= 250;
  $("#smaller").disabled = zoom <= 75;
  $("#prev").disabled = loadingPage || !pageData || pageData.pagina <= 1;
  $("#next").disabled = loadingPage || !pageData || pageData.pagina >= pageData.total;
  pageIndex.disabled = loadingPage || !pageData;
  pageIndex.value = pageData?.pagina || 1;
  pageIndex.max = pageData?.total || 1;
  $("#total-pages").textContent = "de " + (pageData?.total || "—");
}
function closeSession(id) {
  if (id) fetch("/api/leitura/" + id, {
    method:"DELETE", headers:{"X-Ex-Libris":"1"}, keepalive:true
  }).catch(() => {});
}
window.addEventListener("pagehide", () => {
  if (reader.open) {
    stopSpeech();
    closeSession(pageData?.sessao);
    pageData = null;
    reader.close();
  }
});
function readerNotice(message, choose = false) {
  $("#reader-notice").hidden = !message;
  $("#reader-message").textContent = message;
  $("#choose-book").hidden = !choose;
}
async function loadPage(number, file) {
  if (loadingPage || !reader.open) return;
  const turn = ++generation;
  const initial = !pageData;
  const path = "livros/" + currentBook.id + "/leitura";
  loadingPage = true;
  stopSpeech();
  refreshView();
  if (initial) readerNotice("Abrindo o livro…");
  else voiceStatus.textContent = "Carregando página…";
  try {
    let result;
    if (file) {
      if (file.size > 64*1024*1024) throw new Error("Escolha um arquivo de até 64 MB.");
      const res = await fetch("/api/"+path, {
        method:"POST", headers:{"Content-Type":"application/octet-stream","X-Ex-Libris":"1"}, body:file
      });
      result = await res.json();
      if (!res.ok) throw new Error(result.erro);
    } else if (initial) result = await api(path, "POST", {pagina:number});
    else result = await api("leitura/" + pageData.sessao + "/" + number);
    if (turn !== generation || !reader.open) {
      closeSession(result.sessao);
      return;
    }
    pageData = result;
    readerNotice("");
    pageImage.src = result.imagem;
    pageImage.alt = "Página " + result.pagina + " de " + result.total;
    pageText.textContent = result.texto;
    $("#reader-author").textContent = currentBook.autor + " · " + result.formato;
    pageArea.scrollTo(0,0);
    voiceStatus.textContent = result.partes ? "" : "Esta página não tem texto para narrar.";
  } catch (e) {
    if (turn !== generation) return;
    if (initial) readerNotice(errorMessage(e), true);
    else voiceStatus.textContent = errorMessage(e);
  } finally {
    if (turn === generation) {
      loadingPage = false;
      speak.disabled = !pageData?.partes;
      refreshView();
    }
  }
}

function openReader(book) {
  currentBook = book;
  pageData = null;
  loadingPage = false;
  zoom = 100;
  textMode = false;
  stopSpeech();
  refreshView();
  $("#reader-title").textContent = book.titulo;
  $("#reader-author").textContent = book.autor;
  reader.showModal();
  if (book.link) loadPage(1);
  else readerNotice("Este livro não tem link. Abra uma cópia local para esta leitura.", true);
}

reader.addEventListener("close", () => {
  generation++;
  closeSession(pageData?.sessao);
  pageData = currentBook = null;
  pageImage.removeAttribute("src");
  pageText.textContent = "";
  stopSpeech();
});
$("#choose-book").onclick = () => $("#local-book").click();
$("#local-book").onchange = e => {
  const file = e.target.files[0];
  e.target.value = "";
  if (file) loadPage(1, file);
};
$("#prev").onclick = () => loadPage(pageData.pagina-1);
$("#next").onclick = () => loadPage(pageData.pagina+1);
pageIndex.onchange = () => {
  if (!pageData) return;
  if (!pageIndex.value || !pageIndex.validity.valid) pageIndex.value = pageData.pagina;
  if (+pageIndex.value !== pageData.pagina) loadPage(+pageIndex.value);
};
pageIndex.onkeydown = e => { if (e.key === "Enter") pageIndex.blur(); };
reader.onkeydown = e => {
  if (e.target === pageIndex) return;
  if (e.key === "ArrowLeft") $("#prev").click();
  if (e.key === "ArrowRight") $("#next").click();
};
mode.onclick = () => {
  textMode = !textMode;
  refreshView();
  pageArea.scrollTo(0,0);
};
$("#scale").onclick = () => { zoom = 100; refreshView(); };
$("#larger").onclick = () => { zoom += 25; refreshView(); };
$("#smaller").onclick = () => { zoom -= 25; refreshView(); };

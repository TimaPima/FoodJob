"use strict";

const API = "";

const input         = document.getElementById("poduct");
const goBtn         = document.getElementById("go");
const statusEl      = document.getElementById("status");
const resultsEl     = document.getElementById("results");
const detailEl      = document.getElementById("detail");
const suggestionsEl = document.getElementById("suggestions");

function esc(s) {
  const amp = String.fromCharCode(38);
  const lt = String.fromCharCode(60);
  const gt = String.fromCharCode(62);
  const quot = String.fromCharCode(34);
  const apos = String.fromCharCode(39);

  return String(s)
    .split(amp).join(amp + "#38;")
    .split(lt).join(amp + "lt;")
    .split(gt).join(amp + "gt;")
    .split(quot).join(amp + "#34;")
    .split(apos).join(amp + "#39;");
}

function setStatus(t) {
  statusEl.textContent = t || "";
}

function highlightMatch(text, query) {
  const safeText = esc(text);
  const q = query.trim();
  if (!q) return safeText;
  const escapedQuery = q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const re = new RegExp("(" + escapedQuery + ")", "ig");
  return safeText.replace(re, "<strong>$1</strong>");
}

// =========== ПОИСК ===========
let currentAbort = null;

async function doSearch() {
  const q = input.value.trim();
  if (!q) {
    setStatus("Введите ингредиенты");
    resultsEl.innerHTML = "";
    return;
  }

  if (suggestionsEl) suggestionsEl.style.display = "none";

  if (currentAbort) currentAbort.abort();
  currentAbort = new AbortController();
  const signal = currentAbort.signal;

  setStatus("Ищу...");
  resultsEl.innerHTML = "";
  detailEl.classList.add("hidden");
  goBtn.disabled = true;

  try {
    const resp = await fetch(
      `${API}/search?ing=${encodeURIComponent(q)}&limit=20`,
      { signal }
    );
    const data = await resp.json();

    if (!resp.ok) {
      throw new Error(data.error || `HTTP ${resp.status}`);
    }
    if (!Array.isArray(data)) {
      throw new Error("Некорректный ответ сервера");
    }

    if (data.length === 0) {
      setStatus("Ничего не нашлось — попробуйте другие ингредиенты");
      return;
    }
    setStatus(`Найдено: ${data.length}`);
    renderResults(data);

  } catch (err) {
    if (err.name === "AbortError") return;
    console.error(err);
    setStatus(err.message || "Ошибка запроса. Проверьте, что сервер запущен.");
  } finally {
    if (currentAbort && currentAbort.signal === signal) {
      currentAbort = null;
      goBtn.disabled = false;
    }
  }
}

function renderResults(list) {
  resultsEl.innerHTML = list.map((r, i) => {
    const missing = (r.missing && r.missing.length)
      ? `<div class="meta missing">не хватает: ${esc(r.missing.join(", "))}</div>`
      : `<div class="meta ready">✅ всё есть</div>`;
    return `
      <div class="recipe">
        <a href="#" data-rid="${r.rid}">${i + 1}. ${esc(r.name)}</a>
        <span class="meta">(${r.matched}/${r.total})</span>
        ${missing}
      </div>`;
  }).join("");

  resultsEl.querySelectorAll("a[data-rid]").forEach(a => {
    a.addEventListener("click", e => {
      e.preventDefault();
      showRecipe(Number(a.dataset.rid));
    });
  });
}

// =========== РЕЦЕПТ ===========
async function showRecipe(rid) {
  detailEl.classList.remove("hidden");
  detailEl.innerHTML = "<p>Загружаю рецепт...</p>";
  detailEl.scrollIntoView({ behavior: "smooth", block: "start" });

  try {
    const resp = await fetch(`${API}/recipe/${rid}`);
    if (resp.status === 404) {
      detailEl.innerHTML = "<p>Рецепт не найден</p>";
      return;
    }
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const r = await resp.json();
    renderRecipe(r);
  } catch (err) {
    console.error(err);
    detailEl.innerHTML = "<p>Не удалось загрузить рецепт</p>";
  }
}

function renderRecipe(r) {
  const desc = r.description ? `<p>${esc(r.description)}</p>` : "";
  const meta = [];
  if (r.time)     meta.push(`⏱ ${esc(r.time)}`);
  if (r.portions) meta.push(`🍽 ${esc(r.portions)} порций`);

  const ings = (r.ingredients || []).map(item => {
    if (typeof item === "string") {
      return `<li>${esc(item)}</li>`;
    }
    const name = esc(item.name || "");
    const qty  = item.quantity ? ` — <span class="qty">${esc(item.quantity)}</span>` : "";
    return `<li>${name}${qty}</li>`;
  }).join("");

  const steps = (r.steps && r.steps.length)
    ? r.steps.map(s => `<li>${esc(s)}</li>`).join("")
    : "<li>нет</li>";

  detailEl.innerHTML = `
    <h2>${esc(r.name)}</h2>
    ${desc}
    ${meta.length ? `<p class="meta">${meta.join(" · ")}</p>` : ""}
    <h3>Ингредиенты</h3><ul>${ings}</ul>
    <h3>Приготовление</h3><ol>${steps}</ol>
  `;
}

// =========== ВАРИАНТЫ ПРИ ВВОДЕ ===========
let suggestTimer = null;

if (suggestionsEl) {
  input.addEventListener("input", (e) => {
    const rawVal = e.target.value;
    const parts = rawVal.split(",");
    const currentPhrase = parts[parts.length - 1].trim();

    if (currentPhrase.length < 2) {
      suggestionsEl.style.display = "none";
      return;
    }

    clearTimeout(suggestTimer);
    suggestTimer = setTimeout(async () => {
      try {
        const resp = await fetch(`${API}/suggest?q=${encodeURIComponent(currentPhrase)}`);
        if (!resp.ok) return;
        const words = await resp.json();

        if (!Array.isArray(words) || words.length === 0) {
          suggestionsEl.style.display = "none";
          return;
        }

        suggestionsEl.innerHTML = words
          .map(w => `<li class="suggest-item" data-word="${esc(w)}">${highlightMatch(w, currentPhrase)}</li>`)
          .join("");
        suggestionsEl.style.display = "block";

        suggestionsEl.querySelectorAll("li").forEach(li => {
          li.addEventListener("mousedown", (ev) => {
            ev.preventDefault();
            const selectedWord = li.dataset.word;
            const prevParts = parts.slice(0, -1).map(p => p.trim()).filter(Boolean);
            prevParts.push(selectedWord);
            input.value = prevParts.join(", ") + ", ";
            suggestionsEl.style.display = "none";
            input.focus();

          });
        });
      } catch (err) {
        console.error("Ошибка загрузки подсказок:", err);
      }
    }, 150);
  });

  document.addEventListener("click", (e) => {
    if (e.target !== input && !suggestionsEl.contains(e.target)) {
      suggestionsEl.style.display = "none";
    }
  });
}

input.focus();
goBtn.addEventListener("click", doSearch);

input.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    doSearch();
  }
});

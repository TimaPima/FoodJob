"use strict";

const API = "";

const input         = document.getElementById("product");
const goBtn         = document.getElementById("go");
const statusEl      = document.getElementById("status");
const resultsEl     = document.getElementById("results");
const detailEl      = document.getElementById("detail");
const suggestionsEl = document.getElementById("suggestions");

const ESC_MAP = {
  [String.fromCharCode(38)]: "&amp;",
  [String.fromCharCode(60)]: "&lt;",
  [String.fromCharCode(62)]: "&gt;",
  [String.fromCharCode(34)]: "&quot;",
  [String.fromCharCode(39)]: "&#39;",
};

const ESC_RE = new RegExp(
  `[${String.fromCharCode(38, 60, 62, 34, 39)}]`,
  "g"
);

function esc(s) {
  return String(s).replace(ESC_RE, (ch) => ESC_MAP[ch]);
}


function setStatus(t) {
  statusEl.textContent = t || "";
}

function highlightMatch(text, query) {
  const safeText = esc(text);
  const q = query.trim();
  if (!q) return safeText;
  const escapedQuery = q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const re = new RegExp(`(${escapedQuery})`, "ig");
  return safeText.replace(re, "<strong>$1</strong>");
}

function closeSuggestions() {
  if (!suggestionsEl) return;
  suggestionsEl.style.display = "none";
  suggestionsEl.innerHTML = "";
  input.setAttribute("aria-expanded", "false");
  activeSuggestIndex = -1;
}

function applySuggestion(selectedWord) {
  const parts = input.value.split(",");
  const prevParts = parts.slice(0, -1).map((p) => p.trim()).filter(Boolean);
  prevParts.push(selectedWord);
  input.value = prevParts.join(", ") + ", ";
  closeSuggestions();
  input.focus();
}

// =========== ПОИСК ===========
let searchAbort = null;
let recipeAbort = null;

async function doSearch() {
  const q = input.value.trim();
  if (!q) {
    setStatus("Введите ингредиенты");
    resultsEl.innerHTML = "";
    return;
  }

  closeSuggestions();

  if (searchAbort) searchAbort.abort();
  searchAbort = new AbortController();
  const signal = searchAbort.signal;

  setStatus("Ищу...");
  resultsEl.innerHTML = "";
  detailEl.classList.add("hidden");
  goBtn.disabled = true;

  try {
    const resp = await fetch(
      `${API}/search?ing=${encodeURIComponent(q)}&limit=20`,
      { signal }
    );

    if (!resp.ok) {
      let msg = `HTTP ${resp.status}`;
      try {
        const errData = await resp.json();
        if (errData && errData.error) msg = errData.error;
      } catch (_) {}
      throw new Error(msg);
    }

    const data = await resp.json();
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
    if (searchAbort && searchAbort.signal === signal) {
      searchAbort = null;
      goBtn.disabled = false;
    }
  }
}

function renderResults(list) {
  resultsEl.innerHTML = list
    .map((r, i) => {
      const missing =
        r.missing && r.missing.length
          ? `<div class="meta missing">не хватает: ${esc(r.missing.join(", "))}</div>`
          : `<div class="meta ready">✅ всё есть</div>`;
      return `
        <div class="recipe">
          <a href="#" data-rid="${esc(r.rid)}">${i + 1}. ${esc(r.name)}</a>
          <span class="meta">(${esc(r.matched)}/${esc(r.total)})</span>
          ${missing}
        </div>`;
    })
    .join("");

  resultsEl.querySelectorAll("a[data-rid]").forEach((a) => {
    a.addEventListener("click", (e) => {
      e.preventDefault();
      showRecipe(Number(a.dataset.rid));
    });
  });
}

// =========== РЕЦЕПТ ===========
async function showRecipe(rid) {
  if (!Number.isFinite(rid)) return;

  if (recipeAbort) recipeAbort.abort();
  recipeAbort = new AbortController();
  const signal = recipeAbort.signal;

  detailEl.classList.remove("hidden");
  detailEl.innerHTML = "<p>Загружаю рецепт...</p>";
  detailEl.scrollIntoView({ behavior: "smooth", block: "start" });

  try {
    const resp = await fetch(`${API}/recipe/${rid}`, { signal });
    if (resp.status === 404) {
      detailEl.innerHTML = "<p>Рецепт не найден</p>";
      return;
    }
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const r = await resp.json();
    renderRecipe(r);
  } catch (err) {
    if (err.name === "AbortError") return;
    console.error(err);
    detailEl.innerHTML = "<p>Не удалось загрузить рецепт</p>";
  } finally {
    if (recipeAbort && recipeAbort.signal === signal) {
      recipeAbort = null;
    }
  }
}

function renderRecipe(r) {
  const desc = r.description ? `<p>${esc(r.description)}</p>` : "";
  const meta = [];
  if (r.time) meta.push(`⏱ ${esc(r.time)}`);
  if (r.portions) meta.push(`🍽 ${esc(r.portions)} порций`);

  const ings = (r.ingredients || [])
    .map((item) => {
      if (typeof item === "string") return `<li>${esc(item)}</li>`;
      const name = esc(item.name || "");
      const qty = item.quantity
        ? ` — <span class="qty">${esc(item.quantity)}</span>`
        : "";
      return `<li>${name}${qty}</li>`;
    })
    .join("");

  const steps =
    r.steps && r.steps.length
      ? r.steps.map((s) => `<li>${esc(s)}</li>`).join("")
      : "<li>нет</li>";

  detailEl.innerHTML = `
    <h2>${esc(r.name)}</h2>
    ${desc}
    ${meta.length ? `<p class="meta">${meta.join(" · ")}</p>` : ""}
    <h3>Ингредиенты</h3><ul>${ings}</ul>
    <h3>Приготовление</h3><ol>${steps}</ol>
  `;
}

// =========== ПОДСКАЗКИ ПРИ ВВОДЕ ===========
let suggestTimer = null;
let suggestAbort = null;
let activeSuggestIndex = -1;

function updateActiveSuggest(items) {
  items.forEach((li, idx) => {
    li.classList.toggle("active", idx === activeSuggestIndex);
  });
}

if (suggestionsEl) {
  input.addEventListener("input", () => {
    const parts = input.value.split(",");
    const currentPhrase = parts[parts.length - 1].trim();

    if (currentPhrase.length < 2) {
      closeSuggestions();
      return;
    }

    clearTimeout(suggestTimer);
    suggestTimer = setTimeout(async () => {
      if (suggestAbort) suggestAbort.abort();
      suggestAbort = new AbortController();
      const signal = suggestAbort.signal;

      try {
        const resp = await fetch(
          `${API}/suggest?q=${encodeURIComponent(currentPhrase)}`,
          { signal }
        );
        if (!resp.ok) return;
        const words = await resp.json();

        if (!Array.isArray(words) || words.length === 0) {
          closeSuggestions();
          return;
        }

        activeSuggestIndex = -1;
        suggestionsEl.innerHTML = words
          .map(
            (w) =>
              `<li class="suggest-item" role="option" data-word="${esc(w)}">${highlightMatch(w, currentPhrase)}</li>`
          )
          .join("");
        suggestionsEl.style.display = "block";
        input.setAttribute("aria-expanded", "true");

        suggestionsEl.querySelectorAll("li").forEach((li) => {
          li.addEventListener("mousedown", (ev) => {
            ev.preventDefault();
            applySuggestion(li.dataset.word);
          });
        });
      } catch (err) {
        if (err.name === "AbortError") return;
        console.error("Ошибка загрузки подсказок:", err);
      }
    }, 150);
  });

  document.addEventListener("click", (e) => {
    if (e.target !== input && !suggestionsEl.contains(e.target)) {
      closeSuggestions();
    }
  });
}

input.focus();
goBtn.addEventListener("click", doSearch);

input.addEventListener("keydown", (e) => {
  const items = suggestionsEl
    ? Array.from(suggestionsEl.querySelectorAll("li"))
    : [];
  const isOpen =
    suggestionsEl &&
    suggestionsEl.style.display === "block" &&
    items.length > 0;

  if (isOpen && e.key === "ArrowDown") {
    e.preventDefault();
    activeSuggestIndex = (activeSuggestIndex + 1) % items.length;
    updateActiveSuggest(items);
    return;
  }

  if (isOpen && e.key === "ArrowUp") {
    e.preventDefault();
    activeSuggestIndex =
      (activeSuggestIndex - 1 + items.length) % items.length;
    updateActiveSuggest(items);
    return;
  }

  if (isOpen && e.key === "Escape") {
    e.preventDefault();
    closeSuggestions();
    return;
  }

  if (e.key === "Enter") {
    e.preventDefault();
    if (isOpen && activeSuggestIndex >= 0) {
      applySuggestion(items[activeSuggestIndex].dataset.word);
    } else {
      doSearch();
    }
  }
});


// =========== АВТОРИЗАЦИЯ И ЛИЧНЫЙ КАБИНЕТ ===========
const authGuestEl   = document.getElementById("auth-guest");
const authUserEl    = document.getElementById("auth-user");
const tabLoginEl    = document.getElementById("tab-login");
const tabRegEl      = document.getElementById("tab-register");
const authFormEl    = document.getElementById("auth-form");
const authEmailEl   = document.getElementById("auth-email");
const authNameEl    = document.getElementById("auth-username");
const authPassEl    = document.getElementById("auth-password");
const authSubmitEl  = document.getElementById("auth-submit");
const authErrorEl   = document.getElementById("auth-error");
const userNameEl    = document.getElementById("user-name");
const userEmailEl   = document.getElementById("user-email");
const logoutBtnEl   = document.getElementById("logout-btn");
const fridgeFormEl  = document.getElementById("fridge-form");
const fridgeNameEl  = document.getElementById("fridge-name");
const fridgeQtyEl   = document.getElementById("fridge-qty");
const fridgeUnitEl  = document.getElementById("fridge-unit");
const fridgeListEl  = document.getElementById("fridge-list");
const useFridgeBtn  = document.getElementById("use-fridge-btn");
const fridgeSuggestEl = document.getElementById("fridge-suggestions");
let fridgeSuggestTimer = null;
let fridgeSuggestAbort = null;

if (fridgeNameEl && fridgeSuggestEl) {
  fridgeNameEl.addEventListener("input", () => {
    const q = fridgeNameEl.value.trim();
    clearTimeout(fridgeSuggestTimer);
    if (q.length < 2) {
      fridgeSuggestEl.innerHTML = "";
      return;
    }
    fridgeSuggestTimer = setTimeout(async () => {
      if (fridgeSuggestAbort) fridgeSuggestAbort.abort();
      fridgeSuggestAbort = new AbortController();
      try {
        const resp = await fetch(`${API}/suggest?q=${encodeURIComponent(q)}`, {
          signal: fridgeSuggestAbort.signal,
        });
        if (!resp.ok) return;
        const words = await resp.json();
        if (!Array.isArray(words)) return;
        fridgeSuggestEl.innerHTML = words
          .map((w) => `<option value="${esc(w)}"></option>`)
          .join("");
      } catch (err) {
        if (err.name !== "AbortError") console.error(err);
      }
    }, 150);
  });
}


let authMode = "login";
let currentFridge = [];

function setAuthMode(mode) {
  authMode = mode;
  const isReg = mode === "register";
  tabLoginEl.classList.toggle("active", !isReg);
  tabRegEl.classList.toggle("active", isReg);
  authNameEl.classList.toggle("hidden", !isReg);
  authNameEl.required = isReg;
  authSubmitEl.textContent = isReg ? "Зарегистрироваться" : "Войти";
  authErrorEl.textContent = "";
}

function renderFridge(items) {
  currentFridge = items || [];
  if (!currentFridge.length) {
    fridgeListEl.innerHTML = `<li class="meta">Холодильник пока пуст</li>`;
    return;
  }
  fridgeListEl.innerHTML = currentFridge
    .map((item) => {
      const qtyPart = item.quantity != null
        ? ` — ${esc(item.quantity)} ${esc(item.unit || "")}`
        : item.unit ? ` — ${esc(item.unit)}` : "";
      return `
        <li>
          <span>${esc(item.name)}${qtyPart}</span>
          <button type="button" data-del-id="${esc(item.ingredient_id)}">Удалить</button>
        </li>`;
    })
    .join("");

  fridgeListEl.querySelectorAll("button[data-del-id]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.dataset.delId;
      const resp = await fetch(`${API}/api/profile/fridge/${id}`, { method: "DELETE" });
      if (resp.ok) {
        const data = await resp.json();
        renderFridge(data.fridge);
      }
    });
  });
}

async function loadProfile() {
  const meResp = await fetch(`${API}/api/auth/me`);
  const meData = await meResp.json();
  if (!meData.user) {
    authGuestEl.classList.remove("hidden");
    authUserEl.classList.add("hidden");
    return;
  }

  const profResp = await fetch(`${API}/api/profile`);
  if (!profResp.ok) return;
  const profData = await profResp.json();

  authGuestEl.classList.add("hidden");
  authUserEl.classList.remove("hidden");
  userNameEl.textContent = profData.user.username;
  userEmailEl.textContent = `(${profData.user.email})`;
  renderFridge(profData.fridge);
}

if (tabLoginEl && tabRegEl && authFormEl) {
  tabLoginEl.addEventListener("click", () => setAuthMode("login"));
  tabRegEl.addEventListener("click", () => setAuthMode("register"));

  authFormEl.addEventListener("submit", async (e) => {
    e.preventDefault();
    authErrorEl.textContent = "";

    const url = authMode === "register" ? "/api/auth/register" : "/api/auth/login";
    const payload = {
      email: authEmailEl.value.trim(),
      password: authPassEl.value,
    };
    if (authMode === "register") payload.username = authNameEl.value.trim();

    const resp = await fetch(`${API}${url}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await resp.json();
    if (!resp.ok) {
      authErrorEl.textContent = data.error || "Ошибка авторизации";
      return;
    }
    authPassEl.value = "";
    await loadProfile();
  });
}

if (logoutBtnEl) {
  logoutBtnEl.addEventListener("click", async () => {
    await fetch(`${API}/api/auth/logout`, { method: "POST" });
    await loadProfile();
  });
}

if (fridgeFormEl) {
  fridgeFormEl.addEventListener("submit", async (e) => {
    e.preventDefault();
    const resp = await fetch(`${API}/api/profile/fridge`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: fridgeNameEl.value.trim(),
        quantity: fridgeQtyEl.value,
        unit: fridgeUnitEl.value.trim(),
      }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      alert(data.error || "Не удалось сохранить продукт");
      return;
    }
    fridgeNameEl.value = "";
    fridgeQtyEl.value = "";
    fridgeUnitEl.value = "";
    renderFridge(data.fridge);
  });
}

if (useFridgeBtn) {
  useFridgeBtn.addEventListener("click", () => {
    if (!currentFridge.length) return;
    input.value = currentFridge.map((x) => x.name).join(", ");
    doSearch();
  });
}

loadProfile();

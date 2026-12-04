(function () {
  const TOKEN_KEY = "poster_admin_token";
  const USER_KEY = "poster_admin_user";

  function getAdminToken() {
    return localStorage.getItem(TOKEN_KEY) || "";
  }

  function setAdminSession(token, usuario) {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USER_KEY, JSON.stringify(usuario || {}));
  }

  function clearAdminSession() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  }

  function getAdminUser() {
    try {
      return JSON.parse(localStorage.getItem(USER_KEY) || "null");
    } catch {
      return null;
    }
  }

  function getOrCreateJogadorUuid() {
    const key = "poster_jogador_uuid";
    let uid = localStorage.getItem(key);
    if (!uid) {
      if (window.crypto && typeof window.crypto.randomUUID === "function") {
        uid = window.crypto.randomUUID();
      } else {
        uid = "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, function (c) {
          const r = (Math.random() * 16) | 0;
          const v = c === "x" ? r : (r & 0x3) | 0x8;
          return v.toString(16);
        });
      }
      localStorage.setItem(key, uid);
    }
    return uid;
  }

  async function apiFetch(url, options = {}) {
    const headers = Object.assign({ Accept: "application/json" }, options.headers || {});
    if (options.body && !(options.body instanceof FormData)) {
      headers["Content-Type"] = "application/json";
    }
    const token = getAdminToken();
    if (options.auth && token) {
      headers["Authorization"] = "Bearer " + token;
    }

    const resp = await fetch(url, Object.assign({}, options, { headers }));
    if (resp.status === 204) {
      return { ok: true, status: 204, data: null };
    }

    let data = null;
    try {
      data = await resp.json();
    } catch {
      data = null;
    }

    if (!resp.ok) {
      if (options.auth && resp.status === 401) {
        clearAdminSession();
      }
      const errMsg =
        (data && data.error) ||
        "Erro inesperado ao comunicar com o servidor.";
      const error = new Error(errMsg);
      error.status = resp.status;
      error.data = data;
      throw error;
    }

    return { ok: true, status: resp.status, data };
  }

  async function requireAdminSession() {
    const token = getAdminToken();
    if (!token) {
      window.location.href = "/admin-painel/login/";
      return null;
    }
    try {
      const res = await apiFetch("/api/v1/admin/me", { auth: true });
      return res.data;
    } catch {
      clearAdminSession();
      window.location.href = "/admin-painel/login/";
      return null;
    }
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text == null ? "" : String(text);
    return div.innerHTML;
  }

  window.PosterAPI = {
    apiFetch,
    getAdminToken,
    setAdminSession,
    clearAdminSession,
    getAdminUser,
    getOrCreateJogadorUuid,
    requireAdminSession,
    escapeHtml,
  };
})();

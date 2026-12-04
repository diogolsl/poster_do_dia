(function () {
  const { apiFetch, setAdminSession, getAdminToken } = window.PosterAPI;

  const form = document.getElementById("form-admin-login");
  const alerta = document.getElementById("login-alerta");

  if (getAdminToken()) {
    apiFetch("/api/v1/admin/me", { auth: true })
      .then(() => {
        window.location.href = "/admin-painel/catalogo/";
      })
      .catch(() => {});
  }

  form.addEventListener("submit", async function (ev) {
    ev.preventDefault();
    alerta.classList.add("hidden");

    const username = document.getElementById("login-username").value.trim();
    const password = document.getElementById("login-password").value;

    try {
      const res = await apiFetch("/api/v1/admin/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      setAdminSession(res.data.token, res.data.usuario);
      window.location.href = "/admin-painel/catalogo/";
    } catch (err) {
      alerta.textContent = err.message;
      alerta.classList.remove("hidden");
    }
  });
})();

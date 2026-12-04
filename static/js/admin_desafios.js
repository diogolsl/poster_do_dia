(function () {
  const { apiFetch, requireAdminSession, escapeHtml } = window.PosterAPI;

  const elAlerta = document.getElementById("desafios-alerta");
  const elForm = document.getElementById("form-desafio");
  const elId = document.getElementById("desafio-id");
  const elData = document.getElementById("desafio-data");
  const elFilmeSelect = document.getElementById("desafio-filme-id");
  const elBtnCancelar = document.getElementById("btn-cancelar-desafio");
  const elBody = document.getElementById("tabela-desafios-body");

  function showAlert(msg, type = "info") {
    elAlerta.textContent = msg;
    elAlerta.className = "alert alert-" + type;
  }

  function resetForm() {
    elId.value = "";
    elData.value = "";
    elBtnCancelar.classList.add("hidden");
  }

  async function carregarFilmesSelect() {
    const res = await apiFetch("/api/v1/filmes?limite=100", { auth: true });
    elFilmeSelect.innerHTML = "";
    (res.data.resultados || []).forEach((f) => {
      const opt = document.createElement("option");
      opt.value = f.id;
      opt.textContent = f.titulo + (f.ano_lancamento ? " (" + f.ano_lancamento + ")" : "");
      elFilmeSelect.appendChild(opt);
    });
  }

  async function carregarDesafios() {
    try {
      const res = await apiFetch("/api/v1/desafios", { auth: true });
      elBody.innerHTML = "";
      if (!res.data || res.data.length === 0) {
        elBody.innerHTML = '<tr><td colspan="3" style="color:var(--muted);">Nenhum desafio agendado.</td></tr>';
        return;
      }
      res.data.forEach((d) => {
        const tr = document.createElement("tr");
        tr.innerHTML =
          "<td><strong>" +
          escapeHtml(d.data_desafio) +
          "</strong></td>" +
          "<td>" +
          escapeHtml(d.filme_titulo) +
          "</td>" +
          '<td><div class="row">' +
          '<button type="button" class="btn btn-editar" style="padding:4px 8px; font-size:0.82rem;">Editar</button>' +
          '<button type="button" class="btn btn-danger btn-excluir" style="padding:4px 8px; font-size:0.82rem;">Remover</button>' +
          "</div></td>";
        tr.querySelector(".btn-editar").addEventListener("click", () => {
          elId.value = d.id;
          elData.value = d.data_desafio;
          elFilmeSelect.value = String(d.filme_id);
          elBtnCancelar.classList.remove("hidden");
        });
        tr.querySelector(".btn-excluir").addEventListener("click", async () => {
          try {
            await apiFetch("/api/v1/desafios/" + d.id, { method: "DELETE", auth: true });
            showAlert("Agendamento removido com sucesso!", "success");
            carregarDesafios();
          } catch (err) {
            showAlert(err.message, "error");
          }
        });
        elBody.appendChild(tr);
      });
    } catch (err) {
      showAlert(err.message, "error");
    }
  }

  elForm.addEventListener("submit", async function (ev) {
    ev.preventDefault();
    const id = elId.value.trim();
    const payload = {
      data_desafio: elData.value,
      filme_id: parseInt(elFilmeSelect.value, 10),
    };

    try {
      if (id) {
        await apiFetch("/api/v1/desafios/" + id, {
          method: "PUT",
          auth: true,
          body: JSON.stringify(payload),
        });
      } else {
        await apiFetch("/api/v1/desafios", {
          method: "POST",
          auth: true,
          body: JSON.stringify(payload),
        });
      }
      resetForm();
      showAlert("Desafio agendado com sucesso!", "success");
      carregarDesafios();
    } catch (err) {
      showAlert(err.message, "error");
    }
  });

  elBtnCancelar.addEventListener("click", resetForm);

  requireAdminSession().then(async (user) => {
    if (user) {
      await carregarFilmesSelect();
      await carregarDesafios();
    }
  });
})();

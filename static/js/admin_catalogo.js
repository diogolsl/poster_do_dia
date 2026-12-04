(function () {
  const { apiFetch, requireAdminSession, escapeHtml } = window.PosterAPI;

  const elAlerta = document.getElementById("catalogo-alerta");
  const elFormCard = document.getElementById("form-filme-card");
  const elFormTitulo = document.getElementById("form-filme-titulo");
  const elForm = document.getElementById("form-filme");

  const elId = document.getElementById("filme-id");
  const elTmdbId = document.getElementById("filme-tmdb-id");
  const elTitulo = document.getElementById("filme-titulo");
  const elAno = document.getElementById("filme-ano");
  const elDiretor = document.getElementById("filme-diretor");
  const elGeneros = document.getElementById("filme-generos");
  const elPosterUrl = document.getElementById("filme-poster-url");
  const elSinopse = document.getElementById("filme-sinopse");
  const elAtivo = document.getElementById("filme-ativo");

  const elTmdbQuery = document.getElementById("tmdb-query");
  const elTmdbStatus = document.getElementById("tmdb-status");
  const elTmdbResultados = document.getElementById("tmdb-resultados");

  const elBody = document.getElementById("tabela-filmes-body");
  const elPagInfo = document.getElementById("catalogo-paginacao-info");
  const elBtnAnt = document.getElementById("btn-pag-anterior");
  const elBtnProx = document.getElementById("btn-pag-proxima");

  const elModal = document.getElementById("modal-confirmar-exclusao");
  const elModalTexto = document.getElementById("modal-exclusao-texto");
  const elBtnConfExclusao = document.getElementById("btn-confirmar-exclusao");

  let paginaAtual = 1;
  let totalPaginas = 1;
  let filmeParaRemover = null;

  function showAlert(msg, type = "info") {
    elAlerta.textContent = msg;
    elAlerta.className = "alert alert-" + type;
  }

  function resetForm() {
    elId.value = "";
    elTmdbId.value = "";
    elTitulo.value = "";
    elAno.value = "";
    elDiretor.value = "";
    elGeneros.value = "";
    elPosterUrl.value = "";
    elSinopse.value = "";
    elAtivo.checked = true;
    elTmdbQuery.value = "";
    elTmdbStatus.textContent = "";
    elTmdbResultados.innerHTML = "";
  }

  function abrirFormNovo() {
    resetForm();
    elFormTitulo.textContent = "Novo Filme";
    elFormCard.classList.remove("hidden");
  }

  function abrirFormEditar(filme) {
    resetForm();
    elFormTitulo.textContent = "Editar Filme #" + filme.id;
    elId.value = filme.id;
    elTmdbId.value = filme.tmdb_id || "";
    elTitulo.value = filme.titulo || "";
    elAno.value = filme.ano_lancamento || "";
    elDiretor.value = filme.diretor || "";
    elGeneros.value = (filme.generos || []).join(", ");
    elPosterUrl.value = filme.poster_url || "";
    elSinopse.value = filme.sinopse || "";
    elAtivo.checked = Boolean(filme.ativo);
    elFormCard.classList.remove("hidden");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function carregarFilmes(pagina = 1) {
    const params = new URLSearchParams({
      pagina: String(pagina),
      limite: "10",
      incluir_inativos: "true",
    });

    const titulo = document.getElementById("filtro-cat-titulo").value.trim();
    const genero = document.getElementById("filtro-cat-genero").value.trim();
    const ano = document.getElementById("filtro-cat-ano").value.trim();
    const diretor = document.getElementById("filtro-cat-diretor").value.trim();

    if (titulo) params.set("titulo", titulo);
    if (genero) params.set("genero", genero);
    if (ano) params.set("ano", ano);
    if (diretor) params.set("diretor", diretor);

    try {
      const res = await apiFetch("/api/v1/filmes?" + params.toString(), { auth: true });
      const data = res.data;
      paginaAtual = data.pagina;
      totalPaginas = Math.max(1, Math.ceil((data.total || 0) / (data.limite || 10)));

      elBody.innerHTML = "";
      if (!data.resultados || data.resultados.length === 0) {
        elBody.innerHTML = '<tr><td colspan="7" style="color:var(--muted);">Nenhum filme encontrado.</td></tr>';
      } else {
        data.resultados.forEach((f) => {
          const tr = document.createElement("tr");
          const statusBadge = f.ativo
            ? '<span class="badge badge-ok">Ativo</span>'
            : '<span class="badge badge-off">Inativo</span>';
          tr.innerHTML =
            "<td>" +
            f.id +
            "</td>" +
            "<td><strong>" +
            escapeHtml(f.titulo) +
            "</strong></td>" +
            "<td>" +
            (f.ano_lancamento || "-") +
            "</td>" +
            "<td>" +
            escapeHtml((f.generos || []).join(", ") || "-") +
            "</td>" +
            "<td>" +
            escapeHtml(f.diretor || "-") +
            "</td>" +
            "<td>" +
            statusBadge +
            "</td>" +
            '<td><div class="row">' +
            '<button type="button" class="btn btn-editar" style="padding:4px 8px; font-size:0.82rem;">Editar</button>' +
            '<button type="button" class="btn btn-danger btn-remover" style="padding:4px 8px; font-size:0.82rem;">Excluir</button>' +
            "</div></td>";
          tr.querySelector(".btn-editar").addEventListener("click", () => abrirFormEditar(f));
          tr.querySelector(".btn-remover").addEventListener("click", () => {
            filmeParaRemover = f;
            elModalTexto.textContent = 'Tem certeza que deseja remover "' + f.titulo + '"?';
            elModal.classList.remove("hidden");
          });
          elBody.appendChild(tr);
        });
      }

      elPagInfo.textContent =
        "Página " + paginaAtual + " de " + totalPaginas + " (" + data.total + " registro(s))";
      elBtnAnt.disabled = paginaAtual <= 1;
      elBtnProx.disabled = paginaAtual >= totalPaginas;
    } catch (err) {
      showAlert(err.message, "error");
    }
  }

  async function buscarTMDB() {
    const q = elTmdbQuery.value.trim();
    if (!q) {
      elTmdbStatus.textContent = "Digite um título para buscar na TMDB.";
      return;
    }
    elTmdbStatus.textContent = "Consultando a TMDB...";
    elTmdbResultados.innerHTML = "";

    try {
      const res = await apiFetch("/api/v1/admin/tmdb/busca?query=" + encodeURIComponent(q), {
        auth: true,
      });
      const lista = res.data.resultados || [];
      if (lista.length === 0) {
        elTmdbStatus.textContent = "Nenhum filme encontrado na API externa com esse título.";
        return;
      }
      elTmdbStatus.textContent = "Resultados encontrados. Selecione o filme correto para importar.";
      lista.forEach((item) => {
        const div = document.createElement("div");
        div.className = "space-between";
        div.style.padding = "6px 0";
        div.style.borderBottom = "1px solid var(--border)";
        div.innerHTML =
          "<span><strong>" +
          escapeHtml(item.titulo) +
          "</strong>" +
          (item.ano_lancamento ? " (" + item.ano_lancamento + ")" : "") +
          " · TMDB #" +
          item.tmdb_id +
          "</span>" +
          '<button type="button" class="btn" style="padding:4px 8px; font-size:0.82rem;">Importar</button>';
        div.querySelector("button").addEventListener("click", () => importarDetalhesTMDB(item.tmdb_id));
        elTmdbResultados.appendChild(div);
      });
    } catch (err) {
      elTmdbStatus.textContent = err.message;
    }
  }

  async function importarDetalhesTMDB(tmdbId) {
    elTmdbStatus.textContent = "Carregando detalhes do filme...";
    try {
      const res = await apiFetch("/api/v1/admin/tmdb/filmes/" + tmdbId, { auth: true });
      const d = res.data;
      elTmdbId.value = d.tmdb_id || "";
      elTitulo.value = d.titulo || "";
      elAno.value = d.ano_lancamento || "";
      elDiretor.value = d.diretor || "";
      elGeneros.value = (d.generos || []).join(", ");
      elPosterUrl.value = d.poster_url || "";
      elSinopse.value = d.sinopse || "";
      elTmdbResultados.innerHTML = "";
      elTmdbStatus.textContent = "Dados importados com sucesso. Revise as informações antes de salvar.";
    } catch (err) {
      elTmdbStatus.textContent = err.message;
    }
  }

  elForm.addEventListener("submit", async function (ev) {
    ev.preventDefault();
    const id = elId.value.trim();
    const payload = {
      tmdb_id: elTmdbId.value ? parseInt(elTmdbId.value, 10) : null,
      titulo: elTitulo.value.trim(),
      ano_lancamento: elAno.value ? parseInt(elAno.value, 10) : null,
      diretor: elDiretor.value.trim(),
      generos: elGeneros.value
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      poster_url: elPosterUrl.value.trim(),
      sinopse: elSinopse.value.trim(),
      ativo: elAtivo.checked,
    };

    try {
      if (id) {
        await apiFetch("/api/v1/filmes/" + id, {
          method: "PUT",
          auth: true,
          body: JSON.stringify(payload),
        });
      } else {
        await apiFetch("/api/v1/filmes", {
          method: "POST",
          auth: true,
          body: JSON.stringify(payload),
        });
      }
      elFormCard.classList.add("hidden");
      showAlert("Filme salvo com sucesso!", "success");
      carregarFilmes(paginaAtual);
    } catch (err) {
      let msg = err.message;
      if (err.data && err.data.details) {
        msg += " — " + err.data.details.map((d) => d.campo + ": " + d.mensagem).join("; ");
      }
      showAlert(msg, "error");
    }
  });

  document.getElementById("btn-novo-filme").addEventListener("click", abrirFormNovo);
  document.getElementById("btn-fechar-form").addEventListener("click", () => elFormCard.classList.add("hidden"));
  document.getElementById("btn-cancelar-filme").addEventListener("click", () => elFormCard.classList.add("hidden"));
  document.getElementById("btn-buscar-tmdb").addEventListener("click", buscarTMDB);

  document.getElementById("form-filtros-catalogo").addEventListener("submit", function (ev) {
    ev.preventDefault();
    carregarFilmes(1);
  });

  document.getElementById("btn-limpar-filtros").addEventListener("click", function () {
    document.getElementById("filtro-cat-titulo").value = "";
    document.getElementById("filtro-cat-genero").value = "";
    document.getElementById("filtro-cat-ano").value = "";
    document.getElementById("filtro-cat-diretor").value = "";
    carregarFilmes(1);
  });

  elBtnAnt.addEventListener("click", () => {
    if (paginaAtual > 1) carregarFilmes(paginaAtual - 1);
  });
  elBtnProx.addEventListener("click", () => {
    if (paginaAtual < totalPaginas) carregarFilmes(paginaAtual + 1);
  });

  document.getElementById("btn-cancelar-exclusao").addEventListener("click", () => {
    filmeParaRemover = null;
    elModal.classList.add("hidden");
  });

  elBtnConfExclusao.addEventListener("click", async function () {
    if (!filmeParaRemover) return;
    const target = filmeParaRemover;
    elModal.classList.add("hidden");
    filmeParaRemover = null;
    try {
      await apiFetch("/api/v1/filmes/" + target.id, { method: "DELETE", auth: true });
      showAlert("Filme excluído com sucesso!", "success");
      carregarFilmes(paginaAtual);
    } catch (err) {
      showAlert(err.message, "error");
    }
  });

  requireAdminSession().then((user) => {
    if (user) carregarFilmes(1);
  });
})();

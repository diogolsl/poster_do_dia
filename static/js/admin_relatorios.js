(function () {
  const { apiFetch, requireAdminSession, escapeHtml } = window.PosterAPI;

  const elAlerta = document.getElementById("relatorio-alerta");
  const elConteudo = document.getElementById("relatorio-conteudo");
  const elBtnImprimir = document.getElementById("btn-imprimir");

  const elTotal = document.getElementById("rel-total");
  const elTaxa = document.getElementById("rel-taxa");
  const elDerrotas = document.getElementById("rel-derrotas");
  const elMedia = document.getElementById("rel-media");
  const elDist = document.getElementById("rel-distribuicao");
  const elFilmesBody = document.getElementById("rel-filmes-body");
  const elFilmeSelect = document.getElementById("rel-filme-id");

  function showAlert(msg, type = "info") {
    elAlerta.textContent = msg;
    elAlerta.className = "alert alert-" + type;
  }

  function hideAlert() {
    elAlerta.className = "alert hidden";
  }

  async function carregarFilmesSelect() {
    try {
      const res = await apiFetch("/api/v1/filmes?limite=100&incluir_inativos=true", { auth: true });
      (res.data.resultados || []).forEach((f) => {
        const opt = document.createElement("option");
        opt.value = f.id;
        opt.textContent = f.titulo + (f.ano_lancamento ? " (" + f.ano_lancamento + ")" : "");
        elFilmeSelect.appendChild(opt);
      });
    } catch {}
  }

  async function carregarRelatorio() {
    hideAlert();
    const params = new URLSearchParams();
    const dataDe = document.getElementById("rel-data-de").value;
    const dataAte = document.getElementById("rel-data-ate").value;
    const resultado = document.getElementById("rel-resultado").value;
    const filmeId = elFilmeSelect.value;

    if (dataDe) params.set("data_de", dataDe);
    if (dataAte) params.set("data_ate", dataAte);
    if (resultado) params.set("resultado", resultado);
    if (filmeId) params.set("filme_id", filmeId);

    try {
      const res = await apiFetch("/api/v1/admin/relatorios?" + params.toString(), { auth: true });
      const d = res.data;

      if (d.total_partidas_finalizadas === 0) {
        elConteudo.classList.add("hidden");
        elBtnImprimir.disabled = true;
        showAlert("Nenhum dado encontrado para o período/filtro selecionado.", "info");
        return;
      }

      elConteudo.classList.remove("hidden");
      elBtnImprimir.disabled = false;

      elTotal.textContent = d.total_partidas_finalizadas;
      elTaxa.textContent = d.taxa_vitoria_percentual + "%";
      elDerrotas.textContent = d.derrotas;
      elMedia.textContent = d.media_tentativas;

      const dist = d.distribuicao_tentativas || {};
      const maxVal = Math.max(1, ...Object.values(dist));
      elDist.innerHTML = "";
      for (let i = 1; i <= 6; i++) {
        const qtd = dist[String(i)] || 0;
        const pct = Math.round((qtd / maxVal) * 100);
        const row = document.createElement("div");
        row.className = "bar-row";
        row.innerHTML =
          '<span class="bar-label">' +
          i +
          " tentativa" +
          (i > 1 ? "s" : "") +
          "</span>" +
          '<div class="bar-track"><div class="bar-fill" style="width:' +
          pct +
          '%;"></div></div>' +
          '<span class="bar-count">' +
          qtd +
          "</span>";
        elDist.appendChild(row);
      }

      elFilmesBody.innerHTML = "";
      (d.filmes_mais_dificeis || []).forEach((item) => {
        const tr = document.createElement("tr");
        tr.innerHTML =
          "<td><strong>" +
          escapeHtml(item.titulo) +
          "</strong></td>" +
          "<td>" +
          (item.ano_lancamento || "-") +
          "</td>" +
          "<td>" +
          item.partidas +
          "</td>" +
          "<td>" +
          item.vitorias +
          "</td>" +
          "<td>" +
          item.derrotas +
          "</td>" +
          "<td>" +
          item.taxa_derrota_percentual +
          "%</td>";
        elFilmesBody.appendChild(tr);
      });
    } catch (err) {
      showAlert(err.message, "error");
    }
  }

  document.getElementById("form-filtros-relatorio").addEventListener("submit", function (ev) {
    ev.preventDefault();
    carregarRelatorio();
  });

  document.getElementById("btn-limpar-relatorio").addEventListener("click", function () {
    document.getElementById("rel-data-de").value = "";
    document.getElementById("rel-data-ate").value = "";
    document.getElementById("rel-resultado").value = "";
    elFilmeSelect.value = "";
    carregarRelatorio();
  });

  elBtnImprimir.addEventListener("click", () => window.print());

  requireAdminSession().then(async (user) => {
    if (user) {
      await carregarFilmesSelect();
      await carregarRelatorio();
    }
  });
})();

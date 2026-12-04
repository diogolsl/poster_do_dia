(function () {
  const { apiFetch, getOrCreateJogadorUuid, escapeHtml } = window.PosterAPI;

  const LOCAL_STATS_KEY = "poster_stats_locais";
  const LOCAL_DAILY_CACHE_KEY = "poster_ultimo_desafio";

  const elAlerta = document.getElementById("jogo-alerta");
  const elArea = document.getElementById("jogo-area");
  const elBtnDiario = document.getElementById("btn-modo-diario");
  const elBtnAleatorio = document.getElementById("btn-modo-aleatorio");
  const elBtnAleatoriaFim = document.getElementById("btn-jogar-aleatoria-fim");
  const elModoBadge = document.getElementById("modo-badge");
  const elPartesTexto = document.getElementById("partes-texto");
  const elPosterImg = document.getElementById("poster-img");
  const elDesafioDataInfo = document.getElementById("desafio-data-info");

  const elPainelPalpite = document.getElementById("painel-palpite");
  const elTentativaAtual = document.getElementById("tentativa-atual");
  const elFiltroGenero = document.getElementById("filtro-genero");
  const elFiltroAno = document.getElementById("filtro-ano");
  const elBuscaFilme = document.getElementById("busca-filme");
  const elAutocompleteLista = document.getElementById("autocomplete-lista");
  const elBtnConfirmar = document.getElementById("btn-confirmar-palpite");
  const elSelecionadoLabel = document.getElementById("filme-selecionado-label");

  const elPainelResultado = document.getElementById("painel-resultado");
  const elResultadoTitulo = document.getElementById("resultado-titulo");
  const elResultadoSubtitulo = document.getElementById("resultado-subtitulo");
  const elFilmeRevelado = document.getElementById("filme-revelado-detalhes");
  const elCronometro = document.getElementById("cronometro-proximo");

  const elHistorico = document.getElementById("historico-palpites");
  const elHistoricoVazio = document.getElementById("historico-vazio");

  const elStatLocalJogos = document.getElementById("stat-local-jogos");
  const elStatLocalVitorias = document.getElementById("stat-local-vitorias");
  const elStatLocalSequencia = document.getElementById("stat-local-sequencia");
  const elStatGlobalTaxa = document.getElementById("stat-global-taxa");

  let partidaAtual = null;
  let filmeSelecionado = null;
  let buscaTimer = null;
  let cronometroTimer = null;

  function showAlert(msg, type = "info") {
    elAlerta.textContent = msg;
    elAlerta.className = "alert alert-" + type;
  }

  function hideAlert() {
    elAlerta.className = "alert hidden";
  }

  function loadLocalStats() {
    try {
      const parsed = JSON.parse(localStorage.getItem(LOCAL_STATS_KEY) || "null");
      if (parsed) return parsed;
    } catch {}
    return { jogos: 0, vitorias: 0, sequencia: 0, partidasContadas: [] };
  }

  function saveLocalStats(stats) {
    localStorage.setItem(LOCAL_STATS_KEY, JSON.stringify(stats));
    renderLocalStats(stats);
  }

  function renderLocalStats(stats) {
    elStatLocalJogos.textContent = stats.jogos;
    elStatLocalVitorias.textContent = stats.vitorias;
    elStatLocalSequencia.textContent = stats.sequencia;
  }

  function registrarConclusaoLocal(partida) {
    if (!partida || partida.status_partida === "EM_ANDAMENTO") return;
    const stats = loadLocalStats();
    if (stats.partidasContadas.includes(partida.partida_id)) return;

    stats.partidasContadas.push(partida.partida_id);
    stats.jogos += 1;
    if (partida.status_partida === "VITORIA") {
      stats.vitorias += 1;
      stats.sequencia += 1;
    } else {
      stats.sequencia = 0;
    }
    saveLocalStats(stats);

    if (partida.modo === "DIARIO") {
      localStorage.setItem(
        LOCAL_DAILY_CACHE_KEY,
        JSON.stringify({
          data_desafio: partida.data_desafio,
          partida_id: partida.partida_id,
          status: partida.status_partida,
        })
      );
    }
  }

  async function carregarGeneros() {
    try {
      const res = await apiFetch("/api/v1/generos");
      res.data.forEach((g) => {
        const opt = document.createElement("option");
        opt.value = g.nome;
        opt.textContent = g.nome;
        elFiltroGenero.appendChild(opt);
      });
    } catch {}
  }

  async function carregarEstatisticasGlobais() {
    try {
      const res = await apiFetch("/api/v1/estatisticas");
      elStatGlobalTaxa.textContent = res.data.taxa_vitoria_percentual + "%";
    } catch {
      elStatGlobalTaxa.textContent = "-";
    }
  }

  function atualizarCronometroDiario() {
    if (cronometroTimer) {
      clearInterval(cronometroTimer);
      cronometroTimer = null;
    }
    if (!partidaAtual || partidaAtual.modo !== "DIARIO") {
      elCronometro.textContent = "";
      return;
    }
    function tick() {
      const agora = new Date();
      const amanha = new Date(agora);
      amanha.setHours(24, 0, 0, 0);
      const diff = Math.max(0, Math.floor((amanha - agora) / 1000));
      const h = String(Math.floor(diff / 3600)).padStart(2, "0");
      const m = String(Math.floor((diff % 3600) / 60)).padStart(2, "0");
      const s = String(diff % 60).padStart(2, "0");
      elCronometro.textContent = "Próximo desafio diário em " + h + ":" + m + ":" + s;
    }
    tick();
    cronometroTimer = setInterval(tick, 1000);
  }

  function renderPartida() {
    if (!partidaAtual) return;
    elArea.classList.remove("hidden");

    const isDiario = partidaAtual.modo === "DIARIO";
    elModoBadge.textContent = isDiario ? "Desafio do Dia" : "Partida Aleatória";
    elBtnDiario.className = isDiario ? "btn btn-primary" : "btn";
    elBtnAleatorio.className = !isDiario ? "btn btn-primary" : "btn";

    elDesafioDataInfo.textContent = isDiario && partidaAtual.data_desafio
      ? "Desafio da data: " + partidaAtual.data_desafio
      : "Modo livre: filme sorteado do catálogo";

    const partes = partidaAtual.partes_reveladas || 1;
    elPartesTexto.textContent = "Partes: " + partes + "/6";

    const jogadorUuid = getOrCreateJogadorUuid();
    elPosterImg.src =
      partidaAtual.imagem_revelacao_endpoint +
      "?jogador_uuid=" +
      encodeURIComponent(jogadorUuid) +
      "&v=" +
      partes +
      "&p=" +
      partidaAtual.partida_id;

    // Histórico
    const tentativas = partidaAtual.tentativas || [];
    elHistorico.innerHTML = "";
    if (tentativas.length === 0) {
      elHistoricoVazio.classList.remove("hidden");
    } else {
      elHistoricoVazio.classList.add("hidden");
      tentativas.forEach((t) => {
        const li = document.createElement("li");
        li.className = "guess-item " + (t.acertou ? "ok" : "fail");
        const ano = t.ano_lancamento ? " (" + t.ano_lancamento + ")" : "";
        li.innerHTML =
          "<span><strong>" +
          String(t.numero).padStart(2, "0") +
          ".</strong> " +
          escapeHtml(t.titulo + ano) +
          "</span><span>" +
          (t.acertou ? "Acertou" : "Errou") +
          "</span>";
        elHistorico.appendChild(li);
      });
    }

    if (partidaAtual.status_partida === "EM_ANDAMENTO") {
      elPainelPalpite.classList.remove("hidden");
      elPainelResultado.classList.add("hidden");
      elTentativaAtual.textContent = Math.min(6, (partidaAtual.tentativas_utilizadas || 0) + 1);
      if (cronometroTimer) {
        clearInterval(cronometroTimer);
        cronometroTimer = null;
      }
    } else {
      elPainelPalpite.classList.add("hidden");
      elPainelResultado.classList.remove("hidden");

      const venceu = partidaAtual.status_partida === "VITORIA";
      elResultadoTitulo.textContent = venceu
        ? "Parabéns! Você acertou!"
        : "Fim das 6 tentativas!";
      elResultadoSubtitulo.textContent = venceu
        ? "Você descobriu o filme em " + partidaAtual.tentativas_utilizadas + " tentativa(s)."
        : "Não foi desta vez. Veja abaixo qual era o filme:";

      const filme = partidaAtual.filme_revelado;
      if (filme) {
        const generos = (filme.generos || []).join(", ") || "-";
        elFilmeRevelado.innerHTML =
          '<div class="stat-box">' +
          "<div><strong>" +
          escapeHtml(filme.titulo) +
          "</strong>" +
          (filme.ano_lancamento ? " (" + escapeHtml(filme.ano_lancamento) + ")" : "") +
          "</div>" +
          '<div style="font-size:0.9rem; color: var(--muted); margin-top:4px;">Direção: ' +
          escapeHtml(filme.diretor || "-") +
          " · Gêneros: " +
          escapeHtml(generos) +
          "</div>" +
          (filme.sinopse
            ? '<p style="margin:8px 0 0; font-size:0.9rem;">' + escapeHtml(filme.sinopse) + "</p>"
            : "") +
          "</div>";
      } else {
        elFilmeRevelado.innerHTML = "";
      }

      registrarConclusaoLocal(partidaAtual);
      carregarEstatisticasGlobais();
      atualizarCronometroDiario();
    }
  }

  async function iniciarPartida(modo) {
    hideAlert();
    limparSelecao();
    try {
      const res = await apiFetch("/api/v1/partidas", {
        method: "POST",
        body: JSON.stringify({
          jogador_uuid: getOrCreateJogadorUuid(),
          modo,
        }),
      });
      partidaAtual = res.data;
      renderPartida();
    } catch (err) {
      elArea.classList.add("hidden");
      showAlert(err.message, "error");
    }
  }

  function limparSelecao() {
    filmeSelecionado = null;
    elBtnConfirmar.disabled = true;
    elSelecionadoLabel.textContent = "";
  }

  function fecharAutocomplete() {
    elAutocompleteLista.classList.add("hidden");
    elAutocompleteLista.innerHTML = "";
  }

  async function buscarSugestoes() {
    const termo = elBuscaFilme.value.trim();
    if (termo.length < 2) {
      fecharAutocomplete();
      return;
    }

    const params = new URLSearchParams({ titulo: termo, limite: "5" });
    if (elFiltroGenero.value) params.set("genero", elFiltroGenero.value);
    if (elFiltroAno.value.trim()) params.set("ano", elFiltroAno.value.trim());

    try {
      const res = await apiFetch("/api/v1/filmes?" + params.toString());
      const itens = res.data.resultados || [];
      elAutocompleteLista.innerHTML = "";

      if (itens.length === 0) {
        const empty = document.createElement("div");
        empty.className = "autocomplete-item";
        empty.style.color = "var(--muted)";
        empty.textContent = "Nenhum filme encontrado";
        elAutocompleteLista.appendChild(empty);
      } else {
        itens.forEach((f) => {
          const item = document.createElement("div");
          item.className = "autocomplete-item";
          const ano = f.ano_lancamento ? " (" + f.ano_lancamento + ")" : "";
          const gen = (f.generos || []).join(", ");
          item.innerHTML =
            "<strong>" +
            escapeHtml(f.titulo + ano) +
            '</strong><div style="font-size:0.8rem; color: var(--muted);">' +
            escapeHtml(gen) +
            "</div>";
          item.addEventListener("click", function () {
            filmeSelecionado = f;
            elBuscaFilme.value = f.titulo;
            elSelecionadoLabel.textContent = "Selecionado: " + f.titulo + ano;
            elBtnConfirmar.disabled = false;
            fecharAutocomplete();
          });
          elAutocompleteLista.appendChild(item);
        });
      }
      elAutocompleteLista.classList.remove("hidden");
    } catch (err) {
      fecharAutocomplete();
      showAlert(err.message, "error");
    }
  }

  async function confirmarPalpite() {
    if (!partidaAtual || !filmeSelecionado) return;
    hideAlert();
    elBtnConfirmar.disabled = true;

    try {
      const res = await apiFetch(
        "/api/v1/partidas/" + partidaAtual.partida_id + "/tentativas",
        {
          method: "POST",
          body: JSON.stringify({
            filme_id: filmeSelecionado.id,
            jogador_uuid: getOrCreateJogadorUuid(),
          }),
        }
      );

      const d = res.data;
      partidaAtual.tentativas = partidaAtual.tentativas || [];
      partidaAtual.tentativas.push({
        numero: d.numero_tentativa,
        filme_id: d.filme_palpite.id,
        titulo: d.filme_palpite.titulo,
        ano_lancamento: d.filme_palpite.ano_lancamento,
        acertou: d.acertou,
      });
      partidaAtual.tentativas_utilizadas = d.numero_tentativa;
      partidaAtual.status_partida = d.status_partida;
      partidaAtual.partes_reveladas = d.partes_reveladas;
      if (d.filme_revelado) {
        partidaAtual.filme_revelado = d.filme_revelado;
      }

      if (!d.acertou && d.status_partida === "EM_ANDAMENTO") {
        showAlert(
          "Ainda não! \"" +
            d.filme_palpite.titulo +
            "\" não é o filme. Mais 1/6 do pôster foi revelado.",
          "info"
        );
      }

      elBuscaFilme.value = "";
      limparSelecao();
      renderPartida();
    } catch (err) {
      showAlert(err.message, "error");
      elBtnConfirmar.disabled = !filmeSelecionado;
    }
  }

  elBuscaFilme.addEventListener("input", function () {
    limparSelecao();
    clearTimeout(buscaTimer);
    buscaTimer = setTimeout(buscarSugestoes, 200);
  });

  elFiltroGenero.addEventListener("change", buscarSugestoes);
  elFiltroAno.addEventListener("input", buscarSugestoes);

  document.addEventListener("click", function (ev) {
    if (!ev.target.closest(".autocomplete-wrapper")) {
      fecharAutocomplete();
    }
  });

  elBtnConfirmar.addEventListener("click", confirmarPalpite);
  elBtnDiario.addEventListener("click", () => iniciarPartida("DIARIO"));
  elBtnAleatorio.addEventListener("click", () => iniciarPartida("ALEATORIO"));
  elBtnAleatoriaFim.addEventListener("click", () => iniciarPartida("ALEATORIO"));

  renderLocalStats(loadLocalStats());
  carregarGeneros();
  carregarEstatisticasGlobais();
  iniciarPartida("DIARIO");
})();

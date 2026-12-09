(function () {
  // 1. Cronômetro regressivo para o próximo desafio diário
  const elCronometro = document.getElementById("cronometro-proximo");
  if (elCronometro) {
    function atualizarCronometro() {
      const agora = new Date();
      const amanha = new Date(agora);
      amanha.setHours(24, 0, 0, 0);
      const diff = Math.max(0, Math.floor((amanha - agora) / 1000));
      const h = String(Math.floor(diff / 3600)).padStart(2, "0");
      const m = String(Math.floor((diff % 3600) / 60)).padStart(2, "0");
      const s = String(diff % 60).padStart(2, "0");
      elCronometro.textContent = `Próximo desafio diário em ${h}:${m}:${s}`;
    }
    atualizarCronometro();
    setInterval(atualizarCronometro, 1000);
  }

  // 2. Autocomplete de busca de filmes para o palpite
  const elBusca = document.getElementById("busca-filme");
  const elLista = document.getElementById("autocomplete-lista");
  const elFilmeId = document.getElementById("palpite-filme-id");
  const elBtnConfirmar = document.getElementById("btn-confirmar-palpite");
  const elSelecionado = document.getElementById("filme-selecionado-label");
  const elFiltroGenero = document.getElementById("filtro-genero");
  const elFiltroAno = document.getElementById("filtro-ano");

  if (!elBusca || !elLista || !elFilmeId || !elBtnConfirmar) return;

  let buscaTimer = null;

  function limparSelecao() {
    elFilmeId.value = "";
    elBtnConfirmar.disabled = true;
    elSelecionado.textContent = "";
  }

  function fecharLista() {
    elLista.classList.add("hidden");
    elLista.innerHTML = "";
  }

  async function buscarSugestoes() {
    const termo = elBusca.value.trim();
    if (termo.length < 2) {
      fecharLista();
      return;
    }

    const params = new URLSearchParams({ titulo: termo, limite: "5" });
    if (elFiltroGenero.value) params.set("genero", elFiltroGenero.value);
    if (elFiltroAno.value.trim()) params.set("ano", elFiltroAno.value.trim());

    try {
      const resp = await fetch(`/api/v1/filmes?${params.toString()}`, {
        headers: { Accept: "application/json" },
      });
      if (!resp.ok) {
        fecharLista();
        return;
      }
      const data = await resp.json();
      const itens = data.resultados || [];
      elLista.innerHTML = "";

      if (itens.length === 0) {
        const empty = document.createElement("div");
        empty.className = "autocomplete-item";
        empty.style.color = "var(--muted)";
        empty.textContent = "Nenhum filme encontrado";
        elLista.appendChild(empty);
      } else {
        itens.forEach((f) => {
          const item = document.createElement("div");
          item.className = "autocomplete-item";
          const ano = f.ano_lancamento ? ` (${f.ano_lancamento})` : "";

          const tituloEl = document.createElement("strong");
          tituloEl.textContent = f.titulo + ano;
          const generosEl = document.createElement("div");
          generosEl.style.fontSize = "0.8rem";
          generosEl.style.color = "var(--muted)";
          generosEl.textContent = (f.generos || []).join(", ");

          item.append(tituloEl, generosEl);
          item.addEventListener("click", () => {
            elFilmeId.value = f.id;
            elBusca.value = f.titulo;
            elSelecionado.textContent = `Selecionado: ${f.titulo}${ano}`;
            elBtnConfirmar.disabled = false;
            fecharLista();
          });
          elLista.appendChild(item);
        });
      }
      elLista.classList.remove("hidden");
    } catch {
      fecharLista();
    }
  }

  elBusca.addEventListener("input", () => {
    limparSelecao();
    clearTimeout(buscaTimer);
    buscaTimer = setTimeout(buscarSugestoes, 200);
  });

  elFiltroGenero.addEventListener("change", buscarSugestoes);
  elFiltroAno.addEventListener("input", buscarSugestoes);

  document.addEventListener("click", (ev) => {
    if (!ev.target.closest(".autocomplete-wrapper")) fecharLista();
  });
})();

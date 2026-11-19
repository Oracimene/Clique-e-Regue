(() => {
  const lerJSON = (id) => JSON.parse(document.getElementById(id).textContent);

  // Elementos e estado da loja ficam no topo: as moedas são compartilhadas
  // entre coleção e loja e são atualizadas antes de a loja ser desenhada.
  const gradeLoja = document.getElementById("grade-loja");
  const modeloMelhoria = document.getElementById("modelo-melhoria");
  const avisoLoja = document.getElementById("aviso-loja");
  let loja = lerJSON("loja-inicial");

  async function postJSON(url, corpo) {
    const resp = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(corpo ?? {}),
    });
    return { ok: resp.ok, dados: await resp.json() };
  }

  function ligarModal(modal) {
    const fechar = () => { modal.hidden = true; };
    modal.querySelectorAll("[data-fechar]").forEach((el) => el.addEventListener("click", fechar));
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !modal.hidden) fechar();
    });
  }

  // ---------- Abas ----------
  const abas = document.querySelectorAll("[data-aba]");
  function mostrarAba(nome) {
    abas.forEach((aba) => {
      const ativa = aba.dataset.aba === nome;
      aba.classList.toggle("ativa", ativa);
      aba.setAttribute("aria-selected", String(ativa));
      document.getElementById(`aba-${aba.dataset.aba}`).hidden = !ativa;
    });
    if (nome === "colecao") carregarColecao();
    if (nome === "loja") carregarLoja();
  }

  abas.forEach((aba) => aba.addEventListener("click", () => mostrarAba(aba.dataset.aba)));

  // O tutorial (tutorial.js) usa isto para trocar de aba.
  window.CliqueERegue = { mostrarAba };

  // ---------- Crescimento (Vaso) ----------
  const botaoPlanta = document.getElementById("planta");
  const img = document.getElementById("estagio-img");
  const contador = document.getElementById("contador-estagio");
  const nome = document.getElementById("nome-estagio");
  const descricao = document.getElementById("descricao-estagio");
  const barra = document.getElementById("barra-progresso");
  const preenchida = document.getElementById("barra-preenchida");
  const textoProgresso = document.getElementById("texto-progresso");
  const dica = document.getElementById("dica-jogo");
  const avisoVaso = document.getElementById("aviso-vaso");
  const botoesCuidado = document.querySelectorAll("[data-cuidado]");

  let estado = lerJSON("estado-inicial");

  function avisarVaso(texto, erro = false) {
    avisoVaso.textContent = texto;
    avisoVaso.classList.toggle("erro", erro);
    avisoVaso.hidden = !texto;
  }

  const zerada = () => estado.necessidades.find((n) => n.valor <= 0);

  // Barras de água, luz e nutrientes, botões de cuidado e a dica embaixo da planta.
  function renderizarNecessidades() {
    estado.necessidades.forEach((n) => {
      const linha = document.querySelector(`[data-necessidade="${n.id}"]`);
      if (!linha) return;
      const valor = Math.round(n.valor);
      linha.querySelector(".barra-necessidade-preenchida").style.width = `${n.valor}%`;
      linha.querySelector(".barra-necessidade").setAttribute("aria-valuenow", String(valor));
      linha.querySelector(".necessidade-valor").textContent = `${valor}%`;
      linha.classList.toggle("baixa", n.valor < estado.limites.baixo);
      linha.classList.toggle("vazia", n.valor <= 0);
    });

    estado.cuidados.forEach((c) => {
      const botao = document.querySelector(`[data-cuidado="${c.id}"]`);
      if (!botao) return;
      const recarga = botao.querySelector(".recarga");
      botao.disabled = c.restante > 0;
      recarga.hidden = c.restante <= 0;
      recarga.textContent = `${c.restante}s`;
    });

    const falta = zerada();
    botaoPlanta.classList.toggle("murcha", Boolean(falta));
    if (falta) {
      dica.textContent = `${falta.icone} ${falta.nome} acabou! Cuide da planta para ela voltar a crescer.`;
    } else if (estado.bem_cuidada) {
      dica.textContent = `Planta bem cuidada: cada clique vale +${estado.ganho_por_clique} 🌱`;
    } else {
      dica.textContent = `Clique na planta para ela crescer (+${estado.ganho_por_clique} 🌱). Mantenha tudo acima de ${estado.limites.bem_cuidada}% para ganhar bônus!`;
    }
  }

  function renderizarPlantio(novo, avancou = false) {
    estado = novo;
    contador.textContent = `Estágio ${estado.estagio_indice + 1} de ${estado.total_estagios}`;
    nome.textContent = estado.estagio.nome;
    descricao.textContent = estado.estagio.descricao;
    img.src = estado.estagio.imagem;
    img.alt = estado.estagio.nome;

    preenchida.style.width = `${(estado.progresso / estado.necessario) * 100}%`;
    barra.setAttribute("aria-valuemax", String(estado.necessario));
    barra.setAttribute("aria-valuenow", String(estado.progresso));
    textoProgresso.textContent = `${estado.progresso} / ${estado.necessario}`;
    renderizarNecessidades();

    if (avancou) {
      botaoPlanta.classList.remove("cresceu");
      void botaoPlanta.offsetWidth; // reinicia a animação
      botaoPlanta.classList.add("cresceu");
    }
  }

  function mostrarGota(evento, texto) {
    const gota = document.createElement("span");
    gota.className = "gota";
    gota.textContent = texto;
    gota.style.left = `${evento.clientX}px`;
    gota.style.top = `${evento.clientY}px`;
    document.body.appendChild(gota);
    gota.addEventListener("animationend", () => gota.remove());
  }

  async function clicarPlanta() {
    const { ok, dados } = await postJSON("/api/plantio/acao", { acao: "clicar" });
    renderizarPlantio(dados.estado, ok && dados.avancou);
    if (!ok) {
      avisarVaso(dados.erro, true);
      return;
    }
    if (!avisoVaso.classList.contains("erro")) avisarVaso("");
    document.dispatchEvent(new CustomEvent("cliqueerregue:planta-clicada"));
    if (dados.nova_arvore) {
      avisar("🌳 Seu açaizeiro começou a produzir frutos e foi para a Coleção! Uma nova semente foi plantada no vaso.");
      mostrarAba("colecao");
    }
  }

  // Os cliques são enviados um de cada vez, em ordem, para o servidor
  // nunca receber duas ações sobre o mesmo estado ao mesmo tempo.
  let fila = Promise.resolve();
  botaoPlanta.addEventListener("click", (evento) => {
    if (!zerada()) mostrarGota(evento, `+${estado.ganho_por_clique} 🌱`);
    fila = fila.then(clicarPlanta).catch((err) => console.error(err));
  });

  // ---------- Ações de cuidado ----------
  async function fazerCuidado(id) {
    const { ok, dados } = await postJSON("/api/plantio/cuidado", { cuidado: id });
    renderizarPlantio(dados.estado);
    avisarVaso(ok ? "" : dados.erro, !ok);
  }

  botoesCuidado.forEach((botao) => botao.addEventListener("click", (evento) => {
    const cuidado = estado.cuidados.find((c) => c.id === botao.dataset.cuidado);
    if (!cuidado || cuidado.restante > 0) return;
    mostrarGota(evento, cuidado.icone);
    fila = fila.then(() => fazerCuidado(cuidado.id)).catch((err) => console.error(err));
  }));

  // A cada segundo: necessidades caem e as recargas andam. O servidor é quem
  // decide de verdade; a cada ação a tela recebe o estado oficial de novo.
  setInterval(() => {
    estado.necessidades.forEach((n) => {
      n.valor = Math.max(0, n.valor - n.perda_por_minuto / 60);
    });
    estado.cuidados.forEach((c) => {
      c.restante = Math.max(0, c.restante - 1);
    });
    estado.bem_cuidada = estado.necessidades.every((n) => n.valor >= estado.limites.bem_cuidada);
    renderizarNecessidades();
  }, 1000);

  renderizarPlantio(estado);

  // ---------- Coleção e colheita ----------
  const grade = document.getElementById("grade-arvores");
  const modelo = document.getElementById("modelo-arvore");
  const vazia = document.getElementById("colecao-vazia");
  const aviso = document.getElementById("aviso-colecao");
  const selo = document.getElementById("selo-colecao");
  const moedas = document.getElementById("moedas");
  const totalColheitas = document.getElementById("total-colheitas");
  const modalColheita = document.getElementById("modal-colheita");
  ligarModal(modalColheita);

  let colecao = lerJSON("colecao-inicial");
  let recarregando = false;

  function avisar(texto, erro = false) {
    aviso.textContent = texto;
    aviso.classList.toggle("erro", erro);
    aviso.hidden = false;
  }

  function formatarTempo(segundos) {
    const m = Math.floor(segundos / 60);
    const s = String(segundos % 60).padStart(2, "0");
    return m > 0 ? `${m}:${s} min` : `${segundos}s`;
  }

  function textoTempo(arvore) {
    return arvore.segundos_para_proximo === null
      ? "Árvore carregada de frutos!"
      : `Próximo fruto em ${formatarTempo(arvore.segundos_para_proximo)}`;
  }

  function renderizarColecao(nova) {
    colecao = nova;
    atualizarMoedas(colecao.moedas);
    totalColheitas.textContent = colecao.colheitas;
    vazia.hidden = colecao.arvores.length > 0;

    const prontas = colecao.arvores.filter((a) => a.frutos > 0).length;
    selo.textContent = prontas;
    selo.hidden = prontas === 0;

    grade.replaceChildren(...colecao.arvores.map((arvore) => {
      const cartao = modelo.content.firstElementChild.cloneNode(true);
      cartao.dataset.id = arvore.id;
      cartao.querySelector(".cartao-img").src = arvore.imagem;
      cartao.querySelector(".cartao-img").alt = arvore.nome;
      cartao.querySelector(".cartao-nome").textContent = arvore.nome;
      cartao.querySelector(".cartao-frutos").textContent = `🫐 Frutos: ${arvore.frutos} / ${arvore.frutos_maximos}`;
      cartao.querySelector(".cartao-tempo").textContent = textoTempo(arvore);
      cartao.querySelector(".cartao-colheitas").textContent = `Colhida ${arvore.colheitas} vez(es)`;

      // A opção de colher só aparece quando há frutos disponíveis.
      const botao = cartao.querySelector(".botao-colher");
      botao.hidden = arvore.frutos <= 0;
      botao.addEventListener("click", () => colher(arvore.id, botao));
      return cartao;
    }));
  }

  async function carregarColecao() {
    if (recarregando) return;
    recarregando = true;
    try {
      const resp = await fetch("/api/colecao");
      if (resp.ok) renderizarColecao(await resp.json());
    } catch (err) {
      console.error(err);
    } finally {
      recarregando = false;
    }
  }

  async function colher(id, botao) {
    botao.disabled = true; // evita clique duplo na mesma colheita
    try {
      const { ok, dados } = await postJSON(`/api/colecao/${id}/colher`);
      renderizarColecao(dados.colecao);
      if (!ok) {
        avisar(dados.erro, true);
        return;
      }
      aviso.hidden = true;
      document.getElementById("colheita-recompensa").textContent =
        `Você colheu ${dados.frutos_colhidos} fruto(s) e ganhou ${dados.moedas_ganhas} 🪙`;
      document.getElementById("colheita-curiosidade").textContent = dados.curiosidade;
      modalColheita.hidden = false;
    } catch (err) {
      console.error(err);
      botao.disabled = false;
    }
  }

  // Contagem regressiva local; ao nascer um fruto, busca o estado no servidor.
  setInterval(() => {
    let nasceuFruto = false;
    colecao.arvores.forEach((arvore) => {
      if (arvore.segundos_para_proximo === null) return;
      arvore.segundos_para_proximo = Math.max(0, arvore.segundos_para_proximo - 1);
      if (arvore.segundos_para_proximo === 0) nasceuFruto = true;
      const cartao = grade.querySelector(`[data-id="${arvore.id}"] .cartao-tempo`);
      if (cartao) cartao.textContent = textoTempo(arvore);
    });
    if (nasceuFruto) carregarColecao();
  }, 1000);

  renderizarColecao(colecao);

  // ---------- Loja de melhorias ----------

  function atualizarMoedas(valor) {
    moedas.textContent = valor;
    if (loja && loja.moedas !== valor) {
      loja.moedas = valor;
      renderizarLoja(loja);
    }
  }

  function avisarLoja(texto, erro = false) {
    avisoLoja.textContent = texto;
    avisoLoja.classList.toggle("erro", erro);
    avisoLoja.hidden = !texto;
  }

  function renderizarLoja(nova) {
    loja = nova;
    moedas.textContent = loja.moedas;
    gradeLoja.replaceChildren(...loja.melhorias.map((m) => {
      const cartao = modeloMelhoria.content.firstElementChild.cloneNode(true);
      const maximo = m.preco === null;
      cartao.classList.toggle("completa", maximo);
      cartao.querySelector(".melhoria-nome").textContent = `${m.icone} ${m.nome}`;
      cartao.querySelector(".melhoria-nivel").textContent = `Nível ${m.nivel} de ${m.nivel_maximo}`;
      cartao.querySelector(".melhoria-descricao").textContent = m.descricao;
      cartao.querySelector(".melhoria-educativo p").textContent = m.educativo;

      const botao = cartao.querySelector(".botao-comprar");
      if (maximo) {
        botao.textContent = "Nível máximo ✔";
        botao.disabled = true;
      } else {
        botao.textContent = `Comprar por ${m.preco} 🪙`;
        botao.disabled = loja.moedas < m.preco;
        botao.title = botao.disabled ? `Faltam ${m.preco - loja.moedas} moedas` : "";
        botao.addEventListener("click", () => comprar(m.id, botao));
      }
      return cartao;
    }));
  }

  async function carregarLoja() {
    try {
      const resp = await fetch("/api/loja");
      if (resp.ok) renderizarLoja(await resp.json());
    } catch (err) {
      console.error(err);
    }
  }

  async function comprar(id, botao) {
    botao.disabled = true; // evita clique duplo na mesma compra
    try {
      const { ok, dados } = await postJSON(`/api/loja/${encodeURIComponent(id)}/comprar`);
      renderizarLoja(dados.loja);
      if (!ok) {
        avisarLoja(dados.erro, true);
        return;
      }
      avisarLoja(`✨ ${dados.comprada} agora está no nível ${dados.nivel}!`);
      renderizarColecao(dados.colecao);
      renderizarPlantio(dados.estado);
    } catch (err) {
      console.error(err);
      botao.disabled = false;
    }
  }

  renderizarLoja(loja);

  // ---------- Enciclopédia ----------
  const botaoLivro = document.getElementById("abrir-livro");
  const modalLivro = document.getElementById("modal-livro");
  ligarModal(modalLivro);
  let planta = null;

  function preencherLista(id, itens, montar) {
    document.getElementById(id).replaceChildren(...itens.map((item, i) => {
      const li = document.createElement("li");
      montar(li, item, i);
      return li;
    }));
  }

  botaoLivro.addEventListener("click", async () => {
    try {
      if (!planta) {
        const resp = await fetch(`/api/enciclopedia/${encodeURIComponent(botaoLivro.dataset.planta)}`);
        if (!resp.ok) throw new Error("Falha ao carregar a enciclopédia");
        planta = await resp.json();
        document.getElementById("livro-nome").textContent = planta.nome;
        document.getElementById("livro-cientifico").textContent = planta.nome_cientifico;
        document.getElementById("livro-descricao").textContent = planta.descricao;
        document.getElementById("livro-curiosidade").textContent = planta.curiosidade_cultural;
        preencherLista("livro-como-plantar", planta.como_plantar, (li, passo) => {
          li.textContent = passo;
        });
        preencherLista("livro-necessidades", planta.necessidades, (li, n) => {
          const titulo = document.createElement("strong");
          titulo.textContent = `${n.icone} ${n.nome}: `;
          li.append(titulo, n.descricao);
        });
      }
      // As etapas são redesenhadas a cada abertura para destacar o estágio atual.
      preencherLista("livro-estagios", planta.estagios, (li, etapa, i) => {
        li.textContent = `${etapa.nome}: ${etapa.descricao}`;
        li.classList.toggle("atual", i === estado.estagio_indice);
      });
      modalLivro.hidden = false;
    } catch (err) {
      console.error(err);
    }
  });
})();

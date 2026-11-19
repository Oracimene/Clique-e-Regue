// Tutorial inicial: um balão que passa pelas partes da tela destacando cada uma.
// Abre sozinho na primeira vez e pode ser revisto pelo botão ❔.
(() => {
  const dados = JSON.parse(document.getElementById("tutorial-dados").textContent);
  const passos = dados.passos;

  const camada = document.getElementById("tutorial");
  const fundo = camada.querySelector(".tutorial-fundo");
  const destaque = camada.querySelector(".tutorial-destaque");
  const balao = camada.querySelector(".tutorial-balao");
  const contador = document.getElementById("tutorial-contador");
  const titulo = document.getElementById("tutorial-titulo");
  const texto = document.getElementById("tutorial-texto");
  const voltar = document.getElementById("tutorial-voltar");
  const proximo = document.getElementById("tutorial-proximo");
  const pular = document.getElementById("tutorial-pular");

  const MARGEM = 8; // folga em volta do elemento destacado
  let atual = -1; // -1 = fechado
  let alvo = null;
  let avancando = false;
  let rolouParaCaber = false;

  const aberto = () => atual >= 0;

  function posicionar() {
    if (!aberto()) return;
    // Sem alvo (ou alvo escondido): balão no centro com a tela escurecida.
    if (!alvo || alvo.offsetParent === null) {
      destaque.hidden = true;
      fundo.hidden = false;
      balao.classList.add("centro");
      balao.style.left = "";
      balao.style.top = "";
      return;
    }

    let r = alvo.getBoundingClientRect();
    const b = balao.getBoundingClientRect();
    const cabeEmbaixo = r.bottom + b.height + MARGEM * 3 <= window.innerHeight;
    const cabeEmCima = r.top - b.height - MARGEM * 3 >= 0;

    // Tela baixa (celular): sobe o alvo até o topo para o balão caber embaixo dele.
    if (!cabeEmbaixo && !cabeEmCima && !rolouParaCaber) {
      rolouParaCaber = true;
      window.scrollBy(0, r.top - MARGEM * 3);
      r = alvo.getBoundingClientRect();
    }

    fundo.hidden = true;
    destaque.hidden = false;
    destaque.style.left = `${r.left - MARGEM}px`;
    destaque.style.top = `${r.top - MARGEM}px`;
    destaque.style.width = `${r.width + MARGEM * 2}px`;
    destaque.style.height = `${r.height + MARGEM * 2}px`;

    // Balão embaixo do alvo; se não couber, em cima; se nenhum couber, no rodapé
    // da tela (cobrindo só a parte de baixo do alvo). Sempre dentro da tela.
    balao.classList.remove("centro");
    let top;
    if (r.bottom + b.height + MARGEM * 3 <= window.innerHeight) top = r.bottom + MARGEM * 2;
    else if (r.top - b.height - MARGEM * 3 >= 0) top = r.top - b.height - MARGEM * 2;
    else top = window.innerHeight - b.height - MARGEM;
    top = Math.max(MARGEM, Math.min(top, window.innerHeight - b.height - MARGEM));
    let left = r.left + r.width / 2 - b.width / 2;
    left = Math.max(MARGEM, Math.min(left, window.innerWidth - b.width - MARGEM));
    balao.style.left = `${left}px`;
    balao.style.top = `${top}px`;
  }

  function mostrar(indice) {
    atual = indice;
    avancando = false;
    rolouParaCaber = false;
    const passo = passos[indice];

    if (passo.aba && window.CliqueERegue) window.CliqueERegue.mostrarAba(passo.aba);
    alvo = passo.alvo ? document.querySelector(passo.alvo) : null;
    if (alvo) alvo.scrollIntoView({ block: "center", inline: "nearest" });

    contador.textContent = `Passo ${indice + 1} de ${passos.length}`;
    titulo.textContent = passo.titulo;
    texto.textContent = passo.texto;
    voltar.hidden = indice === 0;
    const ultimo = indice === passos.length - 1;
    proximo.textContent = ultimo ? "Concluir 🎉" : indice === 0 ? "Começar" : "Próximo";
    // No passo que espera o clique na planta, o "Próximo" fica como opção secundária.
    proximo.classList.toggle("botao-secundario", passo.espera === "clique_planta");
    pular.hidden = ultimo;
    camada.dataset.passo = passo.id;

    camada.hidden = false;
    requestAnimationFrame(posicionar);
    balao.focus({ preventScroll: true });
  }

  function abrir() {
    mostrar(0);
  }

  function fechar() {
    atual = -1;
    alvo = null;
    camada.hidden = true;
    delete camada.dataset.passo;
  }

  async function finalizar(acao) {
    const passo = atual;
    fechar();
    try {
      await fetch("/api/tutorial", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ acao, passo }),
      });
    } catch (err) {
      console.error(err); // se falhar, o tutorial só aparece de novo na próxima visita
    }
  }

  function avancar() {
    if (!aberto()) return;
    if (atual === passos.length - 1) finalizar("concluir");
    else mostrar(atual + 1);
  }

  proximo.addEventListener("click", avancar);
  voltar.addEventListener("click", () => aberto() && atual > 0 && mostrar(atual - 1));
  pular.addEventListener("click", () => aberto() && finalizar("pular"));
  document.getElementById("abrir-tutorial").addEventListener("click", abrir);

  // Passo interativo: avança sozinho quando o clique na planta deu certo.
  document.addEventListener("cliqueerregue:planta-clicada", () => {
    if (!aberto() || avancando || passos[atual].espera !== "clique_planta") return;
    avancando = true;
    setTimeout(() => {
      if (avancando) avancar();
    }, 700);
  });

  document.addEventListener("keydown", (e) => {
    if (!aberto()) return;
    if (e.key === "ArrowRight") avancar();
    else if (e.key === "ArrowLeft" && atual > 0) mostrar(atual - 1);
  });

  window.addEventListener("resize", posicionar);
  window.addEventListener("scroll", posicionar, { passive: true });

  if (dados.pendente) setTimeout(abrir, 400);
})();

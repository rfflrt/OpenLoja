// Janela de confirmação para ações que não têm volta (ex.: excluir um
// produto). Mais visível que o confirm() do navegador, que alguns
// navegadores deixam bloquear. Precisa dos estilos .confirmacao (painel.css).
//
// confirmar({ titulo, mensagem, botao }) -> Promise<boolean>
// O foco começa em "Cancelar": um Enter apressado não apaga nada.
function confirmar({ titulo, mensagem, botao = "Excluir" }) {
  return new Promise((resolve) => {
    const fundo = document.createElement("div");
    fundo.className = "confirmacao";
    fundo.innerHTML = `
      <div class="confirmacao-caixa" role="alertdialog" aria-modal="true"
           aria-labelledby="confirmacao-titulo" aria-describedby="confirmacao-mensagem">
        <h2 id="confirmacao-titulo"></h2>
        <p id="confirmacao-mensagem"></p>
        <div class="confirmacao-acoes">
          <button type="button" class="secondary-btn" data-cancelar>Cancelar</button>
          <button type="button" class="primary-btn perigo-btn" data-confirmar></button>
        </div>
      </div>`;
    fundo.querySelector("h2").textContent = titulo;
    fundo.querySelector("p").textContent = mensagem;
    fundo.querySelector("[data-confirmar]").textContent = botao;
    document.body.appendChild(fundo);

    const anterior = document.activeElement;
    const cancelar = fundo.querySelector("[data-cancelar]");
    const confirmarBtn = fundo.querySelector("[data-confirmar]");
    cancelar.focus();

    function fechar(resposta) {
      fundo.remove();
      document.removeEventListener("keydown", aoTeclar, true);
      anterior?.focus?.();
      resolve(resposta);
    }
    function aoTeclar(e) {
      if (e.key === "Escape") {
        e.stopPropagation();
        fechar(false);
      } else if (e.key === "Tab") {
        // o foco fica preso entre os dois botões
        e.preventDefault();
        (document.activeElement === cancelar ? confirmarBtn : cancelar).focus();
      }
    }
    document.addEventListener("keydown", aoTeclar, true);
    cancelar.addEventListener("click", () => fechar(false));
    confirmarBtn.addEventListener("click", () => fechar(true));
    fundo.addEventListener("click", (e) => {
      if (e.target === fundo) fechar(false);
    });
  });
}

// texto padrão para excluir um produto
function confirmarExclusaoProduto(nome) {
  return confirmar({
    titulo: "Excluir produto?",
    mensagem:
      `"${nome}" será excluído junto com as fotos e sairá das vendas pendentes ` +
      "e dos carrinhos. Vendas já concluídas não mudam. Não dá para desfazer.",
    botao: "Excluir produto",
  });
}

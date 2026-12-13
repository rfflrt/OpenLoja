// "Receber pagamento" de uma venda fiado: valor e dia em que o dinheiro
// entrou. Usado nos Pedidos e na ficha do cliente. Precisa dos estilos de
// .modal (dashboardStyle.css).

const _moedaPagamento = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });

function _hojeISO() {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 10);
}

// abre o modal; resolve true se o pagamento foi registrado
function receberPagamento(reservaId, emAberto) {
  return new Promise((resolve) => {
    const fundo = document.createElement("div");
    fundo.className = "modal";
    fundo.innerHTML = `
      <form class="modal-content pagamento-form">
        <h2>Receber pagamento</h2>
        <p class="pagamento-falta">Falta pagar: <strong>${_moedaPagamento.format(emAberto)}</strong></p>
        <label class="campo"><span>Valor recebido</span>
          <input type="number" name="valor" min="0.01" step="0.01" inputmode="decimal" max="${emAberto}" value="${emAberto}" required>
        </label>
        <label class="campo"><span>Dia em que recebeu</span>
          <input type="date" name="data" max="${_hojeISO()}" value="${_hojeISO()}" required>
        </label>
        <div class="modal-actions">
          <button type="button" class="secondary-btn" data-cancelar>Cancelar</button>
          <button type="submit" class="primary-btn">Registrar</button>
        </div>
      </form>`;
    document.body.appendChild(fundo);
    const form = fundo.querySelector("form");
    form.valor.select();

    function fechar(salvou) {
      fundo.remove();
      document.removeEventListener("keydown", aoTeclar);
      resolve(salvou);
    }
    function aoTeclar(e) {
      if (e.key === "Escape") fechar(false);
    }
    document.addEventListener("keydown", aoTeclar);
    fundo.querySelector("[data-cancelar]").addEventListener("click", () => fechar(false));

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const botao = form.querySelector('[type="submit"]');
      botao.disabled = true;
      const resposta = await fetch(`/reservas/${reservaId}/pagamentos`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ valor: Number(form.valor.value), data: form.data.value }),
      });
      if (resposta.ok) {
        fechar(true);
      } else {
        const erro = await resposta.json().catch(() => ({}));
        alert(erro.detail || "Erro ao registrar o pagamento.");
        botao.disabled = false;
      }
    });
  });
}

// desfaz um pagamento lançado por engano; resolve true se removeu
async function removerPagamento(pagamentoId) {
  if (!confirm("Remover este pagamento? O valor volta a ficar em aberto.")) return false;
  const resposta = await fetch(`/pagamentos/${pagamentoId}`, { method: "DELETE" });
  if (!resposta.ok) {
    const erro = await resposta.json().catch(() => ({}));
    alert(erro.detail || "Erro ao remover o pagamento.");
  }
  return resposta.ok;
}

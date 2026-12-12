// Modal da ficha do cliente (templates/_cliente_modal.html): cria um cliente
// sem conta no site ou edita nome, telefone e observações.

const _fichaModal = document.getElementById("cliente-modal");
const _fichaForm = document.getElementById("cliente-form");
let _fichaResolver = null;
let _fichaId = null;

// resolve {id, nome} ao salvar, ou null se cancelado
function abrirFichaCliente({ id = null, nome = "", telefone = "", observacoes = "" } = {}) {
  _fichaId = id;
  document.getElementById("cliente-modal-titulo").textContent = id ? "Editar Cliente" : "Novo Cliente";
  _fichaForm.nome.value = nome;
  _fichaForm.telefone.value = telefone;
  _fichaForm.observacoes.value = observacoes;
  _fichaModal.classList.remove("hidden");
  _fichaForm.nome.focus();
  return new Promise((resolve) => {
    _fichaResolver = resolve;
  });
}

function _fecharFicha(resultado) {
  _fichaModal.classList.add("hidden");
  if (_fichaResolver) _fichaResolver(resultado);
  _fichaResolver = null;
}

document.getElementById("cliente-cancelar").addEventListener("click", () => _fecharFicha(null));
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !_fichaModal.classList.contains("hidden")) _fecharFicha(null);
});

_fichaForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const botao = _fichaForm.querySelector('[type="submit"]');
  botao.disabled = true;
  const resposta = await fetch(_fichaId ? `/clientes/${_fichaId}` : "/clientes", {
    method: _fichaId ? "PUT" : "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      nome: _fichaForm.nome.value,
      telefone: _fichaForm.telefone.value,
      observacoes: _fichaForm.observacoes.value,
    }),
  });
  botao.disabled = false;
  if (resposta.ok) {
    _fecharFicha(await resposta.json());
  } else {
    const erro = await resposta.json().catch(() => ({}));
    alert(erro.detail || "Erro ao salvar o cliente.");
  }
});

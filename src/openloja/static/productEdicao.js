// Ações do vendedor na página do produto: editar, duplicar e remover.
// Só é carregado para o vendedor (junto com produtoModal.js).

// ---- Editar produto (modal em produtoModal.js) ----
const editBtn = document.getElementById("edit-product-btn");

editBtn.addEventListener("click", () => {
  abrirModal({
    id: editBtn.dataset.id,
    nome: editBtn.dataset.nome,
    descricao: editBtn.dataset.descricao || "",
    categoria: editBtn.dataset.categoria || "",
    atributos: JSON.parse(editBtn.dataset.atributos || "[]"),
    quantidade: editBtn.dataset.quantidade,
    preco: editBtn.dataset.preco,
    custo: editBtn.dataset.custo || "",
  });
});

// aberto pelo "Duplicar" (?copia=<id do original>): a cópia já vem com o
// editor aberto; fechar sem salvar apaga a cópia e volta para o original
const origemDaCopia = new URLSearchParams(window.location.search).get("copia");
if (origemDaCopia) {
  history.replaceState(null, "", window.location.pathname);
  editBtn.click();
  copiaNaoSalva = { id: editBtn.dataset.id, voltarPara: `/product/${origemDaCopia}` };
  modalTitle.textContent = "Editar cópia";
  modalNome.select();
}

// ---- Duplicar (variações: outra cor, outro tamanho...) ----
const botaoDuplicar = document.getElementById("duplicate-product-btn");

botaoDuplicar.addEventListener("click", async () => {
  if (botaoDuplicar.disabled) return;
  botaoDuplicar.disabled = true;
  const resposta = await fetch(`/produtos/${botaoDuplicar.dataset.id}/duplicar`, {
    method: "POST",
  });
  if (!resposta.ok) {
    botaoDuplicar.disabled = false;
    alert("Erro ao duplicar o produto.");
    return;
  }
  const copia = await resposta.json();
  window.location.href = `/product/${copia.id}?copia=${botaoDuplicar.dataset.id}`;
});

// ---- Remover produto ----
document
  .getElementById("delete-product-btn")
  .addEventListener("click", async () => {
    if (!confirm("Tem certeza que deseja remover este produto?")) return;

    const produtoId = document.getElementById("delete-product-btn").dataset.id;

    const resposta = await fetch(`/produtos/${produtoId}`, {
      method: "DELETE",
    });

    if (resposta.ok) {
      window.location.href = "/stock";
    } else {
      alert("Erro ao remover o produto.");
    }
  });

// ---- Fotos ----
const galeria = document.getElementById("galeria-produto");
montarGaleria(
  galeria,
  JSON.parse(galeria.dataset.fotos),
  galeria.dataset.nome,
  JSON.parse(galeria.dataset.miniaturas),
);

// ---- Editar produto ----
const modal = document.getElementById("product-modal");
const modalId = document.getElementById("modal-produto-id");
const modalNome = document.getElementById("modal-nome");
const modalDescricao = document.getElementById("modal-descricao");
const modalCategoria = document.getElementById("modal-categoria");
const editorAtributos = criarEditorAtributos(document.getElementById("modal-atributos"));
const modalQuantidade = document.getElementById("modal-quantidade");
const modalPreco = document.getElementById("modal-preco");
// só existe para o vendedor logado
const modalCusto = document.getElementById("modal-custo");

const editBtn = document.getElementById("edit-product-btn");

editBtn.addEventListener("click", () => {
  modalId.value = editBtn.dataset.id;
  modalNome.value = editBtn.dataset.nome;
  modalDescricao.value = editBtn.dataset.descricao || "";
  modalCategoria.value = editBtn.dataset.categoria || "";
  editorAtributos.definir(JSON.parse(editBtn.dataset.atributos || "[]"));
  modalQuantidade.value = editBtn.dataset.quantidade;
  modalPreco.value = editBtn.dataset.preco;
  if (modalCusto) modalCusto.value = editBtn.dataset.custo || "";
  modal.classList.remove("hidden");
});

document.getElementById("modal-cancel").addEventListener("click", () => {
  modal.classList.add("hidden");
});

// aberto pelo "Duplicar": a cópia já vem com o editor aberto
if (new URLSearchParams(window.location.search).has("editar")) {
  history.replaceState(null, "", window.location.pathname);
  editBtn.click();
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
  window.location.href = `/product/${copia.id}?editar=1`;
});

// travado enquanto salva: um segundo clique gravaria tudo duas vezes
const botaoSalvar = document.getElementById("modal-save");

botaoSalvar.addEventListener("click", async () => {
  if (botaoSalvar.disabled) return;
  botaoSalvar.disabled = true;
  botaoSalvar.textContent = "Salvando…";
  try {
    await salvarProduto();
  } finally {
    botaoSalvar.disabled = false;
    botaoSalvar.textContent = "Salvar";
  }
});

async function salvarProduto() {
  let atributos;
  try {
    atributos = editorAtributos.pares();
  } catch (erro) {
    alert(erro.message);
    return;
  }

  const dados = {
    nome: modalNome.value,
    descricao: modalDescricao.value,
    categoria: modalCategoria.value,
    quantidade_em_estoque: Number(modalQuantidade.value),
    preco: Number(modalPreco.value),
  };
  if (modalCusto) dados.preco_custo = Number(modalCusto.value);

  const resposta = await fetch(`/produtos/${modalId.value}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(dados),
  });

  if (!resposta.ok) {
    alert("Erro ao salvar o produto.");
    return;
  }

  try {
    await salvarAtributos(modalId.value, atributos);
  } catch (erro) {
    alert(`O produto foi salvo, mas houve um problema com os atributos: ${erro.message}`);
  }
  window.location.reload();
}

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

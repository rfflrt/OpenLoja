// ---- Busca em tempo real ----
document.getElementById("stock-search").addEventListener("input", (e) => {
  const termo = e.target.value.toLowerCase();
  document
    .querySelectorAll("#stock-table tbody tr[data-nome]")
    .forEach((linha) => {
      const nome = linha.dataset.nome;
      linha.style.display = nome.includes(termo) ? "" : "none";
    });
});

// ---- Modal (adicionar / editar) ----
const modal = document.getElementById("product-modal");
const modalTitle = document.getElementById("modal-title");
const modalId = document.getElementById("modal-produto-id");
const modalNome = document.getElementById("modal-nome");
const modalDescricao = document.getElementById("modal-descricao");
const modalCategoria = document.getElementById("modal-categoria");
const modalTag = document.getElementById("modal-tag");
const modalQuantidade = document.getElementById("modal-quantidade");
const modalPreco = document.getElementById("modal-preco");
const modalCusto = document.getElementById("modal-custo");
const inputImagem = document.getElementById("modal-imagem");
const gradeFotos = document.getElementById("modal-fotos");

const MAX_FOTOS = 10;

// Fotos mostradas no modal. As mudanças só valem ao salvar:
// {id, url} = já salva; {arquivo, url} = nova, ainda não enviada.
// A primeira da lista é a principal.
let fotos = [];
let fotosRemovidas = []; // ids de fotos salvas que o usuário tirou

function renderizarFotos() {
  gradeFotos.innerHTML = "";
  fotos.forEach((foto, i) => {
    const item = document.createElement("div");
    item.className = `foto-item${i === 0 ? " principal" : ""}`;

    const img = document.createElement("img");
    img.src = foto.url;
    img.alt = `Foto ${i + 1}`;
    item.appendChild(img);

    if (i === 0) {
      const selo = document.createElement("span");
      selo.className = "foto-selo";
      selo.textContent = "Principal";
      item.appendChild(selo);
    } else {
      const principal = document.createElement("button");
      principal.type = "button";
      principal.className = "foto-acao foto-principal";
      principal.title = "Tornar principal";
      principal.setAttribute("aria-label", `Tornar a foto ${i + 1} principal`);
      principal.textContent = "★";
      principal.addEventListener("click", () => {
        fotos.unshift(...fotos.splice(i, 1));
        renderizarFotos();
      });
      item.appendChild(principal);
    }

    const remover = document.createElement("button");
    remover.type = "button";
    remover.className = "foto-acao foto-remover";
    remover.title = "Remover foto";
    remover.setAttribute("aria-label", `Remover a foto ${i + 1}`);
    remover.textContent = "×";
    remover.addEventListener("click", () => {
      const [tirada] = fotos.splice(i, 1);
      if (tirada.id) fotosRemovidas.push(tirada.id);
      else URL.revokeObjectURL(tirada.url);
      renderizarFotos();
    });
    item.appendChild(remover);

    gradeFotos.appendChild(item);
  });
}

async function carregarFotos(produtoId) {
  if (!produtoId) return;
  const resposta = await fetch(`/produtos/${produtoId}/imagens`);
  if (!resposta.ok) return;
  // o modal pode ter sido reaberto para outro produto enquanto carregava
  if (modalId.value !== String(produtoId)) return;
  fotos = (await resposta.json()).map((f) => ({ id: f.id, url: f.miniatura || f.url }));
  renderizarFotos();
}

inputImagem.addEventListener("change", () => {
  const novos = [...inputImagem.files];
  inputImagem.value = ""; // permite escolher o mesmo arquivo de novo

  const espaco = MAX_FOTOS - fotos.length;
  if (novos.length > espaco) {
    alert(`Cada produto pode ter até ${MAX_FOTOS} fotos.`);
  }
  for (const arquivo of novos.slice(0, Math.max(espaco, 0))) {
    fotos.push({ arquivo, url: URL.createObjectURL(arquivo) });
  }
  renderizarFotos();
});

// envia as mudanças de fotos depois que o produto foi salvo
async function salvarFotos(produtoId) {
  for (const id of fotosRemovidas) {
    await fetch(`/produtos/${produtoId}/imagens/${id}`, { method: "DELETE" });
  }

  const novas = fotos.filter((f) => f.arquivo);
  let enviadas = [];
  if (novas.length) {
    const dados = new FormData();
    novas.forEach((f) => dados.append("imagens", f.arquivo));
    const resposta = await fetch(`/produtos/${produtoId}/imagens`, {
      method: "POST",
      body: dados,
    });
    if (!resposta.ok) {
      const erro = await resposta.json().catch(() => ({}));
      throw new Error(erro.detail || "Erro ao enviar as fotos.");
    }
    // as novas entram no fim, na ordem em que foram enviadas
    enviadas = (await resposta.json()).slice(-novas.length);
  }

  // a principal escolhida no modal
  const primeira = fotos[0];
  if (!primeira) return;
  const idPrincipal = primeira.id ?? enviadas[novas.indexOf(primeira)]?.id;
  if (idPrincipal) {
    await fetch(`/produtos/${produtoId}/imagens/${idPrincipal}/principal`, {
      method: "PUT",
    });
  }
}

function abrirModal({
  id = "",
  nome = "",
  descricao = "",
  categoria = "",
  tag = "",
  quantidade = "",
  preco = "",
  custo = "",
} = {}) {
  modalTitle.textContent = id ? "Editar Produto" : "Adicionar Produto";

  modalId.value = id;
  modalNome.value = nome;
  modalQuantidade.value = quantidade;
  modalPreco.value = preco;
  modalCusto.value = custo;
  modalDescricao.value = descricao;
  modalCategoria.value = categoria;
  modalTag.value = tag;

  inputImagem.value = "";
  fotos.forEach((f) => f.arquivo && URL.revokeObjectURL(f.url));
  fotos = [];
  fotosRemovidas = [];
  renderizarFotos();
  carregarFotos(id);

  modal.classList.remove("hidden");
}

function fecharModal() {
  modal.classList.add("hidden");
}

document
  .getElementById("add-product-btn")
  .addEventListener("click", () => abrirModal());
document.getElementById("modal-cancel").addEventListener("click", fecharModal);

document.querySelectorAll(".edit-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const linha = btn.closest("tr");
    abrirModal({
      id: btn.dataset.id,
      nome: linha.querySelector(".product-name").textContent,
      descricao: linha.dataset.descricao,
      categoria: linha.dataset.categoria,
      tag: linha.dataset.tag,
      quantidade: linha.dataset.quantidade,
      preco: linha.dataset.preco,
      custo: linha.dataset.custo,
    });
  });
});

document.getElementById("modal-save").addEventListener("click", async () => {
  const dados = {
    nome: modalNome.value,
    descricao: modalDescricao.value,
    categoria: modalCategoria.value,
    tag: modalTag.value,
    quantidade_em_estoque: Number(modalQuantidade.value),
    preco: Number(modalPreco.value),
    preco_custo: Number(modalCusto.value),
  };

  const resposta = await fetch(
    modalId.value ? `/produtos/${modalId.value}` : "/produtos",
    {
      method: modalId.value ? "PUT" : "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(dados),
    },
  );

  if (!resposta.ok) {
    alert("Erro ao salvar o produto.");
    return;
  }

  const produto = await resposta.json();

  const id = modalId.value || produto.id;

  try {
    await salvarFotos(id);
  } catch (erro) {
    alert(`O produto foi salvo, mas houve um problema com as fotos: ${erro.message}`);
  }

  window.location.reload();
});

// ---- Deletar produto ----
document.querySelectorAll(".delete-btn").forEach((btn) => {
  btn.addEventListener("click", async () => {
    if (!confirm("Tem certeza que deseja remover este produto?")) return;

    // ATUALIZAR COM A ROTA DE DELETAR PRODUTO
    const resposta = await fetch(`/produtos/${btn.dataset.id}`, {
      method: "DELETE",
    });

    if (resposta.ok) {
      btn.closest("tr").remove();
    } else {
      alert("Erro ao remover o produto.");
    }
  });
});

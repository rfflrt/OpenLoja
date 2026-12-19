// ---- Lista paginada e busca (no servidor, em todos os produtos) ----
const corpoTabela = document.getElementById("stock-linhas");
const campoBusca = document.getElementById("stock-search");
const indicadorCarregando = document.getElementById("stock-carregando");
const rodapeLista = document.querySelector(".paginacao");
const contagem = document.getElementById("stock-contagem");
const avisoVazio = document.getElementById("stock-vazio");
const filtrosSituacao = document.querySelectorAll('input[name="filtro-situacao"]');

// situação marcada ("" = todas)
function situacaoAtual() {
  return [...filtrosSituacao].find((f) => f.checked)?.value ?? "";
}

let carregados = corpoTabela.querySelectorAll("tr[data-id]").length;
let totalProdutos = Number(contagem.textContent.split(" de ")[1]?.split(" ")[0]) || 0;
let pedidoAtual = 0; // descarta respostas de buscas antigas
let listaFiltrada = false; // a lista na tela é resultado de uma busca
let carregando = false;
let rodapeVisivel = false;

async function carregarLinhas({ substituir }) {
  const busca = campoBusca.value.trim();
  const situacao = situacaoAtual();
  const inicio = substituir ? 0 : carregados;
  const pedido = ++pedidoAtual;
  carregando = true;
  indicadorCarregando.hidden = false;

  let dados;
  try {
    const resposta = await fetch(
      `/stock/linhas?busca=${encodeURIComponent(busca)}&inicio=${inicio}` +
        `&situacao=${situacao}`,
    );
    if (!resposta.ok) throw new Error(resposta.status);
    dados = await resposta.json();
  } catch {
    if (pedido === pedidoAtual) {
      carregando = false;
      indicadorCarregando.hidden = true;
      alert("Erro ao carregar os produtos.");
    }
    return;
  }
  if (pedido !== pedidoAtual) return;
  carregando = false;
  indicadorCarregando.hidden = true;

  if (substituir) {
    corpoTabela.innerHTML = dados.html;
    carregados = dados.quantidade;
    listaFiltrada = busca !== "";
  } else {
    corpoTabela.insertAdjacentHTML("beforeend", dados.html);
    carregados += dados.quantidade;
  }

  avisoVazio.hidden = carregados > 0;
  avisoVazio.textContent = busca || situacao ? "Nenhum produto encontrado." : "Nenhum produto registrado.";
  totalProdutos = dados.total;
  contagem.textContent = `${carregados} de ${totalProdutos} produtos`;
  // a tela ainda não encheu: o rodapé continua visível, então busca mais
  carregarMaisSeVisivel();
}

// carregamento automático: quando o rodapé da lista aparece na tela,
// busca a próxima página
function carregarMaisSeVisivel() {
  if (rodapeVisivel && !carregando && carregados < totalProdutos) {
    carregarLinhas({ substituir: false });
  }
}

new IntersectionObserver(
  ([entrada]) => {
    rodapeVisivel = entrada.isIntersecting;
    carregarMaisSeVisivel();
  },
  { rootMargin: "300px" },
).observe(rodapeLista);

let esperaBusca;
campoBusca.addEventListener("input", () => {
  clearTimeout(esperaBusca);
  esperaBusca = setTimeout(() => carregarLinhas({ substituir: true }), 250);
});

// uma situação por vez: marcar uma tag desmarca as outras (clicar na
// marcada a desmarca e volta a mostrar todas). Fica no endereço, então
// sobrevive ao recarregar depois de salvar um produto.
filtrosSituacao.forEach((filtro) =>
  filtro.addEventListener("change", () => {
    if (filtro.checked) {
      filtrosSituacao.forEach((outro) => {
        if (outro !== filtro) outro.checked = false;
      });
    }
    const url = new URL(window.location.href);
    if (situacaoAtual()) url.searchParams.set("situacao", situacaoAtual());
    else url.searchParams.delete("situacao");
    history.replaceState(null, "", url);
    carregarLinhas({ substituir: true });
  }),
);

// ao voltar para a página (botão "voltar" ou recarregar), a busca é
// cancelada e a lista volta completa
window.addEventListener("pageshow", () => {
  clearTimeout(esperaBusca);
  campoBusca.value = "";
  if (listaFiltrada) carregarLinhas({ substituir: true });
});

// ---- Duplicar (variações: outra cor, outro tamanho...) ----
async function duplicarProduto(botao) {
  if (botao.disabled) return;
  botao.disabled = true;
  let copia;
  try {
    const resposta = await fetch(`/produtos/${botao.dataset.id}/duplicar`, {
      method: "POST",
    });
    if (!resposta.ok) throw new Error(resposta.status);
    copia = await resposta.json();
  } catch {
    alert("Erro ao duplicar o produto.");
    return;
  } finally {
    botao.disabled = false;
  }

  copiaNaoSalva = { id: copia.id };
  abrirModal({
    id: copia.id,
    nome: copia.nome,
    descricao: copia.descricao,
    categoria: copia.categoria,
    atributos: copia.atributos,
    quantidade: copia.quantidade_em_estoque,
    preco: copia.preco,
    custo: copia.preco_custo,
  });
  modalTitle.textContent = "Editar cópia";
  modalNome.select();
}

document
  .getElementById("add-product-btn")
  .addEventListener("click", () => abrirModal());

// Editar/Deletar por delegação: vale também para as linhas que chegam
// depois (busca e carregamento ao rolar)
corpoTabela.addEventListener("click", (evento) => {
  const editar = evento.target.closest(".edit-btn");
  if (editar) {
    const linha = editar.closest("tr");
    abrirModal({
      id: editar.dataset.id,
      nome: linha.querySelector(".product-name").textContent,
      descricao: linha.dataset.descricao,
      categoria: linha.dataset.categoria,
      atributos: JSON.parse(linha.dataset.atributos || "[]"),
      quantidade: linha.dataset.quantidade,
      preco: linha.dataset.preco,
      custo: linha.dataset.custo,
    });
    return;
  }

  const duplicar = evento.target.closest(".duplicate-btn");
  if (duplicar) {
    duplicarProduto(duplicar);
    return;
  }

  const deletar = evento.target.closest(".delete-btn");
  if (deletar) removerProduto(deletar);
});

// ---- Deletar produto ----
async function removerProduto(btn) {
  const nome = btn.closest("tr").querySelector(".product-name").textContent;
  if (!(await confirmarExclusaoProduto(nome))) return;

  const resposta = await fetch(`/produtos/${btn.dataset.id}`, {
    method: "DELETE",
  });

  if (resposta.ok) {
    btn.closest("tr").remove();
    carregados -= 1;
    totalProdutos -= 1;
    contagem.textContent = `${carregados} de ${totalProdutos} produtos`;
    avisoVazio.hidden = carregados > 0;
  } else {
    alert("Erro ao remover o produto.");
  }
}

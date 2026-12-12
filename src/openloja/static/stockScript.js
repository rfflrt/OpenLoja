// ---- Lista paginada e busca (no servidor, em todos os produtos) ----
const corpoTabela = document.getElementById("stock-linhas");
const campoBusca = document.getElementById("stock-search");
const indicadorCarregando = document.getElementById("stock-carregando");
const rodapeLista = document.querySelector(".paginacao");
const contagem = document.getElementById("stock-contagem");
const avisoVazio = document.getElementById("stock-vazio");

let carregados = corpoTabela.querySelectorAll("tr[data-id]").length;
let totalProdutos = Number(contagem.textContent.split(" de ")[1]?.split(" ")[0]) || 0;
let pedidoAtual = 0; // descarta respostas de buscas antigas
let carregando = false;
let rodapeVisivel = false;

async function carregarLinhas({ substituir }) {
  const busca = campoBusca.value.trim();
  const inicio = substituir ? 0 : carregados;
  const pedido = ++pedidoAtual;
  carregando = true;
  indicadorCarregando.hidden = false;

  let dados;
  try {
    const resposta = await fetch(
      `/stock/linhas?busca=${encodeURIComponent(busca)}&inicio=${inicio}`,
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
    buscaNaUrl(busca);
  } else {
    corpoTabela.insertAdjacentHTML("beforeend", dados.html);
    carregados += dados.quantidade;
  }

  avisoVazio.hidden = carregados > 0;
  avisoVazio.textContent = busca ? "Nenhum produto encontrado." : "Nenhum produto registrado.";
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

// a busca fica na URL (?busca=...): ao abrir um item e voltar, ou ao
// recarregar, a página vem com a mesma busca e os mesmos resultados
function buscaNaUrl(busca) {
  const url = new URL(location.href);
  if (busca) url.searchParams.set("busca", busca);
  else url.searchParams.delete("busca");
  history.replaceState(history.state, "", url);
}

// voltando pelo histórico, o navegador pode restaurar a lista filtrada mas
// limpar o campo (autocomplete="off"): o texto volta a partir da URL
window.addEventListener("pageshow", () => {
  campoBusca.value = new URLSearchParams(location.search).get("busca") || "";
});

let esperaBusca;
campoBusca.addEventListener("input", () => {
  clearTimeout(esperaBusca);
  esperaBusca = setTimeout(() => carregarLinhas({ substituir: true }), 250);
});

// ---- Modal (adicionar / editar) ----
const modal = document.getElementById("product-modal");
const modalTitle = document.getElementById("modal-title");
const modalId = document.getElementById("modal-produto-id");
const modalNome = document.getElementById("modal-nome");
const modalDescricao = document.getElementById("modal-descricao");
const modalCategoria = document.getElementById("modal-categoria");
const editorAtributos = criarEditorAtributos(document.getElementById("modal-atributos"));
const modalQuantidade = document.getElementById("modal-quantidade");
const modalPreco = document.getElementById("modal-preco");
const modalCusto = document.getElementById("modal-custo");
const inputImagem = document.getElementById("modal-imagem");
const gradeFotos = document.getElementById("modal-fotos");

const MAX_FOTOS = 10;

// Fotos mostradas no modal. As mudanças só valem ao salvar:
// {id, url, original} = já salva; {arquivo, url, original} = nova, ainda não
// enviada. "original" é a foto inteira, de onde sai um novo recorte (✂).
// A primeira da lista é a principal.
let fotos = [];
let fotosRemovidas = []; // ids de fotos salvas que o usuário tirou
let idsSalvos = []; // ids das fotos no servidor, na ordem de lá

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
      selo.textContent = "★";
      selo.title = "Foto principal";
      selo.setAttribute("role", "img");
      selo.setAttribute("aria-label", "Foto principal");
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

    const ajustar = document.createElement("button");
    ajustar.type = "button";
    ajustar.className = "foto-acao foto-ajustar";
    ajustar.title = "Ajustar recorte";
    ajustar.setAttribute("aria-label", `Ajustar o recorte da foto ${i + 1}`);
    ajustar.textContent = "✂";
    ajustar.addEventListener("click", () => recortarDeNovo(foto));
    item.appendChild(ajustar);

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
  const salvas = await resposta.json();
  idsSalvos = salvas.map((f) => f.id);
  fotos = salvas.map((f) => ({
    id: f.id,
    url: f.miniatura || f.url,
    original: f.url,
  }));
  renderizarFotos();
}

// formatos da moldura de recorte: os cards da vitrine são quadrados
const FORMATOS_FOTO = [
  FORMATO_QUADRADO,
  { rotulo: "3:4", proporcao: 3 / 4 },
  { rotulo: "4:3", proporcao: 4 / 3 },
  FORMATO_ORIGINAL,
];

inputImagem.addEventListener("change", async () => {
  const novos = [...inputImagem.files];
  inputImagem.value = ""; // permite escolher o mesmo arquivo de novo

  const espaco = MAX_FOTOS - fotos.length;
  if (novos.length > espaco) {
    alert(`Cada produto pode ter até ${MAX_FOTOS} fotos.`);
  }
  const escolhidos = novos.slice(0, Math.max(espaco, 0));

  // uma foto de cada vez passa pelo recorte; "pular" deixa a foto de fora
  for (const [i, original] of escolhidos.entries()) {
    const varias = escolhidos.length > 1;
    const arquivo = await recortarImagem(original, {
      formatos: FORMATOS_FOTO,
      titulo: varias ? `Ajustar foto ${i + 1} de ${escolhidos.length}` : "Ajustar foto",
      cancelar: varias ? "Pular esta foto" : "Cancelar",
    });
    // o modal pode ter sido fechado/reaberto enquanto recortava
    if (modal.classList.contains("hidden")) return;
    if (!arquivo) continue;
    fotos.push({ arquivo, url: URL.createObjectURL(arquivo), original });
    renderizarFotos();
  }
});

// novo recorte a partir da foto inteira; numa foto já salva, a versão
// recortada a substitui quando o produto for salvo
async function recortarDeNovo(foto) {
  let original = foto.original;
  if (typeof original === "string") {
    const resposta = await fetch(original);
    if (!resposta.ok) {
      alert("Não foi possível abrir essa foto.");
      return;
    }
    const blob = await resposta.blob();
    original = new File([blob], "foto", { type: blob.type });
  }

  const arquivo = await recortarImagem(original, {
    formatos: FORMATOS_FOTO,
    titulo: "Ajustar foto",
  });
  const posicao = fotos.indexOf(foto);
  if (!arquivo || posicao === -1) return;

  if (foto.id) fotosRemovidas.push(foto.id);
  else URL.revokeObjectURL(foto.url);
  fotos[posicao] = { arquivo, url: URL.createObjectURL(arquivo), original };
  renderizarFotos();
}

// envia as mudanças de fotos depois que o produto foi salvo
async function salvarFotos(produtoId) {
  // remoções juntas, mas antes do envio (o limite de fotos conta as antigas)
  await Promise.all(
    fotosRemovidas.map((id) =>
      fetch(`/produtos/${produtoId}/imagens/${id}`, { method: "DELETE" }),
    ),
  );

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
  // no servidor as fotos ficam na ordem antiga, sem as removidas, e as novas
  // no fim: só precisa avisar se a primeira de lá não for a escolhida
  const primeiraNoServidor =
    idsSalvos.find((id) => !fotosRemovidas.includes(id)) ?? enviadas[0]?.id;
  if (idPrincipal && idPrincipal !== primeiraNoServidor) {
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
  atributos = [],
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
  editorAtributos.definir(atributos);

  inputImagem.value = "";
  fotos.forEach((f) => f.arquivo && URL.revokeObjectURL(f.url));
  fotos = [];
  fotosRemovidas = [];
  idsSalvos = [];
  renderizarFotos();
  carregarFotos(id);

  modal.classList.remove("hidden");
}

function fecharModal() {
  modal.classList.add("hidden");
  // a cópia criada pelo "Duplicar" já existe: mostra ela na lista
  if (recarregarAoFechar) window.location.reload();
}

// ---- Duplicar (variações: outra cor, outro tamanho...) ----
let recarregarAoFechar = false;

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

  recarregarAoFechar = true;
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
document.getElementById("modal-cancel").addEventListener("click", fecharModal);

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

// enquanto salva, o botão fica travado: um segundo clique criaria o produto
// de novo ou gravaria os atributos duas vezes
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
  // produto novo já criado: se algo abaixo falhar, salvar de novo edita este
  // em vez de criar outro
  modalId.value = id;

  // atributos e fotos não dependem um do outro: vão ao mesmo tempo
  const [erroAtributos, erroFotos] = await Promise.all([
    salvarAtributos(id, atributos).then(() => null, (erro) => erro),
    salvarFotos(id).then(() => null, (erro) => erro),
  ]);
  if (erroAtributos) {
    alert(`O produto foi salvo, mas houve um problema com os atributos: ${erroAtributos.message}`);
  }
  if (erroFotos) {
    alert(`O produto foi salvo, mas houve um problema com as fotos: ${erroFotos.message}`);
  }

  window.location.reload();
}

// ---- Deletar produto ----
async function removerProduto(btn) {
  if (!confirm("Tem certeza que deseja remover este produto?")) return;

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

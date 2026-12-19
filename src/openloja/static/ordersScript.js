// escapa texto vindo do servidor antes de inseri-lo em HTML
// (nomes, avaliações etc. são digitados por usuários)
function escapeHtml(valor) {
  return String(valor ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

// ---- Lista paginada e busca (no servidor, em todos os pedidos) ----
const corpoTabela = document.getElementById("orders-linhas");
const campoBusca = document.getElementById("orders-search");
const contagem = document.getElementById("orders-contagem");
const avisoVazio = document.getElementById("orders-vazio");
const indicadorCarregando = document.getElementById("orders-carregando");
const rodapeLista = document.querySelector(".paginacao");

let carregados = corpoTabela.querySelectorAll("tr[data-id]").length;
let totalPedidos = Number(contagem.textContent.split(" de ")[1]?.split(" ")[0]) || 0;
let pedidoAtual = 0; // descarta respostas de buscas antigas
let listaFiltrada = false; // a lista na tela é resultado de uma busca
let carregando = false;
let rodapeVisivel = false;

function atualizarContagem() {
  contagem.textContent = `${carregados} de ${totalPedidos} vendas`;
  avisoVazio.hidden = carregados > 0;
}

const filtrosStatus = document.querySelectorAll('input[name="filtro-status"]');

const botaoLimparFiltro = document.getElementById("filtro-limpar");
const filtroDe = document.getElementById("filtro-de");
const filtroAte = document.getElementById("filtro-ate");

// parâmetros de filtro (situação e período) para a URL e as buscas
function parametrosFiltro() {
  const params = new URLSearchParams();
  const status = statusAtual();
  if (status) params.set("status", status);
  if (filtroDe.value) params.set("de", filtroDe.value);
  if (filtroAte.value) params.set("ate", filtroAte.value);
  return params;
}

// situação marcada ("" = todas)
function statusAtual() {
  return [...filtrosStatus]
    .filter((f) => f.checked)
    .map((f) => f.value)
    .join(",");
}

// a página seguinte pode começar no mesmo dia em que a anterior terminou:
// o cabeçalho desse dia não se repete
function acrescentarLinhas(html) {
  const modelo = document.createElement("template");
  modelo.innerHTML = html;
  const primeiro = modelo.content.querySelector("tr");
  const separadores = corpoTabela.querySelectorAll("tr.dia-sep");
  const ultimo = separadores[separadores.length - 1];
  if (primeiro?.classList.contains("dia-sep") && ultimo?.dataset.dia === primeiro.dataset.dia) {
    primeiro.remove();
  }
  corpoTabela.append(modelo.content);
}

async function carregarLinhas({ substituir }) {
  const busca = campoBusca.value.trim();
  const filtros = parametrosFiltro();
  const inicio = substituir ? 0 : carregados;
  const pedido = ++pedidoAtual;
  carregando = true;
  indicadorCarregando.hidden = false;

  let dados;
  try {
    const resposta = await fetch(
      `/orders/linhas?busca=${encodeURIComponent(busca)}&inicio=${inicio}&${filtros}`,
    );
    if (!resposta.ok) throw new Error(resposta.status);
    dados = await resposta.json();
  } catch {
    if (pedido === pedidoAtual) {
      carregando = false;
      indicadorCarregando.hidden = true;
      alert("Erro ao carregar as vendas.");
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
    acrescentarLinhas(dados.html);
    carregados += dados.quantidade;
  }
  totalPedidos = dados.total;
  avisoVazio.textContent =
    busca || filtros.toString() ? "Nenhuma venda encontrada." : "Nenhuma venda registrada.";
  atualizarContagem();
  // a tela ainda não encheu: o rodapé continua visível, então busca mais
  carregarMaisSeVisivel();
}

// carregamento automático: quando o rodapé da lista aparece na tela,
// busca a próxima página
function carregarMaisSeVisivel() {
  if (rodapeVisivel && !carregando && carregados < totalPedidos) {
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

// o filtro fica no endereço: sobrevive ao recarregar depois de efetivar,
// receber etc.
function aplicarFiltro() {
  const filtros = parametrosFiltro();
  const url = new URL(window.location.href);
  url.search = filtros.toString();
  history.replaceState(null, "", url);
  botaoLimparFiltro.hidden = filtros.toString() === "";
  carregarLinhas({ substituir: true });
}

// uma situação por vez: marcar uma tag desmarca as outras
// (clicar na marcada a desmarca e volta a mostrar todas)
filtrosStatus.forEach((filtro) =>
  filtro.addEventListener("change", () => {
    if (filtro.checked) {
      filtrosStatus.forEach((outro) => {
        if (outro !== filtro) outro.checked = false;
      });
    }
    aplicarFiltro();
  }),
);

// período: "até" não fica antes de "de" (escolher um ajusta o outro)
filtroDe.addEventListener("change", () => {
  if (filtroDe.value && filtroAte.value && filtroAte.value < filtroDe.value) {
    filtroAte.value = filtroDe.value;
  }
  aplicarFiltro();
});
filtroAte.addEventListener("change", () => {
  if (filtroDe.value && filtroAte.value && filtroAte.value < filtroDe.value) {
    filtroDe.value = filtroAte.value;
  }
  aplicarFiltro();
});

botaoLimparFiltro.addEventListener("click", () => {
  filtrosStatus.forEach((f) => (f.checked = false));
  filtroDe.value = "";
  filtroAte.value = "";
  aplicarFiltro();
});

// clicar na tag de um pedido mostra só os daquela situação
// (clicar de novo, com ela já sendo o único filtro, volta a mostrar todos)
corpoTabela.addEventListener("click", (evento) => {
  const tag = evento.target.closest(".tag-filtravel");
  if (!tag) return;
  const sozinha = statusAtual() === tag.dataset.filtro;
  filtrosStatus.forEach((f) => (f.checked = !sozinha && f.value === tag.dataset.filtro));
  aplicarFiltro();
  window.scrollTo({ top: 0, behavior: "smooth" });
});

// ao voltar para a página (botão "voltar" ou recarregar), a busca é
// cancelada e a lista volta completa
window.addEventListener("pageshow", () => {
  clearTimeout(esperaBusca);
  campoBusca.value = "";
  if (listaFiltrada) carregarLinhas({ substituir: true });
});

// ---- Modal (nova / editar reserva) ----
const modal = document.getElementById("order-modal");
const modalTitle = document.getElementById("order-modal-title");
const modalReservaId = document.getElementById("modal-reserva-id");
const modalCliente = document.getElementById("modal-cliente");
const buscaProduto = document.getElementById("modal-produto-busca");
const resultadosBusca = document.getElementById("modal-produto-resultados");
const modalQuantidade = document.getElementById("modal-quantidade");
const itemsList = document.getElementById("order-items-list");
const itemsEmpty = document.getElementById("order-items-empty");
const totalEl = document.getElementById("order-total");
const campoCliente = document.getElementById("campo-cliente");
const campoPresencial = document.getElementById("campo-presencial");
const modalNomeComprador = document.getElementById("modal-nome-comprador");
const modalNovoTelefone = document.getElementById("modal-novo-telefone");
const modalNovoObservacoes = document.getElementById("modal-novo-observacoes");
const campoEfetivar = document.getElementById("campo-efetivar");
const campoData = document.getElementById("campo-data");
const modalData = document.getElementById("modal-data");
const avisoRetroativa = document.getElementById("aviso-retroativa");

// "AAAA-MM-DD" de hoje no fuso do aparelho (toISOString usaria UTC)
function hojeLocal() {
  const agora = new Date();
  agora.setMinutes(agora.getMinutes() - agora.getTimezoneOffset());
  return agora.toISOString().slice(0, 10);
}

modalData.addEventListener("input", () => {
  avisoRetroativa.hidden = !modalData.value || modalData.value === hojeLocal();
});
const modalEfetivar = document.getElementById("modal-efetivar");
const campoValorEfetivo = document.getElementById("campo-valor-efetivo");
const modalValorEfetivo = document.getElementById("modal-valor-efetivo");
const campoValorPago = document.getElementById("campo-valor-pago");
const modalValorPago = document.getElementById("modal-valor-pago");
const radiosTipo = document.querySelectorAll('input[name="tipo-comprador"]');
const campoValorSemItens = document.getElementById("campo-valor-sem-itens");
const modalValorSemItens = document.getElementById("modal-valor-sem-itens");
const modalCustoSemItens = document.getElementById("modal-custo-sem-itens");
const totalRow = document.getElementById("order-total-row");

// [{id, nome, preco, categoria, atributos, estoque}], ordenados por nome
const PRODUTOS = JSON.parse(document.getElementById("produtos-data").textContent);

function tipoComprador() {
  return document.querySelector('input[name="tipo-comprador"]:checked').value;
}

// mostra o seletor de cliente ou o campo de nome, conforme o tipo
function atualizarTipoComprador() {
  const presencial = tipoComprador() === "presencial";
  campoCliente.hidden = presencial;
  campoPresencial.hidden = !presencial;
}

function atualizarCampoValor() {
  // sem itens, o "valor da venda" já é o valor cobrado
  campoValorEfetivo.hidden = !modalEfetivar.checked || itensReserva.length === 0;
  // o comprador sempre tem ficha (o não cadastrado é cadastrado agora): fiado vale
  campoValorPago.hidden = !modalEfetivar.checked;
}

radiosTipo.forEach((radio) =>
  radio.addEventListener("change", () => {
    atualizarTipoComprador();
    atualizarCampoValor();
    (tipoComprador() === "presencial" ? modalNomeComprador : modalCliente).focus();
  }),
);
modalEfetivar.addEventListener("change", atualizarCampoValor);

let itensReserva = []; // [{produto_id, nome, preco, quantidade}]

const moeda = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
function formatarMoeda(valor) {
  return moeda.format(valor);
}

// miniatura do produto (ou um quadrado vazio, se não tiver foto)
const fotoPorProduto = new Map(PRODUTOS.map((p) => [p.id, p.imagem]));
function miniaturaHtml(produtoId) {
  const imagem = fotoPorProduto.get(produtoId);
  return imagem
    ? `<img class="stock-thumb" src="${escapeHtml(imagem)}" alt="" loading="lazy" decoding="async">`
    : '<span class="stock-thumb stock-thumb-vazia" aria-hidden="true"></span>';
}

function renderizarItens() {
  itemsList.querySelectorAll(".order-item-row").forEach((el) => el.remove());

  const semItens = itensReserva.length === 0;
  itemsEmpty.style.display = semItens ? "block" : "none";
  campoValorSemItens.hidden = !semItens;
  totalRow.hidden = semItens;
  atualizarCampoValor();

  itensReserva.forEach((item, indice) => {
    const linha = document.createElement("div");
    linha.className = "order-item-row";
    linha.innerHTML = `
      ${miniaturaHtml(item.produto_id)}
      <span class="order-item-nome">${escapeHtml(item.nome)} <span class="order-item-qtd">x${item.quantidade}</span></span>
      <span class="order-item-subtotal">${formatarMoeda(item.preco * item.quantidade)}</span>
      <button type="button" class="order-item-remove" data-indice="${indice}" title="Remover">&times;</button>
    `;
    itemsList.appendChild(linha);
  });

  const total = itensReserva.reduce(
    (soma, item) => soma + item.preco * item.quantidade,
    0,
  );
  totalEl.textContent = formatarMoeda(total);
}

itemsList.addEventListener("click", (evento) => {
  if (evento.target.classList.contains("order-item-remove")) {
    const indice = Number(evento.target.dataset.indice);
    itensReserva.splice(indice, 1);
    renderizarItens();
  }
});

// ---- Busca de produtos ----

const MAX_RESULTADOS = 8;
let resultados = []; // produtos mostrados na lista
let indiceAtivo = -1;

// minúsculas e sem acentos, para "cafe" achar "Café"
function normalizar(texto) {
  return String(texto ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

const indiceBusca = PRODUTOS.map((p) => normalizar(`${p.nome} ${p.categoria} ${p.atributos}`));

function buscarProdutos(consulta) {
  const termos = normalizar(consulta).split(/\s+/).filter(Boolean);
  if (!termos.length) return [];
  return PRODUTOS.filter((_, i) => termos.every((t) => indiceBusca[i].includes(t)))
    .sort((a, b) => {
      // quem começa com o termo vem primeiro
      const inicioA = normalizar(a.nome).startsWith(termos[0]) ? 0 : 1;
      const inicioB = normalizar(b.nome).startsWith(termos[0]) ? 0 : 1;
      return inicioA - inicioB;
    })
    .slice(0, MAX_RESULTADOS);
}

function fecharResultados() {
  resultadosBusca.hidden = true;
  buscaProduto.setAttribute("aria-expanded", "false");
  indiceAtivo = -1;
}

function renderizarResultados() {
  resultados = buscarProdutos(buscaProduto.value);

  if (!buscaProduto.value.trim()) {
    fecharResultados();
    return;
  }

  if (!resultados.length) {
    resultadosBusca.innerHTML = '<li class="resultado-vazio">Nenhum produto encontrado.</li>';
  } else {
    resultadosBusca.innerHTML = resultados
      .map((p, i) => {
        const detalhe = [p.categoria, p.estoque > 0 ? `${p.estoque} em estoque` : "sem estoque"]
          .filter(Boolean)
          .join(" · ");
        return `<li role="option" id="resultado-${i}" data-indice="${i}"
                    aria-disabled="${p.estoque <= 0}" class="${i === indiceAtivo ? "ativo" : ""}">
          ${miniaturaHtml(p.id)}
          <span class="resultado-info">
            <span class="resultado-nome">${escapeHtml(p.nome)}</span>
            <span class="resultado-detalhe">${escapeHtml(detalhe)}</span>
          </span>
          <span class="resultado-preco">${formatarMoeda(p.preco)}</span>
        </li>`;
      })
      .join("");
  }

  resultadosBusca.hidden = false;
  buscaProduto.setAttribute("aria-expanded", "true");
  if (indiceAtivo >= 0) {
    buscaProduto.setAttribute("aria-activedescendant", `resultado-${indiceAtivo}`);
    document.getElementById(`resultado-${indiceAtivo}`)?.scrollIntoView({ block: "nearest" });
  } else {
    buscaProduto.removeAttribute("aria-activedescendant");
  }
}

function adicionarProduto(produto) {
  if (produto.estoque <= 0) {
    alert(`"${produto.nome}" está sem estoque.`);
    return;
  }

  const quantidade = Number(modalQuantidade.value);
  if (!quantidade || quantidade < 1) {
    alert("Informe uma quantidade válida.");
    return;
  }

  const existente = itensReserva.find((item) => item.produto_id === produto.id);
  if (existente) {
    existente.quantidade += quantidade;
  } else {
    itensReserva.push({
      produto_id: produto.id,
      nome: produto.nome,
      preco: produto.preco,
      quantidade,
    });
  }

  // pronto para o próximo item
  buscaProduto.value = "";
  modalQuantidade.value = 1;
  fecharResultados();
  renderizarItens();
  buscaProduto.focus();
}

buscaProduto.addEventListener("input", () => {
  indiceAtivo = buscaProduto.value.trim() ? 0 : -1;
  renderizarResultados();
});

buscaProduto.addEventListener("keydown", (evento) => {
  if (evento.key === "ArrowDown" || evento.key === "ArrowUp") {
    evento.preventDefault();
    if (resultadosBusca.hidden) {
      renderizarResultados();
      return;
    }
    if (!resultados.length) return;
    const passo = evento.key === "ArrowDown" ? 1 : -1;
    indiceAtivo = (indiceAtivo + passo + resultados.length) % resultados.length;
    renderizarResultados();
  } else if (evento.key === "Enter") {
    evento.preventDefault();
    if (resultados[indiceAtivo]) adicionarProduto(resultados[indiceAtivo]);
  } else if (evento.key === "Escape" && !resultadosBusca.hidden) {
    evento.preventDefault();
    fecharResultados();
  }
});

// mousedown + preventDefault: o clique não tira o foco da busca
resultadosBusca.addEventListener("mousedown", (evento) => evento.preventDefault());
resultadosBusca.addEventListener("click", (evento) => {
  const item = evento.target.closest("li[data-indice]");
  if (item) adicionarProduto(resultados[Number(item.dataset.indice)]);
});

buscaProduto.addEventListener("blur", fecharResultados);
buscaProduto.addEventListener("focus", () => {
  if (buscaProduto.value.trim()) renderizarResultados();
});

function abrirModal({
  id = "",
  clienteId = "",
  itens = [],
  presencial = false,
  nomeComprador = "",
  valor = "",
  custo = "",
} = {}) {
  modalTitle.textContent = id ? "Editar Reserva" : "Nova Venda";
  modalReservaId.value = id;
  modalCliente.value = clienteId;
  modalNomeComprador.value = nomeComprador;
  modalNovoTelefone.value = "";
  modalNovoObservacoes.value = "";

  radiosTipo.forEach((radio) => {
    radio.checked = radio.value === (presencial ? "presencial" : "cliente");
  });
  atualizarTipoComprador();

  // efetivar na hora só ao criar; reservas existentes usam o botão "Efetivar"
  campoEfetivar.hidden = Boolean(id);
  // a data só se escolhe ao criar (hoje por padrão; dias passados = retroativa)
  campoData.hidden = Boolean(id);
  modalData.value = modalData.max = hojeLocal();
  avisoRetroativa.hidden = true;
  modalEfetivar.checked = !id; // venda nova já sai efetivada; desmarque para só reservar
  modalValorEfetivo.value = "";
  modalValorPago.value = "";
  atualizarCampoValor();

  itensReserva = itens.map((item) => ({
    produto_id: item.produto_id,
    nome: item.nome,
    preco: item.preco,
    quantidade: item.quantidade,
  }));

  // reserva existente sem itens: o valor dela vai para o campo de valor
  modalValorSemItens.value = id && itens.length === 0 ? valor : "";
  modalCustoSemItens.value = id && itens.length === 0 ? custo : "";

  buscaProduto.value = "";
  modalQuantidade.value = 1;
  fecharResultados();
  renderizarItens();

  modal.classList.remove("hidden");
}

function fecharModal() {
  modal.classList.add("hidden");
}

document
  .getElementById("add-order-btn")
  .addEventListener("click", () => abrirModal());
document.getElementById("modal-cancel").addEventListener("click", fecharModal);

function editarReserva(btn) {
  const linha = btn.closest("tr");
  const itens = JSON.parse(linha.dataset.itens || "[]");
  abrirModal({
    id: btn.dataset.id,
    clienteId: linha.dataset.clienteId,
    itens: itens,
    presencial: linha.dataset.presencial === "true",
    nomeComprador: linha.dataset.nomeComprador,
    valor: linha.dataset.valor,
    custo: linha.dataset.custo,
  });
}

document.getElementById("modal-save").addEventListener("click", async () => {
  const presencial = tipoComprador() === "presencial";
  const nomeComprador = modalNomeComprador.value.trim();

  if (presencial && !nomeComprador) {
    alert("Informe o nome do cliente.");
    return;
  }

  if (!presencial && !modalCliente.value) {
    alert("Selecione um cliente.");
    return;
  }

  const reservaId = modalReservaId.value;

  const dados = {
    itens: itensReserva.map((item) => ({
      produto_id: item.produto_id,
      quantidade: item.quantidade,
    })),
  };

  // venda sem itens: registrada só com o valor informado
  if (itensReserva.length === 0) {
    const valor = Number(modalValorSemItens.value.trim().replace(",", "."));
    if (!modalValorSemItens.value.trim() || Number.isNaN(valor) || valor <= 0) {
      alert("Adicione um produto ou informe o valor da venda.");
      modalValorSemItens.focus();
      return;
    }
    dados.valor = valor;

    const entradaCusto = modalCustoSemItens.value.trim();
    if (entradaCusto !== "") {
      const custo = Number(entradaCusto.replace(",", "."));
      if (Number.isNaN(custo) || custo < 0) {
        alert("Custo inválido.");
        modalCustoSemItens.focus();
        return;
      }
      dados.custo = custo;
    }
  }

  // cliente não cadastrado: a ficha é criada junto com a venda
  if (presencial) {
    dados.novo_cliente = {
      nome: nomeComprador,
      telefone: modalNovoTelefone.value.trim(),
      observacoes: modalNovoObservacoes.value.trim(),
    };
  } else {
    dados.cliente_id = Number(modalCliente.value);
  }

  if (!reservaId && modalData.value !== hojeLocal()) {
    if (!modalData.value || modalData.value > hojeLocal()) {
      alert("Informe uma data de hoje ou de um dia passado.");
      modalData.focus();
      return;
    }
    dados.data = modalData.value;
  }

  if (!reservaId && modalEfetivar.checked) {
    dados.concluir = true;

    const entrada = modalValorEfetivo.value.trim();
    if (entrada !== "" && itensReserva.length > 0) {
      const numero = Number(entrada.replace(",", "."));
      if (Number.isNaN(numero) || numero < 0) {
        alert("Valor cobrado inválido.");
        return;
      }
      dados.valor_efetivo = numero;
    }

    const pago = modalValorPago.value.trim();
    if (pago !== "") {
      const numero = Number(pago.replace(",", "."));
      if (Number.isNaN(numero) || numero < 0) {
        alert("Valor pago inválido.");
        return;
      }
      dados.valor_pago = numero;
    }
  }

  const resposta = await fetch(
    reservaId ? `/reservas/${reservaId}` : "/reservas",
    {
      method: reservaId ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(dados),
    },
  );

  if (resposta.ok) {
    window.location.reload();
  } else {
    const erro = await resposta.json().catch(() => ({}));
    alert(erro.detail || "Erro ao salvar a reserva.");
  }
});

// ---- Efetivar reserva ----
function efetivarReserva(btn) {
  const linha = btn.closest("tr");
  const valorCheio = Number(linha.dataset.valor);
  // cliente cadastrado pode levar fiado; presencial paga tudo na hora
  const podeFiado = linha.dataset.presencial !== "true";
  const fundo = document.createElement("div");
  fundo.className = "modal";
  fundo.innerHTML = `
    <form class="modal-content">
      <h2>Efetivar venda</h2>
      <label class="campo"><span>Valor cobrado (R$)</span>
        <input type="number" name="valor" min="0" step="0.01" inputmode="decimal" placeholder="Em branco = R$ ${valorCheio.toFixed(2)}">
      </label>
      ${
        podeFiado
          ? `<label class="campo"><span>Pago agora (fiado: o resto fica em aberto)</span>
        <input type="number" name="pago" min="0" step="0.01" inputmode="decimal" placeholder="Em branco = pago tudo">
      </label>`
          : ""
      }
      <div class="modal-actions">
        <button type="button" class="secondary-btn" data-cancelar>Cancelar</button>
        <button type="submit" class="primary-btn">Efetivar</button>
      </div>
    </form>`;
  document.body.appendChild(fundo);
  const form = fundo.querySelector("form");
  form.valor.focus();

  function fechar() {
    fundo.remove();
    document.removeEventListener("keydown", aoTeclar);
  }
  function aoTeclar(e) {
    if (e.key === "Escape") fechar();
  }
  document.addEventListener("keydown", aoTeclar);
  fundo.querySelector("[data-cancelar]").addEventListener("click", fechar);

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const botao = form.querySelector('[type="submit"]');
    botao.disabled = true;
    const corpo = {};
    if (form.valor.value !== "") corpo.valor_efetivo = Number(form.valor.value);
    if (podeFiado && form.pago.value !== "") corpo.valor_pago = Number(form.pago.value);
    const resposta = await fetch(`/reservas/${btn.dataset.id}/completar`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(corpo),
    });
    if (resposta.ok) {
      window.location.reload();
    } else {
      botao.disabled = false;
      const erro = await resposta.json().catch(() => ({}));
      alert(erro.detail || "Erro ao efetivar a reserva.");
    }
  });
}

// ---- Ajustar valor e custo de uma venda concluída (ex.: desconto depois) ----
function ajustarValorEfetivo(btn) {
  const linha = btn.closest("tr");
  const fundo = document.createElement("div");
  fundo.className = "modal";
  fundo.innerHTML = `
    <form class="modal-content">
      <h2>Ajustar venda</h2>
      <label class="campo"><span>Valor da venda (R$)</span>
        <input type="number" name="valor" min="0" step="0.01" inputmode="decimal" required>
      </label>
      <label class="campo"><span>Custo (R$)</span>
        <input type="number" name="custo" min="0" step="0.01" inputmode="decimal" placeholder="Em branco = sem custo">
      </label>
      <p class="field-hint">O lucro da venda é o valor menos o custo.</p>
      <div class="modal-actions">
        <button type="button" class="secondary-btn" data-cancelar>Cancelar</button>
        <button type="submit" class="primary-btn">Salvar</button>
      </div>
    </form>`;
  document.body.appendChild(fundo);
  const form = fundo.querySelector("form");
  form.valor.value = linha.dataset.valorFinal;
  form.custo.value = linha.dataset.custo;
  form.valor.select();

  function fechar() {
    fundo.remove();
    document.removeEventListener("keydown", aoTeclar);
  }
  function aoTeclar(e) {
    if (e.key === "Escape") fechar();
  }
  document.addEventListener("keydown", aoTeclar);
  fundo.querySelector("[data-cancelar]").addEventListener("click", fechar);

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const botao = form.querySelector('[type="submit"]');
    botao.disabled = true;
    const dados = { valor_efetivo: Number(form.valor.value) };
    // só manda o custo se mudou (vendas antigas sem custo guardado ficam como estão)
    if (form.custo.value !== linha.dataset.custo) {
      dados.custo = form.custo.value === "" ? 0 : Number(form.custo.value);
    }
    const resposta = await fetch(`/reservas/${btn.dataset.id}/valor-efetivo`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(dados),
    });
    if (resposta.ok) {
      window.location.reload();
    } else {
      botao.disabled = false;
      const erro = await resposta.json().catch(() => ({}));
      alert(erro.detail || "Erro ao ajustar a venda.");
    }
  });
}

// ---- Receber pagamento de venda fiado ----
async function receber(btn) {
  const linha = btn.closest("tr");
  if (await receberPagamento(btn.dataset.id, Number(linha.dataset.emAberto))) {
    window.location.reload();
  }
}

// ---- Deletar reserva ----
async function removerReserva(btn) {
  if (!confirm("Tem certeza que deseja remover esta reserva?")) return;

  const resposta = await fetch(`/reservas/${btn.dataset.id}`, {
    method: "DELETE",
  });

  if (resposta.ok) {
    const linha = btn.closest("tr");
    const anterior = linha.previousElementSibling;
    linha.remove();
    // era o único pedido do dia: o cabeçalho do dia sai junto
    const seguinte = anterior?.nextElementSibling;
    if (anterior?.classList.contains("dia-sep") && (!seguinte || seguinte.classList.contains("dia-sep"))) {
      anterior.remove();
    }
    carregados -= 1;
    totalPedidos -= 1;
    atualizarContagem();
  } else {
    const erro = await resposta.json().catch(() => ({}));
    alert(erro.detail || "Erro ao remover a reserva.");
  }
}

// botões das linhas por delegação: valem também para as linhas que chegam
// depois (busca e carregamento ao rolar)
corpoTabela.addEventListener("click", (evento) => {
  const acoes = [
    [".edit-btn", editarReserva],
    [".complete-btn", efetivarReserva],
    [".edit-value-btn", ajustarValorEfetivo],
    [".receber-btn", receber],
    [".delete-btn", removerReserva],
  ];
  for (const [seletor, acao] of acoes) {
    const botao = evento.target.closest(seletor);
    if (botao) {
      acao(botao);
      return;
    }
  }
});

// "Nova venda" do Início chega como /orders?nova=1: abre o painel da venda
if (new URLSearchParams(location.search).has("nova")) {
  const url = new URL(location.href);
  url.searchParams.delete("nova");
  history.replaceState(history.state, "", url);
  document.getElementById("add-order-btn").click();
}

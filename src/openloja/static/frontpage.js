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

function pagina_criarconta() {
    window.location.href = "/paginacria";
}

function pagina_login() {
    window.location.href = "/paginalogin";
}

function atualizarCarrinho(quantidade) {
    const badge = document.getElementById("cart-count");

    if (quantidade === 0) {
        badge.style.display = "none";
    } else {
        badge.style.display = "inline-flex";
        badge.textContent = quantidade;
    }
}

const gradeProdutos = document.getElementById("product-grid");

// por delegação: vale também para os cards que chegam depois
gradeProdutos.addEventListener("click", (e) => {
    const link = e.target.closest(".product-image, .product-title-link");
    if (!link) return;
    e.preventDefault();
    abrirProduto(link.dataset.id);
});

const inputBusca = document.getElementById("js-search-input");
const mensagem = document.getElementById("no-results");

// ---- Busca, filtros por atributo e carregamento ao rolar ----
// A busca e os filtros rodam no servidor, em todos os produtos; a lista vem
// em páginas, e a próxima é buscada quando o fim da lista aparece na tela.
// Filtros: aparece o produto que tem, em cada atributo com algum valor
// marcado, ao menos um dos valores marcados (Cor: Azul ou Vermelho; e
// Material: Algodão). Nada marcado = todos.
// Cada atributo é um botão que abre a lista dos seus valores.
// As categorias são abas acima dos filtros: uma de cada vez ("" = Todos).
// Com uma categoria escolhida, cada lista mostra só os valores que existem
// nela, e o atributo sem nenhum some.

const caixasFiltro = document.querySelectorAll(".filtro-opcao input");
const dropdownsFiltro = document.querySelectorAll(".filtro-dropdown");
const botaoLimpar = document.querySelector(".filtro-limpar");
const abasCategoria = document.querySelectorAll(".categoria-aba");
const rodapeVitrine = document.getElementById("vitrine-rodape");
const indicadorCarregando = document.getElementById("vitrine-carregando");

let carregados = gradeProdutos.querySelectorAll(".product-card").length;
let totalProdutos = Number(rodapeVitrine.dataset.total) || 0;
let pedidoAtual = 0; // descarta respostas de buscas antigas
let listaFiltrada = false; // a lista na tela é resultado de busca ou filtro
let carregando = false;
let rodapeVisivel = false;
let categoriaAtual = "";

async function carregarProdutos({ substituir }) {
    const params = new URLSearchParams();
    params.set("busca", inputBusca ? inputBusca.value.trim() : "");
    params.set("inicio", substituir ? 0 : carregados);
    if (categoriaAtual) params.set("categoria", categoriaAtual);
    caixasFiltro.forEach(caixa => {
        if (caixa.checked) params.append("filtro", caixa.value);
    });

    const pedido = ++pedidoAtual;
    carregando = true;
    indicadorCarregando.hidden = false;

    let dados;
    try {
        const resposta = await fetch(`/vitrine/produtos?${params}`);
        if (!resposta.ok) throw new Error(resposta.status);
        dados = await resposta.json();
    } catch {
        if (pedido === pedidoAtual) {
            carregando = false;
            indicadorCarregando.hidden = true;
        }
        return;
    }
    if (pedido !== pedidoAtual) return;
    carregando = false;
    indicadorCarregando.hidden = true;

    if (substituir) {
        gradeProdutos.innerHTML = dados.html;
        carregados = dados.quantidade;
        listaFiltrada =
            params.get("busca") !== "" || params.has("filtro") || params.has("categoria");
    } else {
        gradeProdutos.insertAdjacentHTML("beforeend", dados.html);
        carregados += dados.quantidade;
    }
    totalProdutos = dados.total;
    const contagem = document.querySelector(".vitrine-contagem");
    if (contagem) {
        contagem.textContent = `${totalProdutos} ${totalProdutos === 1 ? "produto" : "produtos"}`;
    }
    mensagem.style.display = carregados ? "none" : "block";
    // a tela ainda não encheu: o rodapé continua visível, então busca mais
    carregarMaisSeVisivel();
}

function carregarMaisSeVisivel() {
    if (rodapeVisivel && !carregando && carregados < totalProdutos) {
        carregarProdutos({ substituir: false });
    }
}

new IntersectionObserver(
    ([entrada]) => {
        rodapeVisivel = entrada.isIntersecting;
        carregarMaisSeVisivel();
    },
    { rootMargin: "400px" },
).observe(rodapeVitrine);

function aplicarFiltros() {
    carregarProdutos({ substituir: true });
}

// o botão de cada atributo mostra quantos valores estão marcados
function atualizarBotoesFiltro() {
    let total = 0;
    dropdownsFiltro.forEach(dropdown => {
        const quantos = dropdown.querySelectorAll("input:checked").length;
        total += quantos;
        const contagem = dropdown.querySelector(".filtro-contagem");
        contagem.textContent = quantos;
        contagem.hidden = quantos === 0;
        dropdown.querySelector(".filtro-toggle").classList.toggle("active", quantos > 0);
    });
    if (botaoLimpar) botaoLimpar.hidden = total === 0;
}

function fecharDropdowns(exceto) {
    dropdownsFiltro.forEach(dropdown => {
        if (dropdown === exceto) return;
        dropdown.querySelector(".filtro-opcoes").hidden = true;
        dropdown.querySelector(".filtro-toggle").setAttribute("aria-expanded", "false");
    });
}

dropdownsFiltro.forEach(dropdown => {
    const botao = dropdown.querySelector(".filtro-toggle");
    const opcoes = dropdown.querySelector(".filtro-opcoes");
    botao.addEventListener("click", () => {
        fecharDropdowns(dropdown);
        opcoes.hidden = !opcoes.hidden;
        botao.setAttribute("aria-expanded", String(!opcoes.hidden));
    });
});

// clicar fora ou apertar Esc fecha a lista aberta
document.addEventListener("click", evento => {
    if (!evento.target.closest(".filtro-dropdown")) fecharDropdowns();
});
document.addEventListener("keydown", evento => {
    if (evento.key !== "Escape") return;
    const aberto = document.querySelector('.filtro-toggle[aria-expanded="true"]');
    fecharDropdowns();
    if (aberto) aberto.focus();
});

caixasFiltro.forEach(caixa => {
    caixa.addEventListener("change", () => {
        atualizarBotoesFiltro();
        aplicarFiltros();
    });
});

if (botaoLimpar) {
    botaoLimpar.addEventListener("click", () => {
        caixasFiltro.forEach(caixa => { caixa.checked = false; });
        fecharDropdowns();
        atualizarBotoesFiltro();
        aplicarFiltros();
    });
}

function escolherCategoria(chave) {
    categoriaAtual = chave;
    abasCategoria.forEach(aba => {
        aba.setAttribute("aria-pressed", String(aba.dataset.categoria === chave));
    });
    mostrarValoresDaCategoria();
}

function mostrarValoresDaCategoria() {
    dropdownsFiltro.forEach(dropdown => {
        let algum = false;
        dropdown.querySelectorAll(".filtro-opcao").forEach(opcao => {
            const existe = !categoriaAtual
                || JSON.parse(opcao.dataset.categorias || "[]").includes(categoriaAtual);
            opcao.hidden = !existe;
            // um valor marcado que não existe na categoria deixaria a lista vazia
            if (!existe) opcao.querySelector("input").checked = false;
            algum ||= existe;
        });
        dropdown.hidden = !algum;
    });
    atualizarBotoesFiltro();
}

abasCategoria.forEach(aba => {
    aba.addEventListener("click", () => {
        if (aba.dataset.categoria === categoriaAtual) return;
        fecharDropdowns();
        escolherCategoria(aba.dataset.categoria);
        aplicarFiltros();
    });
});

// ao voltar para a vitrine (botão "voltar" ou recarregar), busca e filtros
// são cancelados e a lista volta completa
window.addEventListener("pageshow", () => {
    clearTimeout(esperaBusca);
    if (inputBusca) inputBusca.value = "";
    caixasFiltro.forEach(caixa => { caixa.checked = false; });
    escolherCategoria("");
    fecharDropdowns();
    atualizarBotoesFiltro();
    if (listaFiltrada) aplicarFiltros();
});

let esperaBusca;
if (inputBusca) {
    inputBusca.addEventListener("input", () => {
        // buscar com um produto aberto volta para a lista
        if (produtoAberto()) voltarCatalogo();
        clearTimeout(esperaBusca);
        esperaBusca = setTimeout(aplicarFiltros, 250);
    });
}

// ---- Lista <-> produto aberto ----
// Cada produto aberto vira uma entrada no histórico (#produto-ID), então o
// "voltar" do navegador/celular volta para a lista em vez de sair do site.

const secaoCatalogo = document.querySelector(".catalog-section");
const visaoProduto = document.getElementById("product-view");
let rolagemDaLista = 0;
let idAberto = null;

function produtoAberto() {
    return visaoProduto.style.display !== "none";
}

function mostrarCatalogo() {
    visaoProduto.style.display = "none";
    visaoProduto.innerHTML = "";
    idAberto = null;
    secaoCatalogo.style.display = "";
    window.scrollTo(0, rolagemDaLista);
}

function voltarCatalogo() {
    if (history.state && history.state.produto) {
        history.back(); // o popstate mostra a lista
    } else {
        if (location.hash.startsWith("#produto-")) {
            history.replaceState(null, "", location.pathname + location.search);
        }
        mostrarCatalogo();
    }
}

window.addEventListener("popstate", (evento) => {
    const id = evento.state && evento.state.produto;
    // fechar a foto em tela cheia com o "voltar" cai no mesmo produto
    if (id && id === idAberto && produtoAberto()) return;
    if (id) abrirProduto(id, { historico: false });
    else if (produtoAberto()) mostrarCatalogo();
});

// link direto ou recarregar a página com um produto aberto
const produtoDaUrl = location.hash.match(/^#produto-(\d+)$/);
if (produtoDaUrl) {
    // a lista fica como a entrada anterior: "voltar" leva até ela
    history.replaceState(null, "", location.pathname + location.search);
    abrirProduto(produtoDaUrl[1]);
}

// [{atributo, valor}] -> "Cor: Azul, Branco" (uma linha por atributo)
function atributosHTML(pares) {
    const grupos = new Map();
    (pares || []).forEach(({ atributo, valor }) => {
        if (!grupos.has(atributo)) grupos.set(atributo, []);
        grupos.get(atributo).push(valor);
    });
    if (!grupos.size) return "";
    const linhas = [...grupos].map(([atributo, valores]) => `
        <div><dt>${escapeHtml(atributo)}</dt><dd>${escapeHtml(valores.join(", "))}</dd></div>
    `).join("");
    return `<dl class="product-detail-atributos">${linhas}</dl>`;
}

async function abrirProduto(id, { historico = true } = {}){

    const response = await fetch(`/produtos/${id}`);
    if (!response.ok) {
        if (!historico) voltarCatalogo(); // link de um produto que não existe mais
        return;
    }
    const produto = await response.json();
    const esgotado = produto.quantidade_em_estoque <= 0;

    const avaliacoesResponse = await fetch( `/produtos/${id}/avaliacoes` );
    const avaliacoes = await avaliacoesResponse.json();

    const estrelas = (nota) =>
        `<span class="estrelas" aria-label="${nota} de 5">${"★".repeat(nota)}<span class="estrelas-vazias">${"★".repeat(5 - nota)}</span></span>`;

    let avaliacoesHTML = "";
    let resumoAvaliacoes = `<p class="avaliacoes-vazio">Nenhuma avaliação ainda.</p>`;

    if (avaliacoes.length > 0) {
        const media = avaliacoes.reduce((soma, a) => soma + a.nota, 0) / avaliacoes.length;
        resumoAvaliacoes = `
            <div class="avaliacoes-media">${media.toLocaleString("pt-BR", { maximumFractionDigits: 1 })}</div>
            ${estrelas(Math.round(media))}
            <p class="avaliacoes-total">${avaliacoes.length} ${avaliacoes.length === 1 ? "avaliação" : "avaliações"}</p>`;

        avaliacoesHTML = avaliacoes.map(avaliacao => {
            const horario = String(avaliacao.horario).padStart(4, "0");
            const hora = horario.slice(0, 2);
            const minuto = horario.slice(2, 4);
            const dia = String(avaliacao.dia).padStart(2, "0");
            const mes = String(avaliacao.mes).padStart(2, "0");

            return `
            <div class="avaliacao">
                <div class="avaliacao-topo">
                    <span><b>${escapeHtml(avaliacao.cliente)}</b> ${estrelas(avaliacao.nota)}</span>
                    <small>${dia}/${mes}/${avaliacao.ano} às ${hora}:${minuto}</small>
                </div>
                ${avaliacao.texto ? `<p>${escapeHtml(avaliacao.texto)}</p>` : ""}
            </div>`;
        }).join("");
    }

    if (!produtoAberto()) rolagemDaLista = window.scrollY;
    if (historico) {
        history.pushState({ produto: String(id) }, "", `#produto-${id}`);
    }

    // a lista e os filtros somem enquanto o produto está aberto
    secaoCatalogo.style.display = "none";
    idAberto = String(id);
    const view = visaoProduto;
    view.style.display = "block";
    window.scrollTo(0, 0);

    
    const preco = Number(produto.preco).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
    const estoque = produto.quantidade_em_estoque;

    view.innerHTML = `
        <nav class="crumb">
            <button id="voltar-catalogo" type="button">← Loja</button>
            ${produto.categoria ? `<span>/ ${escapeHtml(produto.categoria)}</span>` : ""}
        </nav>

        <section class="product-detail">
            <div class="product-detail-image" id="galeria-produto"></div>

            <div class="product-detail-info">
                ${produto.categoria ? `<p class="product-detail-category">${escapeHtml(produto.categoria)}</p>` : ""}
                <h1>${escapeHtml(produto.nome)}</h1>
                <p class="product-detail-price">${preco}</p>

                <p class="product-detail-estoque">
                    ${esgotado
                        ? `<span class="tag tag-danger">Esgotado</span>`
                        : `<span class="tag tag-ok">Disponível</span> ${estoque} ${estoque === 1 ? "unidade" : "unidades"}`}
                </p>

                ${produto.descricao ? `<p class="product-detail-description">${escapeHtml(produto.descricao)}</p>` : ""}

                ${atributosHTML(produto.atributos)}

                ${produto.imagem && visaoProduto.dataset.avisoFoto
                    ? `<p class="product-detail-aviso">${escapeHtml(visaoProduto.dataset.avisoFoto)}</p>`
                    : ""}

                <div class="comprar">
                    ${esgotado ? "" : `
                    <label class="comprar-qtd">
                        <span>Quantidade</span>
                        <input id="quantidade" type="number" inputmode="numeric" value="1" min="1" max="${estoque}">
                    </label>`}
                    <button
                        class="buy-btn primary-btn"
                        data-id="${produto.id}"
                        data-nome="${escapeHtml(produto.nome)}"
                        data-preco="${produto.preco}"
                        data-imagem="${escapeHtml(produto.imagem_miniatura || produto.imagem)}"
                        ${esgotado ? "disabled" : ""}>
                        ${esgotado ? "Esgotado" : "Adicionar ao carrinho"}
                    </button>
                </div>
            </div>
        </section>

        <section class="avaliacoes">
            <div class="avaliacoes-resumo">
                <h2>Avaliações</h2>
                ${resumoAvaliacoes}
            </div>

            <div>
                <div class="lista-avaliacoes">${avaliacoesHTML}</div>

                <form class="nova-avaliacao" onsubmit="event.preventDefault()">
                    <h3>Avaliar este produto</h3>
                    <label for="nota">Nota</label>
                    <select id="nota">
                        <option value="5">5 · Excelente</option>
                        <option value="4">4 · Muito bom</option>
                        <option value="3">3 · Bom</option>
                        <option value="2">2 · Ruim</option>
                        <option value="1">1 · Muito ruim</option>
                        <option value="0">0 · Péssimo</option>
                    </select>
                    <label for="texto-avaliacao">Comentário</label>
                    <textarea id="texto-avaliacao" rows="3" placeholder="O que achou do produto?"></textarea>
                    <button id="enviar-avaliacao" class="secondary-btn" type="submit">Enviar avaliação</button>
                </form>
            </div>
        </section>
    `;

    montarGaleria(
        document.getElementById("galeria-produto"),
        produto.imagens || [],
        produto.nome,
        produto.imagens_miniaturas,
    );



    document
        .getElementById("voltar-catalogo")
        .onclick = voltarCatalogo;

    document.getElementById("enviar-avaliacao").onclick = async function() {

        const nota = Number(
            document.getElementById("nota").value
        );

        const texto =
            document.getElementById("texto-avaliacao").value;


        const response = await fetch(
            `/produtos/${produto.id}/avaliacoes`,
            {
                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify({
                    nota: nota,
                    texto: texto
                })
            }
        );


        if (response.ok) {
            // mostra a avaliação na lista, sem sair do lugar
            const rolagem = window.scrollY;
            await abrirProduto(produto.id, { historico: false });
            window.scrollTo(0, rolagem);
        } else {
            const erro = await response.json().catch(() => ({}));
            const detalhe = typeof erro.detail === "string" ? erro.detail : "";
            alert(detalhe || "Erro ao enviar avaliação.");
        }
    }

}

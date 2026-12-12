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

const caixasFiltro = document.querySelectorAll(".filtro-opcao input");
const dropdownsFiltro = document.querySelectorAll(".filtro-dropdown");
const botaoLimpar = document.querySelector(".filtro-limpar");
const rodapeVitrine = document.getElementById("vitrine-rodape");
const indicadorCarregando = document.getElementById("vitrine-carregando");

let carregados = gradeProdutos.querySelectorAll(".product-card").length;
let totalProdutos = Number(rodapeVitrine.dataset.total) || 0;
let pedidoAtual = 0; // descarta respostas de buscas antigas
let carregando = false;
let rodapeVisivel = false;

async function carregarProdutos({ substituir }) {
    const params = new URLSearchParams();
    params.set("busca", inputBusca ? inputBusca.value.trim() : "");
    params.set("inicio", substituir ? 0 : carregados);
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
        estadoNaUrl(params);
    } else {
        gradeProdutos.insertAdjacentHTML("beforeend", dados.html);
        carregados += dados.quantidade;
    }
    totalProdutos = dados.total;
    mensagem.style.display = carregados ? "none" : "block";
    // a tela ainda não encheu: o rodapé continua visível, então busca mais
    carregarMaisSeVisivel();
}

// busca e filtros ficam na URL (?busca=...&filtro=...): recarregar ou voltar
// para a vitrine mantém a lista
function estadoNaUrl(params) {
    const url = new URL(location.href);
    url.search = "";
    if (params.get("busca")) url.searchParams.set("busca", params.get("busca"));
    params.getAll("filtro").forEach(f => url.searchParams.append("filtro", f));
    history.replaceState(history.state, "", url);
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

// a página já vem filtrada conforme a URL; se o navegador restaurou outras
// caixas marcadas ou outro texto na busca, a lista é refeita
function estadoDaTela() {
    const marcadas = [...caixasFiltro].filter(c => c.checked).map(c => c.value).sort();
    return JSON.stringify([inputBusca ? inputBusca.value.trim() : "", marcadas]);
}
function estadoDaUrl() {
    const params = new URLSearchParams(location.search);
    return JSON.stringify([(params.get("busca") || "").trim(), params.getAll("filtro").sort()]);
}
atualizarBotoesFiltro();
if (estadoDaTela() !== estadoDaUrl()) aplicarFiltros();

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

    const avaliacoesResponse = await fetch( `/produtos/${id}/avaliacoes` );
    const avaliacoes = await avaliacoesResponse.json();

    let avaliacoesHTML = "";

    if (avaliacoes.length === 0) {
	avaliacoesHTML = `<p>Nenhuma avaliação ainda.</p> `;
    } else {

	avaliacoesHTML = avaliacoes.map(avaliacao => {

	    const horario = String(avaliacao.horario).padStart(4, "0");
	    const hora = horario.slice(0, 2);
	    const minuto = horario.slice(2, 4);
	    
	    return `

            <div class="avaliacao">
                <h3>
                    ${escapeHtml(avaliacao.cliente)}
                </h3>

                <p>
                    Nota: ${avaliacao.nota}/5
                </p>
                
                <br>
                <p>
                    ${escapeHtml(avaliacao.texto)}
                </p>
                <br>
 
                <small>
                    ${avaliacao.dia}/${avaliacao.mes}/${avaliacao.ano} às ${hora}:${minuto}
                </small>
            </div>

        `;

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

    
    view.innerHTML = `

        <button id="voltar-catalogo">
            ← Voltar
        </button>


        <section class="product-detail">

            <div class="product-detail-image" id="galeria-produto"></div>


            <div class="product-detail-info">

                <h1>
                    ${escapeHtml(produto.nome)}
                </h1>


                <p class="product-detail-price">
                    ${Number(produto.preco).toLocaleString("pt-BR", { style: "currency", currency: "BRL" })}
                </p>

                <p class="product-detail-category">
                    ${escapeHtml(produto.categoria)}
                </p>

                <p class="product-detail-description">
                    ${escapeHtml(produto.descricao)}
                </p>

                ${atributosHTML(produto.atributos)}

                <p>
                    Disponível:
                    ${produto.quantidade_em_estoque}
                </p>


                <label>
                    Quantidade
                </label>


                <input
                    id="quantidade"
                    type="number"
                    value="1"
                    min="1"
                    max="${produto.quantidade_em_estoque}"
                >


                <button
                    class="buy-btn"
                    data-id="${produto.id}"
                    data-nome="${escapeHtml(produto.nome)}"
                    data-preco="${produto.preco}"
                    data-imagem="${escapeHtml(produto.imagem_miniatura || produto.imagem)}">
                    
                    Adicionar ao Carrinho

                </button>


            </div>

        </section>

        <section class="avaliacoes">

            <h2>Avaliações</h2>

            <div class="lista-avaliacoes">
                ${avaliacoesHTML}
            </div>

            <div class="nova-avaliacao">

                <h2>Faça sua Avaliação!</h2>

                <label for="nota">
                    Nota
                </label> 

                <select id="nota">
                    <option value="5">5 - Excelente</option>
                    <option value="4">4 - Muito bom</option>
                    <option value="3">3 - Bom</option>
                    <option value="2">2 - Ruim</option>
                    <option value="1">1 - Muito ruim</option>
                    <option value="0">0 - Péssimo</option>
                </select>


                <label for="texto-avaliacao">
                    Sua avaliação
                </label>

                <textarea
                   id="texto-avaliacao"
                   placeholder="Escreva sua avaliação..."
                ></textarea>


                <button id="enviar-avaliacao">
                    Enviar avaliação
                </button>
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
            alert("Avaliação enviada!");
        } else {
            const erro = await response.json().catch(() => ({}));
            const detalhe = typeof erro.detail === "string" ? erro.detail : "";
            alert(detalhe || "Erro ao enviar avaliação.");
        }
    }

}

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

const linksProduto = document.querySelectorAll(
    ".product-image, .product-title-link"
);


linksProduto.forEach(link => {

    link.addEventListener("click", async function(e){

        e.preventDefault();

        const produtoId = this.dataset.id;

        abrirProduto(produtoId);

    });

});

const inputBusca = document.getElementById("js-search-input");
const mensagem = document.getElementById("no-results");

// ---- Busca e filtros por atributo ----
// Tudo vale junto: aparece o produto que bate com o texto buscado e, em cada
// atributo com algum valor marcado, tem ao menos um dos valores marcados
// (Cor: Azul ou Vermelho; e Material: Algodão). Nada marcado = "Todos".

const botoesFiltro = document.querySelectorAll(".tag-btn");
const botaoTodos = document.querySelector('.tag-btn[data-filtro="all"]');
// id do atributo -> chaves marcadas ("3:azul")
const filtrosMarcados = new Map();

function filtrosDoCard(card) {
    return new Set(JSON.parse(card.dataset.filtros || "[]"));
}

function aplicarFiltros() {
    const texto = (inputBusca ? inputBusca.value : "").toLowerCase().trim();
    let encontrados = 0;

    document.querySelectorAll(".product-card").forEach(card => {
        const doCard = filtrosDoCard(card);
        const passaFiltro = [...filtrosMarcados.values()].every(marcadas =>
            [...marcadas].some(chave => doCard.has(chave))
        );

        const nome = card.querySelector(".product-title").textContent.toLowerCase();
        const categoria = (card.dataset.categoria || "").toLowerCase();
        const descricao = (card.dataset.descricao || "").toLowerCase();
        const atributos = (card.dataset.atributos || "").toLowerCase();
        const passaBusca =
            !texto ||
            nome.includes(texto) ||
            categoria.includes(texto) ||
            descricao.includes(texto) ||
            atributos.includes(texto);

        const mostrar = passaFiltro && passaBusca;
        card.style.display = mostrar ? "" : "none";
        if (mostrar) encontrados++;
    });

    mensagem.style.display = encontrados ? "none" : "block";
}

function atualizarBotoesFiltro() {
    botoesFiltro.forEach(botao => {
        const ativo = botao === botaoTodos
            ? filtrosMarcados.size === 0
            : Boolean(filtrosMarcados.get(botao.dataset.atributo)?.has(botao.dataset.filtro));
        botao.classList.toggle("active", ativo);
        botao.setAttribute("aria-pressed", String(ativo));
    });
}

botoesFiltro.forEach(botao => {
    botao.addEventListener("click", () => {
        const { atributo, filtro } = botao.dataset;
        if (filtro === "all") {
            filtrosMarcados.clear();
        } else {
            const marcadas = filtrosMarcados.get(atributo) || new Set();
            if (marcadas.has(filtro)) marcadas.delete(filtro);
            else marcadas.add(filtro);
            if (marcadas.size) filtrosMarcados.set(atributo, marcadas);
            else filtrosMarcados.delete(atributo);
        }
        atualizarBotoesFiltro();
        aplicarFiltros();
    });
});
atualizarBotoesFiltro();

if (inputBusca) {
    inputBusca.addEventListener("input", () => {
        // buscar com um produto aberto volta para a lista
        if (produtoAberto()) voltarCatalogo();
        aplicarFiltros();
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

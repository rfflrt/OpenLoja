// Galeria de fotos de um produto: foto grande, setas e miniaturas.
// Uso: montarGaleria(elemento, ["/static/images/a.jpg", ...], "Nome do produto",
//                    ["/static/images/miniaturas/a.webp", ...])  // opcional
// Teclado: ← → com a galeria em foco. Celular: arrastar a foto para o lado.
// Tocar/clicar na foto abre a tela cheia (abrirTelaCheia, mais abaixo).

function montarGaleria(raiz, urls, alt, miniaturasUrls = urls) {
  raiz.classList.add("galeria");
  raiz.innerHTML = "";

  if (!urls.length) {
    raiz.innerHTML = '<div class="galeria-vazia">Sem foto</div>';
    return;
  }

  let atual = 0;

  const palco = document.createElement("div");
  palco.className = "galeria-palco";
  const foto = document.createElement("img");
  foto.className = "galeria-foto";
  foto.alt = alt;
  palco.appendChild(foto);
  raiz.appendChild(palco);

  // toque/clique sem arrastar abre a foto em tela cheia
  palco.classList.add("galeria-ampliavel");
  let toqueX = 0;
  let toqueY = 0;
  palco.addEventListener("pointerdown", (e) => {
    toqueX = e.clientX;
    toqueY = e.clientY;
  });
  foto.addEventListener("click", (e) => {
    if (Math.hypot(e.clientX - toqueX, e.clientY - toqueY) > 10) return;
    abrirTelaCheia(urls, alt, atual, mostrar);
  });

  let miniaturas = [];
  let contador = null;

  if (urls.length > 1) {
    raiz.tabIndex = 0;
    raiz.setAttribute("role", "region");
    raiz.setAttribute("aria-label", `Fotos de ${alt}`);

    for (const [classe, passo, rotulo] of [
      ["galeria-anterior", -1, "Foto anterior"],
      ["galeria-proxima", 1, "Próxima foto"],
    ]) {
      const seta = document.createElement("button");
      seta.type = "button";
      seta.className = `galeria-seta ${classe}`;
      seta.setAttribute("aria-label", rotulo);
      seta.textContent = passo < 0 ? "‹" : "›";
      seta.addEventListener("click", () => mostrar(atual + passo));
      palco.appendChild(seta);
    }

    contador = document.createElement("span");
    contador.className = "galeria-contador";
    palco.appendChild(contador);

    const tira = document.createElement("div");
    tira.className = "galeria-miniaturas";
    miniaturas = urls.map((url, i) => {
      const botao = document.createElement("button");
      botao.type = "button";
      botao.setAttribute("aria-label", `Foto ${i + 1} de ${urls.length}`);
      const img = document.createElement("img");
      img.src = miniaturasUrls[i] || url;
      img.alt = "";
      img.loading = "lazy";
      botao.appendChild(img);
      botao.addEventListener("click", () => mostrar(i));
      tira.appendChild(botao);
      return botao;
    });
    raiz.appendChild(tira);

    raiz.addEventListener("keydown", (evento) => {
      if (evento.key === "ArrowLeft") mostrar(atual - 1);
      if (evento.key === "ArrowRight") mostrar(atual + 1);
    });

    // arrastar para o lado (toque)
    let inicioX = null;
    palco.addEventListener("pointerdown", (e) => {
      if (e.pointerType !== "mouse") inicioX = e.clientX;
    });
    palco.addEventListener("pointerup", (e) => {
      if (inicioX === null) return;
      const distancia = e.clientX - inicioX;
      inicioX = null;
      if (Math.abs(distancia) > 40) mostrar(atual + (distancia < 0 ? 1 : -1));
    });
  }

  function mostrar(indice) {
    atual = (indice + urls.length) % urls.length;
    foto.src = urls[atual];
    miniaturas.forEach((m, i) => m.classList.toggle("ativa", i === atual));
    miniaturas[atual]?.scrollIntoView({ block: "nearest", inline: "nearest" });
    if (contador) contador.textContent = `${atual + 1}/${urls.length}`;
  }

  mostrar(0);
}

// ---- Tela cheia ----
// Fotos lado a lado num trilho que rola na horizontal (arrastar passa a foto).
// Zoom: pinça, toque duplo ou clique duplo; com zoom, arrastar move a foto.
// Fecha com ×, Esc, toque fora da foto ou o "voltar" do celular.
// aoFechar(indice) recebe a última foto vista, para a galeria acompanhar.

const ZOOM_MAXIMO = 4;
const ZOOM_DUPLO = 2.5;
let telaCheia = null;

function abrirTelaCheia(urls, alt, inicial, aoFechar) {
  if (telaCheia) return;

  const tela = document.createElement("div");
  tela.className = "galeria-tela";
  tela.setAttribute("role", "dialog");
  tela.setAttribute("aria-modal", "true");
  tela.setAttribute("aria-label", `Fotos de ${alt}`);

  const trilho = document.createElement("div");
  trilho.className = "galeria-tela-trilho";
  tela.appendChild(trilho);

  const slides = urls.map((url, i) => {
    const slide = document.createElement("div");
    slide.className = "galeria-tela-slide";
    const img = document.createElement("img");
    img.src = url;
    img.alt = urls.length > 1 ? `${alt} (foto ${i + 1} de ${urls.length})` : alt;
    img.draggable = false;
    slide.appendChild(img);
    trilho.appendChild(slide);
    const estado = { slide, img, escala: 1 };
    prepararZoom(estado);
    return estado;
  });

  const fechar = document.createElement("button");
  fechar.type = "button";
  fechar.className = "galeria-tela-fechar";
  fechar.setAttribute("aria-label", "Fechar");
  fechar.textContent = "×";
  tela.appendChild(fechar);

  let contador = null;
  if (urls.length > 1) {
    contador = document.createElement("span");
    contador.className = "galeria-tela-contador";
    tela.appendChild(contador);

    for (const [classe, passo, rotulo] of [
      ["galeria-anterior", -1, "Foto anterior"],
      ["galeria-proxima", 1, "Próxima foto"],
    ]) {
      const seta = document.createElement("button");
      seta.type = "button";
      seta.className = `galeria-seta galeria-tela-seta ${classe}`;
      seta.setAttribute("aria-label", rotulo);
      seta.textContent = passo < 0 ? "‹" : "›";
      seta.addEventListener("click", () => irPara(atual + passo));
      tela.appendChild(seta);
    }
  }

  let atual = inicial;
  const focoAnterior = document.activeElement;
  const rolagemAnterior = document.body.style.overflow;

  function atualizarContador() {
    if (contador) contador.textContent = `${atual + 1}/${urls.length}`;
  }

  function irPara(indice, suave = true) {
    const destino = Math.max(0, Math.min(urls.length - 1, indice));
    trilho.scrollTo({
      left: destino * trilho.clientWidth,
      behavior: suave ? "smooth" : "instant",
    });
  }

  trilho.addEventListener("scroll", () => {
    const indice = Math.round(trilho.scrollLeft / trilho.clientWidth);
    if (indice === atual || indice < 0 || indice >= urls.length) return;
    // a foto que saiu de vista volta sem zoom
    zoom(slides[atual], 1);
    atual = indice;
    atualizarContador();
  });

  // tocar no fundo (fora da foto) fecha, se não houver zoom
  trilho.addEventListener("click", (e) => {
    if (e.target.tagName !== "IMG" && slides[atual].escala === 1) pedirFechamento();
  });

  function aoTeclar(e) {
    if (e.key === "Escape") pedirFechamento();
    else if (e.key === "ArrowLeft") irPara(atual - 1);
    else if (e.key === "ArrowRight") irPara(atual + 1);
    else if (e.key === "Tab") {
      // mantém o foco dentro da tela cheia
      e.preventDefault();
      const botoes = [...tela.querySelectorAll("button")];
      const i = botoes.indexOf(document.activeElement);
      botoes[(i + (e.shiftKey ? -1 : 1) + botoes.length) % botoes.length].focus();
    }
  }

  // o "voltar" do celular fecha a foto em vez de sair da página
  history.pushState({ ...(history.state || {}), galeriaTelaCheia: true }, "");
  function aoVoltar() {
    encerrar();
  }

  function pedirFechamento() {
    if (history.state && history.state.galeriaTelaCheia) history.back();
    else encerrar();
  }

  function encerrar() {
    if (!telaCheia) return;
    telaCheia = null;
    window.removeEventListener("popstate", aoVoltar);
    window.removeEventListener("resize", aoRedimensionar);
    document.removeEventListener("keydown", aoTeclar);
    tela.remove();
    document.body.style.overflow = rolagemAnterior;
    aoFechar?.(atual);
    focoAnterior?.focus?.({ preventScroll: true });
  }

  // girar o celular muda a largura dos slides: mantém a mesma foto
  function aoRedimensionar() {
    slides.forEach((s) => zoom(s, 1));
    irPara(atual, false);
  }

  fechar.addEventListener("click", pedirFechamento);
  window.addEventListener("popstate", aoVoltar);
  window.addEventListener("resize", aoRedimensionar);
  document.addEventListener("keydown", aoTeclar);

  telaCheia = tela;
  document.body.appendChild(tela);
  document.body.style.overflow = "hidden";
  irPara(inicial, false);
  atualizarContador();
  fechar.focus({ preventScroll: true });
}

// zoom de uma foto, mantendo parado o ponto (x, y) da tela
function zoom(estado, escala, x, y) {
  const { slide, img } = estado;
  escala = Math.max(1, Math.min(ZOOM_MAXIMO, escala));
  if (escala === estado.escala || !img.naturalWidth) return;

  if (escala === 1) {
    estado.escala = 1;
    slide.classList.remove("com-zoom");
    img.style.width = img.style.height = "";
    return;
  }

  const antes = img.getBoundingClientRect();
  const px = x === undefined ? 0.5 : (x - antes.left) / antes.width;
  const py = y === undefined ? 0.5 : (y - antes.top) / antes.height;

  // tamanho da foto inteira cabendo na tela, vezes a escala
  const ajuste = Math.min(
    slide.clientWidth / (img.naturalWidth || 1),
    slide.clientHeight / (img.naturalHeight || 1),
  );
  estado.escala = escala;
  slide.classList.add("com-zoom");
  img.style.width = `${img.naturalWidth * ajuste * escala}px`;
  img.style.height = `${img.naturalHeight * ajuste * escala}px`;

  const depois = img.getBoundingClientRect();
  const alvoX = x === undefined ? slide.clientWidth / 2 : x;
  const alvoY = y === undefined ? slide.clientHeight / 2 : y;
  slide.scrollLeft += depois.left + Math.min(1, Math.max(0, px)) * depois.width - alvoX;
  slide.scrollTop += depois.top + Math.min(1, Math.max(0, py)) * depois.height - alvoY;
}

function prepararZoom(estado) {
  const { slide, img } = estado;

  // toque duplo / clique duplo: amplia no ponto tocado ou volta ao normal
  let ultimoToque = 0;
  img.addEventListener("click", (e) => {
    const agora = Date.now();
    if (agora - ultimoToque < 300) {
      ultimoToque = 0;
      zoom(estado, estado.escala > 1 ? 1 : ZOOM_DUPLO, e.clientX, e.clientY);
    } else {
      ultimoToque = agora;
    }
  });

  // pinça com dois dedos
  let pinca = null;
  const distancia = (t) =>
    Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY);
  slide.addEventListener(
    "touchstart",
    (e) => {
      if (e.touches.length === 2) {
        pinca = { inicio: distancia(e.touches), escala: estado.escala };
      }
    },
    { passive: true },
  );
  slide.addEventListener(
    "touchmove",
    (e) => {
      if (!pinca || e.touches.length !== 2) return;
      e.preventDefault();
      const [a, b] = e.touches;
      zoom(
        estado,
        (pinca.escala * distancia(e.touches)) / pinca.inicio,
        (a.clientX + b.clientX) / 2,
        (a.clientY + b.clientY) / 2,
      );
    },
    { passive: false },
  );
  slide.addEventListener("touchend", (e) => {
    if (e.touches.length < 2) pinca = null;
    // pinça quase sem zoom volta ao normal
    if (!pinca && estado.escala < 1.1) zoom(estado, 1);
  });
}

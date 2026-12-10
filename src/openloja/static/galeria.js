// Galeria de fotos de um produto: foto grande, setas e miniaturas.
// Uso: montarGaleria(elemento, ["/static/images/a.jpg", ...], "Nome do produto",
//                    ["/static/images/miniaturas/a.webp", ...])  // opcional
// Teclado: ← → com a galeria em foco. Celular: arrastar a foto para o lado.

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

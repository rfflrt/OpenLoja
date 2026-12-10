// Recorte de imagem antes do envio: a pessoa arrasta a foto e dá zoom dentro
// de uma moldura; o que está na moldura vira o arquivo enviado.
//
// Uso: const arquivo = await recortarImagem(arquivoOriginal, {
//          formatos: [                      // a moldura; o primeiro é o padrão
//              { rotulo: "Quadrada", proporcao: 1 },
//              { rotulo: "Original", proporcao: null },  // a da própria foto
//          ],
//          maximo: 1600,                    // maior lado do arquivo gerado
//          titulo: "Ajustar foto",
//          cancelar: "Cancelar",            // texto do botão que desiste
//      });
// Devolve um File, ou null se a pessoa desistir.

const FORMATO_QUADRADO = { rotulo: "Quadrada", proporcao: 1 };
const FORMATO_ORIGINAL = { rotulo: "Original", proporcao: null };

function recortarImagem(arquivo, opcoes = {}) {
  const {
    formatos = [FORMATO_ORIGINAL],
    maximo = 1600,
    titulo = "Ajustar imagem",
    cancelar = "Cancelar",
  } = opcoes;

  return new Promise((resolver) => {
    const url = URL.createObjectURL(arquivo);
    const img = new Image();
    img.onerror = () => {
      URL.revokeObjectURL(url);
      alert(`Não foi possível abrir a imagem "${arquivo.name}".`);
      resolver(null);
    };
    img.onload = () => abrir(img);
    img.src = url;

    function abrir(img) {
      const fundo = document.createElement("div");
      fundo.className = "recorte-fundo";

      const janela = document.createElement("div");
      janela.className = "recorte-janela";
      janela.setAttribute("role", "dialog");
      janela.setAttribute("aria-modal", "true");
      janela.setAttribute("aria-label", titulo);
      janela.innerHTML = `
        <h3></h3>
        <p class="recorte-dica">Arraste para posicionar. Use o controle (ou a roda do mouse / pinça) para aproximar.</p>
        <div class="recorte-formatos" role="group" aria-label="Formato"></div>
        <div class="recorte-moldura"><img alt="" draggable="false"></div>
        <label class="recorte-zoom">
          <span aria-hidden="true">−</span>
          <input type="range" min="1" max="4" step="0.01" value="1" aria-label="Zoom">
          <span aria-hidden="true">+</span>
        </label>
        <div class="recorte-botoes">
          <button type="button" class="recorte-cancelar"></button>
          <button type="button" class="recorte-ok">Usar imagem</button>
        </div>`;
      janela.querySelector("h3").textContent = titulo;
      janela.querySelector(".recorte-cancelar").textContent = cancelar;
      fundo.appendChild(janela);

      const moldura = janela.querySelector(".recorte-moldura");
      const foto = moldura.querySelector("img");
      const controle = janela.querySelector('input[type="range"]');
      foto.src = img.src;

      // proporção (largura / altura) da moldura escolhida
      let proporcao;
      const grupoFormatos = janela.querySelector(".recorte-formatos");
      const botoesFormato = formatos.map((formato) => {
        const botao = document.createElement("button");
        botao.type = "button";
        botao.textContent = formato.rotulo;
        botao.addEventListener("click", () => escolherFormato(formato));
        grupoFormatos.appendChild(botao);
        return { botao, formato };
      });
      if (formatos.length < 2) grupoFormatos.remove();

      function escolherFormato(formato) {
        proporcao = formato.proporcao || img.naturalWidth / img.naturalHeight;
        botoesFormato.forEach(({ botao, formato: f }) => {
          botao.classList.toggle("ativo", f === formato);
          botao.setAttribute("aria-pressed", String(f === formato));
        });
        // moldura cabe na janela: larga ocupa a largura, alta é limitada
        // pela altura da tela
        moldura.style.aspectRatio = String(proporcao);
        moldura.style.width = `min(100%, calc(55vh * ${proporcao}))`;
        zoom = 1;
        dx = 0;
        dy = 0;
        controle.value = "1";
        desenhar();
      }

      document.body.appendChild(fundo);
      const rolagemAnterior = document.body.style.overflow;
      document.body.style.overflow = "hidden";

      // estado: escala sobre o "cobrir a moldura" e deslocamento do centro,
      // em pixels da moldura
      let zoom = 1;
      let dx = 0;
      let dy = 0;

      const medidas = () => {
        const W = moldura.clientWidth;
        const H = moldura.clientHeight;
        const cobrir = Math.max(W / img.naturalWidth, H / img.naturalHeight);
        const escala = cobrir * zoom;
        return { W, H, escala, w: img.naturalWidth * escala, h: img.naturalHeight * escala };
      };

      // a foto sempre cobre a moldura inteira: o deslocamento tem limite
      function desenhar() {
        const { W, H, w, h } = medidas();
        const maxX = (w - W) / 2;
        const maxY = (h - H) / 2;
        dx = Math.max(-maxX, Math.min(maxX, dx));
        dy = Math.max(-maxY, Math.min(maxY, dy));
        foto.style.width = `${w}px`;
        foto.style.height = `${h}px`;
        foto.style.left = `${W / 2 - w / 2 + dx}px`;
        foto.style.top = `${H / 2 - h / 2 + dy}px`;
      }

      // zoom mantendo parado o ponto (px, py) da moldura
      function aplicarZoom(novo, px, py) {
        novo = Math.max(1, Math.min(4, novo));
        const { W, H } = medidas();
        if (px === undefined) {
          px = W / 2;
          py = H / 2;
        }
        const fator = novo / zoom;
        dx = (dx - (px - W / 2)) * fator + (px - W / 2);
        dy = (dy - (py - H / 2)) * fator + (py - H / 2);
        zoom = novo;
        controle.value = String(zoom);
        desenhar();
      }

      controle.addEventListener("input", () => aplicarZoom(Number(controle.value)));

      moldura.addEventListener(
        "wheel",
        (e) => {
          e.preventDefault();
          const r = moldura.getBoundingClientRect();
          aplicarZoom(zoom * Math.exp(-e.deltaY / 500), e.clientX - r.left, e.clientY - r.top);
        },
        { passive: false },
      );

      // arrastar com um dedo/mouse; pinça com dois dedos
      const ponteiros = new Map();
      let pinca = null;
      moldura.addEventListener("pointerdown", (e) => {
        moldura.setPointerCapture(e.pointerId);
        ponteiros.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (ponteiros.size === 2) {
          const [a, b] = [...ponteiros.values()];
          pinca = { dist: Math.hypot(a.x - b.x, a.y - b.y), zoom };
        }
      });
      moldura.addEventListener("pointermove", (e) => {
        const antes = ponteiros.get(e.pointerId);
        if (!antes) return;
        const agora = { x: e.clientX, y: e.clientY };
        ponteiros.set(e.pointerId, agora);
        if (ponteiros.size === 1) {
          dx += agora.x - antes.x;
          dy += agora.y - antes.y;
          desenhar();
        } else if (ponteiros.size === 2 && pinca) {
          const [a, b] = [...ponteiros.values()];
          const r = moldura.getBoundingClientRect();
          aplicarZoom(
            (pinca.zoom * Math.hypot(a.x - b.x, a.y - b.y)) / pinca.dist,
            (a.x + b.x) / 2 - r.left,
            (a.y + b.y) / 2 - r.top,
          );
        }
      });
      const soltar = (e) => {
        ponteiros.delete(e.pointerId);
        if (ponteiros.size < 2) pinca = null;
      };
      moldura.addEventListener("pointerup", soltar);
      moldura.addEventListener("pointercancel", soltar);

      window.addEventListener("resize", desenhar);

      function fechar(resultado) {
        window.removeEventListener("resize", desenhar);
        document.removeEventListener("keydown", aoTeclar);
        fundo.remove();
        document.body.style.overflow = rolagemAnterior;
        URL.revokeObjectURL(url);
        resolver(resultado);
      }

      function aoTeclar(e) {
        if (e.key === "Escape") fechar(null);
      }
      document.addEventListener("keydown", aoTeclar);

      janela.querySelector(".recorte-cancelar").addEventListener("click", () => fechar(null));

      janela.querySelector(".recorte-ok").addEventListener("click", () => {
        const { W, H, escala } = medidas();
        // área da imagem original que está dentro da moldura
        const recorte = {
          x: ((img.naturalWidth * escala - W) / 2 - dx) / escala,
          y: ((img.naturalHeight * escala - H) / 2 - dy) / escala,
          w: W / escala,
          h: H / escala,
        };

        // maior lado limitado a "maximo", sem aumentar além da resolução da foto
        const reducao = Math.min(1, maximo / Math.max(recorte.w, recorte.h));
        const canvas = document.createElement("canvas");
        canvas.width = Math.max(1, Math.round(recorte.w * reducao));
        canvas.height = Math.max(1, Math.round(recorte.h * reducao));
        const ctx = canvas.getContext("2d");
        ctx.imageSmoothingQuality = "high";
        ctx.drawImage(
          img, recorte.x, recorte.y, recorte.w, recorte.h,
          0, 0, canvas.width, canvas.height,
        );

        // formatos que podem ter transparência (logos) viram PNG; fotos, JPEG
        const transparente = ["image/png", "image/webp", "image/gif", "image/avif"];
        const tipo = transparente.includes(arquivo.type) ? "image/png" : "image/jpeg";
        const extensao = tipo === "image/png" ? "png" : "jpg";
        // sem extensão nem o carimbo de um recorte anterior
        const base = (arquivo.name || "imagem")
          .replace(/\.[^.]+$/, "")
          .replace(/-\d{13}$/, "");
        canvas.toBlob(
          (blob) => {
            if (!blob) {
              alert("Não foi possível recortar essa imagem.");
              fechar(null);
              return;
            }
            // nome novo a cada recorte: o navegador não reaproveita a antiga
            fechar(new File([blob], `${base}-${Date.now()}.${extensao}`, { type: tipo }));
          },
          tipo,
          0.9,
        );
      });

      escolherFormato(formatos[0]);
      janela.querySelector(".recorte-ok").focus();
    }
  });
}

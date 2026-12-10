// Recorte de imagem antes do envio: a pessoa arrasta a foto e dá zoom dentro
// de uma moldura com a proporção desejada; o que está na moldura vira o
// arquivo enviado.
//
// Uso: const arquivo = await recortarImagem(arquivoOriginal, {
//          proporcao: 3,          // largura / altura da moldura
//          largura: 1800,         // largura do arquivo gerado, em pixels
//          redondo: false,        // mostra a moldura como círculo (logo)
//          titulo: "Ajustar banner",
//      });
// Devolve um File, ou null se a pessoa cancelar.

function recortarImagem(arquivo, opcoes) {
  const { proporcao, largura, redondo = false, titulo = "Ajustar imagem" } = opcoes;

  return new Promise((resolver) => {
    const url = URL.createObjectURL(arquivo);
    const img = new Image();
    img.onerror = () => {
      URL.revokeObjectURL(url);
      alert("Não foi possível abrir essa imagem.");
      resolver(null);
    };
    img.onload = () => abrir(img);
    img.src = url;

    function abrir(img) {
      const fundo = document.createElement("div");
      fundo.className = "recorte-fundo";
      fundo.innerHTML = `
        <div class="recorte-janela" role="dialog" aria-modal="true" aria-label="${titulo}">
          <h3>${titulo}</h3>
          <p class="recorte-dica">Arraste para posicionar. Use o controle (ou a roda do mouse / pinça) para aproximar.</p>
          <div class="recorte-moldura${redondo ? " recorte-redondo" : ""}">
            <img alt="" draggable="false">
          </div>
          <label class="recorte-zoom">
            <span aria-hidden="true">−</span>
            <input type="range" min="1" max="4" step="0.01" value="1" aria-label="Zoom">
            <span aria-hidden="true">+</span>
          </label>
          <div class="recorte-botoes">
            <button type="button" class="recorte-cancelar">Cancelar</button>
            <button type="button" class="recorte-ok">Usar imagem</button>
          </div>
        </div>`;

      const moldura = fundo.querySelector(".recorte-moldura");
      const foto = moldura.querySelector("img");
      const controle = fundo.querySelector('input[type="range"]');
      foto.src = img.src;
      moldura.style.aspectRatio = String(proporcao);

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

      fundo.querySelector(".recorte-cancelar").addEventListener("click", () => fechar(null));

      fundo.querySelector(".recorte-ok").addEventListener("click", () => {
        const { W, H, escala } = medidas();
        // área da imagem original que está dentro da moldura
        const sx = (img.naturalWidth * escala - W) / 2 - dx;
        const sy = (img.naturalHeight * escala - H) / 2 - dy;
        const recorte = {
          x: sx / escala,
          y: sy / escala,
          w: W / escala,
          h: H / escala,
        };

        // não aumenta além da resolução que a foto tem
        const saidaL = Math.round(Math.min(largura, recorte.w));
        const saidaA = Math.round(saidaL / proporcao);
        const canvas = document.createElement("canvas");
        canvas.width = saidaL;
        canvas.height = saidaA;
        const ctx = canvas.getContext("2d");
        ctx.imageSmoothingQuality = "high";
        ctx.drawImage(img, recorte.x, recorte.y, recorte.w, recorte.h, 0, 0, saidaL, saidaA);

        // PNG mantém o fundo transparente de logos; fotos vão em JPEG
        const tipo = arquivo.type === "image/png" ? "image/png" : "image/jpeg";
        const extensao = tipo === "image/png" ? "png" : "jpg";
        const base = (arquivo.name || "imagem").replace(/\.[^.]+$/, "");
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

      desenhar();
      fundo.querySelector(".recorte-ok").focus();
    }
  });
}

const form = document.getElementById("settings-form");

const logoInput = document.getElementById("logo");
const bannerInput = document.getElementById("banner");

const logoPreview = document.getElementById("logo-preview");
const bannerPreview = document.getElementById("banner-preview");

// mesma proporção do .about-hero em loja.css
const PROPORCAO_BANNER = 3;

window.addEventListener("DOMContentLoaded", async () => {

    const resposta = await fetch("/loja");

    if (!resposta.ok) return;

    const loja = await resposta.json();

    document.getElementById("nome-loja").value = loja.nome || "";
    document.getElementById("slogan").value = loja.slogan || "";
    document.getElementById("descricao").value = loja.descricao || "";

    document.getElementById("cor-primaria").value = loja.cor_primaria || "#232978";
    document.getElementById("cor-secundaria").value = loja.cor_secundaria || "#ffffff";
    document.getElementById("cor-destaque").value = loja.cor_destaque || "#0d6efd";

    document.getElementById("email").value = loja.email || "";
    document.getElementById("telefone").value = loja.telefone || "";
    document.getElementById("whatsapp").value = loja.whatsapp || "";
    document.getElementById("endereco").value = loja.endereco || "";

    document.getElementById("instagram").value = loja.instagram || "";
    document.getElementById("facebook").value = loja.facebook || "";

    document.getElementById("horario").value = loja.horario || "";
    document.getElementById("trocas").value = loja.trocas || "";
    document.getElementById("devolucao").value = loja.devolucao || "";
    document.getElementById("aviso-foto").value = loja.aviso_foto ?? "";

});

// logo e banner passam pelo recorte antes de serem enviados
const recortes = { logo: null, banner: null };

function escolherComRecorte(input, preview, chave, opcoes) {
    input.addEventListener("change", async () => {
        const original = input.files[0];
        recortes[chave] = null;
        preview.style.display = "none";
        if (!original) return;

        const recortado = await recortarImagem(original, opcoes);
        if (!recortado) {
            input.value = ""; // cancelou: nada a enviar
            return;
        }
        recortes[chave] = recortado;
        preview.src = URL.createObjectURL(recortado);
        preview.style.display = "block";
    });
}

// na página "Sobre nós" a logo fica num círculo; no cabeçalho da loja, no
// formato que tiver
escolherComRecorte(logoInput, logoPreview, "logo", {
    formatos: [FORMATO_QUADRADO, FORMATO_ORIGINAL],
    maximo: 800,
    titulo: "Ajustar logo",
});

// o banner é recortado na proporção em que aparece na página "Sobre nós"
escolherComRecorte(bannerInput, bannerPreview, "banner", {
    formatos: [{ rotulo: "Banner", proporcao: PROPORCAO_BANNER }],
    maximo: 1800,
    titulo: "Ajustar banner",
});

form.addEventListener("submit", async (e)=>{

    e.preventDefault();

    const dados = {
        nome: document.getElementById("nome-loja").value,
        slogan: document.getElementById("slogan").value,
        descricao: document.getElementById("descricao").value,

        cor_primaria: document.getElementById("cor-primaria").value,
        cor_secundaria: document.getElementById("cor-secundaria").value,
        cor_destaque: document.getElementById("cor-destaque").value,

        email: document.getElementById("email").value,
        telefone: document.getElementById("telefone").value,
        whatsapp: document.getElementById("whatsapp").value,
        endereco: document.getElementById("endereco").value,

        instagram: document.getElementById("instagram").value,
        facebook: document.getElementById("facebook").value,

        horario: document.getElementById("horario").value,
        trocas: document.getElementById("trocas").value,
        devolucao: document.getElementById("devolucao").value,
        aviso_foto: document.getElementById("aviso-foto").value.trim()
    };

    const resposta = await fetch("/loja",{
        method:"PUT",
        headers:{
            "Content-Type":"application/json"
        },
        body:JSON.stringify(dados)
    });

    if(!resposta.ok){
        alert("Erro ao salvar.");
        return;
    }

    if(recortes.logo){

        const formLogo = new FormData();
        formLogo.append("logo",recortes.logo);

        await fetch("/loja/logo",{
            method:"POST",
            body:formLogo
        });

    }

    if(recortes.banner){

        const formBanner = new FormData();
        formBanner.append("banner",recortes.banner);

        await fetch("/loja/banner",{
            method:"POST",
            body:formBanner
        });

    }

    alert("Configurações salvas com sucesso.");

});
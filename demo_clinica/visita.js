// El proxy de pruebas retira las cookies. La pestaña conserva su visita sin añadirla a la URL.
const clave = "demo-clinica";
const inicial = document.querySelector('meta[name="demo-visita"]').content;
let visita = sessionStorage.getItem(clave) || inicial;
let pendiente = false;

async function mostrar(url, opciones = {}, historial = true) {
  if (pendiente) return;
  pendiente = true;
  try {
    const respuesta = await fetch(url, {
      ...opciones, mode: "same-origin", headers: {"X-Demo-Visita": visita}
    });
    const pagina = new DOMParser().parseFromString(await respuesta.text(), "text/html");
    const marca = pagina.querySelector('meta[name="demo-visita"]');
    if (!respuesta.ok || !marca) throw new Error();
    visita = marca.content;
    sessionStorage.setItem(clave, visita);
    const destino = new URL(respuesta.url);
    if (historial) history.pushState(null, "", destino);
    document.title = pagina.title;
    document.body.replaceWith(pagina.body);
    window.scrollTo(0, 0);
    const aviso = document.getElementById("mensaje");
    if (aviso) aviso.focus();
  } catch {
    const error = document.createElement("p");
    error.role = "alert";
    error.textContent = "No se pudo abrir la página. Recarga para comprobar el último paso.";
    document.body.prepend(error);
  } finally {
    pendiente = false;
  }
}

document.addEventListener("submit", evento => {
  const formulario = evento.target;
  if (new URL(formulario.action).origin !== location.origin) return;
  evento.preventDefault();
  const datos = new FormData(formulario, evento.submitter);
  mostrar(formulario.action, {method: "POST", body: new URLSearchParams(datos)});
});

document.addEventListener("click", evento => {
  const enlace = evento.target.closest("a[href]");
  if (!enlace || enlace.origin !== location.origin || evento.ctrlKey || evento.metaKey || evento.shiftKey) return;
  evento.preventDefault();
  mostrar(enlace.href);
});

window.addEventListener("popstate", () => mostrar(location.href, {}, false));
if (visita !== inicial) mostrar(location.href, {}, false);
else sessionStorage.setItem(clave, visita);

// Selector de controles del catálogo oficial de NIST CSF 2.0.
//
// Va en un archivo aparte y no incrustado en la plantilla porque la política de
// seguridad de contenido de la aplicación no permite scripts en línea
// (default-src 'self'). Muestra el identificador junto a su título oficial, que
// es la barrera que permite al revisor comprobar la sugerencia.

document.addEventListener('input', async (evento) => {
  const campo = evento.target;
  if (!campo.classList.contains('buscador-control')) return;

  const caja = campo.parentElement.querySelector('.resultados-control');
  if (!caja) return;

  const texto = campo.value.trim();
  if (texto.length < 2) {
    caja.hidden = true;
    return;
  }

  let filas = [];
  try {
    const respuesta = await fetch('/controles/buscar?q=' + encodeURIComponent(texto));
    if (!respuesta.ok) return;
    filas = await respuesta.json();
  } catch (error) {
    return;
  }

  // Se construye el nodo con textContent, nunca con innerHTML: el título viene
  // de la base de datos y no debe interpretarse como HTML.
  caja.textContent = '';
  for (const fila of filas) {
    const opcion = document.createElement('div');
    const codigo = document.createElement('code');
    codigo.textContent = fila.identificador;
    opcion.appendChild(codigo);
    opcion.appendChild(document.createTextNode(' — ' + fila.titulo));
    opcion.addEventListener('mousedown', () => {
      campo.value = fila.identificador;
      caja.hidden = true;
    });
    caja.appendChild(opcion);
  }
  caja.hidden = filas.length === 0;
});

document.addEventListener('focusout', (evento) => {
  if (!evento.target.classList.contains('buscador-control')) return;
  window.setTimeout(() => {
    const caja = evento.target.parentElement.querySelector('.resultados-control');
    if (caja) caja.hidden = true;
  }, 150);
});

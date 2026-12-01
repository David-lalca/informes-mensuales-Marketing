// Mientras haya informes en cola o generándose, consulta el estado y recarga al terminar.
(function () {
  if (document.body.dataset.pendiente !== "1") return;

  async function comprobar() {
    try {
      const respuesta = await fetch("/api/tareas");
      const tareas = Object.values(await respuesta.json());
      const pendiente = tareas.some((t) => t.estado === "en cola" || t.estado === "generando");
      if (!pendiente) {
        window.location.reload();
        return;
      }
    } catch (error) {
      // El panel se ha cerrado o reiniciado: se vuelve a intentar
    }
    setTimeout(comprobar, 3000);
  }

  setTimeout(comprobar, 3000);
})();

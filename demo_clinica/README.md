# Demostración para clínicas

Dos pantallas con datos inventados. Solo hace falta Python 3.10 o posterior. Desde la raíz del repositorio:

```bash
python3 -m demo_clinica
```

En Windows, usa `python -m demo_clinica`. Después abre `http://127.0.0.1:8791/`.
Si el puerto está ocupado, añade `--puerto 8792`. Para cerrar, pulsa Ctrl+C.

- No envía mensajes. El texto del aviso solo se lee en pantalla.
- En la pantalla del hueco, un clic que llega menos de un segundo después de un cambio no cuenta. Así, un doble clic no responde por nadie.
- No guarda nada en el disco. Al cerrarla, los cambios se pierden.
- No usa los módulos ni la base de datos de la aplicación principal.
- No conoce los festivos: el hueco cae en el siguiente día de lunes a viernes.
- No la uses con datos de pacientes reales.

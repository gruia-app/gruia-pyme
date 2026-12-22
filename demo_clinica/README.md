# Demostración para clínicas

Dos pantallas con datos inventados. Solo hace falta Python 3.10 o posterior. Desde la raíz del repositorio:

```bash
python3 -m demo_clinica
```

En Windows, usa `python -m demo_clinica`. Después abre `http://127.0.0.1:8791/`.
Si el puerto está ocupado, añade `--puerto 8792`. Para cerrar, pulsa Ctrl+C.

## Presupuestos

1. La hoja grande enseña a quién toca llamar. La lista de la derecha lleva este orden: atrasadas, hoy, sin fecha y más adelante.
2. Pulsa otra fila para abrir a esa persona. Su dirección es `/presupuestos?ver=ID`.
3. Después de llamar, pulsa el resultado. «Volver a llamar» pide antes el día.
4. Pulsa «Corregir» si te has equivocado. Cambia la última respuesta y conserva su fecha, sea de hoy o de otro día.
5. Cuando lo que queda toca otro día, la pantalla dice que por hoy has terminado. Puedes adelantar una llamada desde la lista.

## Hueco y espera

1. Pulsa «Proponer» para ofrecer la hora libre a la primera persona con permiso.
2. Anota si acepta o no puede. Si no puede, la pantalla pasa a la siguiente persona con permiso.
3. Marca o desmarca el permiso de cada persona en la lista de espera.
4. «Acepta» y «No puede» no se corrigen. Para repetirlo, pulsa «Empezar de nuevo», que borra también las llamadas anotadas.

## Qué debes saber

- No envía mensajes. El texto del aviso solo se lee en pantalla.
- No guarda nada en el disco. Al cerrarla, los cambios se pierden.
- Usa una cookie sin datos. Con ella, el botón «Atrás» no enseña una pantalla antigua.
- No uses datos de pacientes reales.
- Un doble clic cuenta como uno. Un clic en una página antigua no guarda nada y la pantalla lo dice.
- «Otro día» acepta días laborables de los próximos seis meses.
- Las fechas se calculan al arrancar y al pulsar «Empezar de nuevo». Si la dejas abierta varios días, púlsalo.
- Los días laborables van de lunes a viernes, sin los festivos nacionales de España. No conoce los festivos autonómicos ni los locales, ni los que se trasladan a otro día.
- No usa los módulos ni la base de datos de la aplicación principal. Tampoco usa JavaScript.

## Imágenes y letras

- Los personajes Tiro y Cami y sus cuatro imágenes son de Gruia, con todos los derechos reservados. Están en `demo_clinica/personajes/`.
- La licencia MIT del repositorio no las cubre. Se incluyen para ejecutar y enseñar esta demostración sin cambiarlas. Lee [su licencia](personajes/LICENCIA.md).
- Para otro uso, pide permiso a Gruia o borra esa carpeta. Si falta alguna de las cuatro, la demostración funciona igual y dibuja objetos de papel.
- Las letras Bricolage Grotesque e Inter llevan licencia OFL. Su texto está en `demo_clinica/fuentes/`.

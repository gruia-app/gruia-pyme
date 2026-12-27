# Demostración para clínicas

Tres pantallas con datos inventados. Solo hace falta Python 3.10 o posterior. No necesitas saber programar.

## Cómo abrirla

1. Entra en la [página del proyecto en GitHub](https://github.com/gruia-app/gruia-pyme). Pulsa «Code» y después «Download ZIP».
2. Descomprime el ZIP. En Windows, pulsa el fichero con el botón derecho y elige «Extraer todo».
3. Instala Python 3.10 o posterior desde [python.org](https://www.python.org/downloads/). Si ya lo tienes, pasa al punto 4.
   - En Windows, abre su [página para Windows](https://www.python.org/downloads/windows/) y descarga «Windows installer (64-bit)». Antes de pulsar «Install Now», marca la casilla «Add python.exe to PATH». En las primeras versiones de Python 3.10 se llama «Add Python 3.10 to PATH».
   - Si usas «Python install manager», esa casilla no aparece y no hace falta.
4. Busca la carpeta que contiene `demo_clinica`. Suele llamarse `gruia-pyme-main`. Abre ahí una terminal, no dentro de `demo_clinica`.
   - En Windows, abre esa carpeta, escribe `cmd` en la barra de la dirección y pulsa Intro.
   - En Mac, abre la aplicación Terminal y escribe `cd` y un espacio. Arrastra la carpeta a la ventana y pulsa Intro.
   - En Linux, pulsa la carpeta con el botón derecho y elige abrir una terminal.
5. Escribe el comando de tu sistema y pulsa Intro.
   - Windows: `python -m demo_clinica`
   - Mac y Linux: `python3 -m demo_clinica`
6. Deja esa ventana abierta. En el navegador, abre `http://127.0.0.1:8791/`.
7. Para cerrar la demostración, vuelve a esa ventana y pulsa Ctrl+C.

### Si algo falla

- **Windows no encuentra `python`**: repite el punto 3 con la casilla marcada. Después abre otra terminal.
- **Sale «No module named demo_clinica»**: la terminal está en otra carpeta. Repite el punto 4 con la carpeta que contiene `demo_clinica`.
- **Sale «No se puede usar el puerto 8791»**: otro programa lo usa o la demostración ya está abierta. Añade `--puerto 8792` al final del comando. Después abre la dirección que sale en la ventana.

## Presupuestos

1. La hoja grande enseña a quién toca llamar. La lista de la derecha lleva este orden: atrasadas, hoy, sin fecha y más adelante.
2. Pulsa otra fila para abrir a esa persona. Su dirección es `/presupuestos?ver=ID`.
3. Después de llamar, pulsa el resultado. «Volver a llamar» pide antes el día.
4. Pulsa «Corregir» si te has equivocado. Cambia la última respuesta y conserva su fecha, sea de hoy o de otro día.
5. Cuando lo que queda toca otro día, la pantalla dice que por hoy has terminado. Puedes adelantar una llamada desde la lista.

## Huecos

1. Abre «Huecos». Pulsa «Anotar cancelación» para liberar la cita de Lía en Norte.
2. Pulsa «Proponer» para ofrecerla a quien tiene permiso y cumple los requisitos de tratamiento, centro y horario.
3. Anota si acepta o no puede. Si no puede, la pantalla pasa a la siguiente.
4. Si te has equivocado, pulsa «Corregir». Deshace la última respuesta o, si no hay ninguna, la cancelación.
5. Marca o desmarca el permiso de cada persona en la lista. Si la hora no le sirve, su hoja dice por qué.

## Reseñas

1. La hoja grande enseña a quién preguntar cómo le fue la visita de los dos últimos días de trabajo. El texto solo se lee.
2. Anota su respuesta: bien, regular o mal. Si no contesta, anótalo también.
3. Invítala a dejar su opinión en Google. El texto y el momento son iguales para todo el mundo, haya ido como haya ido y aunque no conteste.
4. Si no le fue bien, la pantalla pide además que quien lleva la clínica la llame hoy.
5. Si alguien pidió la primera visita en la web y no vino, la pantalla propone escribirle para ofrecerle otra hora. Si la quiere, entra la última en la lista de espera de «Huecos». A esa persona no se le pide reseña.
6. Sin permiso no se escribe a nadie.
7. «Corregir el último paso» vuelve atrás de uno en uno.

## Qué debes saber

- No envía mensajes. El texto del aviso solo se lee en pantalla.
- No guarda nada en el disco. Al cerrarla, los cambios se pierden.
- Solo se abre desde este ordenador. Con `--sitio NOMBRE` la enseña un servidor web HTTPS de este mismo ordenador. Cada visitante ve sus propios datos inventados, con una cookie al azar que caduca a las dos horas. Los buscadores no la guardan.
- Usa una cookie sin datos. Con ella, el botón «Atrás» no enseña una pantalla antigua.
- No uses datos de pacientes reales.
- Un doble clic cuenta como uno. Si esa persona ya ha cambiado en otra página, el clic no guarda nada y la pantalla lo dice.
- Tres o más clics lentos en el mismo punto pueden cambiar algo que no querías: el permiso de otra persona en un móvil, o una respuesta al cancelar «Otro día». Corrígelo con la casilla o con «Corregir».
- «Otro día» acepta días laborables de los próximos seis meses.
- Las fechas se calculan al arrancar y al pulsar «Empezar de nuevo». Si la dejas abierta varios días, púlsalo.
- Los días laborables van de lunes a viernes, sin los festivos nacionales de España. No conoce los festivos autonómicos ni los locales, ni los que se trasladan a otro día.
- No usa los módulos ni la base de datos de la aplicación principal. Tampoco usa JavaScript. Con «--sitio», cada visitante se reconoce por una cookie: el servidor web de delante tiene que dejarla pasar.

## Imágenes y letras

- Los personajes Tiro y Cami y sus cuatro imágenes son de Gruia, con todos los derechos reservados. Están en `demo_clinica/personajes/`.
- La licencia MIT del repositorio no las cubre. Se incluyen para ejecutar y enseñar esta demostración sin cambiarlas. Lee [su licencia](personajes/LICENCIA.md).
- Para otro uso, pide permiso a Gruia o borra esa carpeta. Si falta alguna de las cuatro, la demostración funciona igual y dibuja objetos de papel.
- Las letras Bricolage Grotesque e Inter llevan licencia OFL. Su texto está en `demo_clinica/fuentes/`.

# gruia-pyme (MIT)

Herramientas de código abierto para pequeñas y medianas empresas. Funcionan en tu ordenador, sin suscripciones ni dependencias externas.

- **Licencia 100% libre (MIT)**: úsalo, adáptalo y consérvalo para siempre en tu empresa.
- **Datos en tu ordenador**: base de datos SQLite en un solo fichero (`data/gruia_pyme.db`), copia de seguridad con un clic (`backups/`), exportación limpia a Excel/CSV protegida contra fórmulas maliciosas y registro de auditoría.
- **Borradores de WhatsApp.** Revisa el mensaje antes de enviarlo.

## Opción 1: Pide a tu Claude o Grok que te lo instale ahora

Copia y pega este texto en **Claude Code**, **Claude Desktop**, **Grok** o **Codex**:

```text
Clona https://github.com/gruia-app/gruia-pyme, lee CLAUDE.md y AGENTS.md, hazme 4 preguntas cortas sobre mi empresa y dejame la app funcionando en mi ordenador con el modulo mas adecuado (o crea uno adaptado) despues de pasar los tests y python3 cli.py doctor.
```

## Opción 2: Arranque manual en 3 comandos

```bash
git clone https://github.com/gruia-app/gruia-pyme.git
cd gruia-pyme
python3 cli.py init && python3 -m unittest discover -s tests -v && python3 run.py
```

En Windows PowerShell también puedes ejecutar: `./scripts/install.ps1` y luego `python run.py`.

Abre en tu navegador: `http://127.0.0.1:8787/`

## Módulos incluidos por sector

| Sector | App incluida | Qué resuelve desde el día 1 | Guía y demo en gruia.app |
| --- | --- | --- | --- |
| Reformas e instaladores | **ObraControl** | Estado «Pendiente de llamar» y mensaje preparado | [IA para empresas de reformas](https://gruia.app/) |
| Clínica dental y estética | **SillónLibre** | Lista de huecos y lista de espera | [IA para clínicas dentales](https://gruia.app/) |
| Asesoría fiscal y gestoría | **TrimestreAlDía** | Estado «Foto ilegible» y mensaje para pedir otra foto | [IA para asesorías fiscales](https://gruia.app/) |

## Ayuda con la instalación

[Reserva 10 minutos con Roberto](https://agenda.gruia.app/robertosimplificando/gruia-demo?utm_source=gruia-pyme&utm_medium=readme&utm_campaign=oss) si necesitas ayuda con la instalación.

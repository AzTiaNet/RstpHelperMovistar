# RstpHelperMovistar

Plugin OPNsense (`os-rtsphelper`). Idioma de trabajo: español.

- No tocar el OPNsense del usuario sin permiso explícito; desarrollar y probar con los tests (incluyen un servidor RTSP simulado).
- Leer datos de los decos (MAC, modelo, DHCP) solo con permiso.
- Tests: `python3 -m unittest discover -s tests -v`.
- Diseño y fallos corregidos: `docs/ARCHITECTURE.md`. Publicar versión: README, sección «Publicar una versión».
- Interfaz, mensajes y comentarios del código en inglés (requisito de opnsense/plugins); traducciones en `lang/` con `scripts/i18n.py` (la CI exige que estén completas). Ver `docs/UPSTREAM.md`.

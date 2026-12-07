# Pedir la inclusión en opnsense/plugins

El código ya sigue las normas del repositorio oficial: licencia BSD 2-Clause en cada fichero, interfaz y mensajes en inglés, `Makefile` de `plugins.mk` y scripts de paquete con sus nombres (`+POST_INSTALL.post`, `+PRE_DEINSTALL.pre`, `+POST_DEINSTALL.post`). Mientras tanto se distribuye desde nuestro repositorio pkg con traducciones propias.

## Qué cambia al enviarlo

| Aquí (repositorio propio) | En opnsense/plugins |
|---|---|
| Traducciones en `lang/*.po`, compiladas a `/usr/local/share/locale/<idioma>/LC_MESSAGES/os-rtsphelper.mo` | Las cadenas se traducen en [opnsense/lang](https://github.com/opnsense/lang) (dominio `OPNsense`). Se quitan `lang/`, `scripts/i18n.py` y `library/OPNsense/RTSPHelper/Translator.php`, y los usos de `Translator` en `IndexController` y `Api/SettingsController` |
| `scripts/build-pkg.sh` añade registro en firmware y limpieza de cachés | Lo hace `Mk/plugins.mk` y el instalador del firmware |
| `install.sh`, CI con VM FreeBSD y GitHub Pages | No se envían |
| `PLUGIN_MAINTAINER= AzTiaNet`, `PLUGIN_WWW` del repo | Poner un correo de contacto real |

Ficheros a copiar en `net/rtsphelper/`: `Makefile`, `pkg-descr`, `+POST_INSTALL.post`, `+PRE_DEINSTALL.pre`, `+POST_DEINSTALL.post` y `src/`.

## Pasos

1. Dejarlo funcionando una temporada en uso real (con Movistar: carta, grabaciones, varios decos y reinicios del cortafuegos).
2. En un clon de [opnsense/plugins](https://github.com/opnsense/plugins), copiar a `net/rtsphelper/` y pasar `make lint` y `make style` (PSR-12 para PHP, pycodestyle para Python).
3. Abrir un *issue* en opnsense/plugins (o escribir a project@opnsense.org) presentando el plugin: qué resuelve (RTSP/RTP de IPTV detrás de NAT, sustituto del antiguo script de QuentinC/JGeek00), que es Python puro sin binarios y que hay quien lo mantiene.
4. Si lo aceptan, enviar el *pull request* con un commit por cada directorio de `src/`, como pide su README.
5. Enviar a opnsense/lang las cadenas de `lang/os-rtsphelper.pot` con la traducción de `lang/es_ES.po`.

Aviso: en febrero de 2026 el equipo dijo en el foro que tiene poco tiempo para revisar plugins nuevos y que dirá que no más a menudo ([hilo](https://forum.opnsense.org/index.php?topic=50914.0)).

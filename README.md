# os-rtsphelper — RTSP Helper para OPNsense

Plugin de OPNsense que permite que los decodificadores IPTV (por ejemplo los de **Movistar**: carta/vídeo bajo demanda y grabaciones) funcionen detrás del cortafuegos. Intercepta las conexiones RTSP hacia los servidores que configures, las reenvía sin modificarlas y abre **sólo mientras dura la sesión** los puertos UDP que el deco pide para recibir el vídeo.

Es una reescritura completa de [JGeek00/opnsense-rtsp-helper](https://github.com/JGeek00/opnsense-rtsp-helper) (creado originalmente por [QuentinC](https://github.com/QuentinC)), como plugin MVC nativo, con un repositorio de paquetes para instalarlo y actualizarlo desde OPNsense y con los fallos del original corregidos (lista en [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#fallos-del-plugin-original-corregidos)).

## Instalación

En OPNsense, entra por SSH o consola, elige la opción **8 (Shell)** y ejecuta:

```sh
fetch -o - https://aztianet.github.io/RstpHelperMovistar/install.sh | sh
```

El script añade el repositorio de paquetes (`/usr/local/etc/pkg/repos/rtsphelper.conf`) e instala `os-rtsphelper`. No hace falta reiniciar.

Si prefieres instalarlo desde la interfaz web, añade solo el repositorio y luego ve a **Sistema > Firmware > Plugins**, busca `os-rtsphelper` y pulsa **+**:

```sh
fetch -o - https://aztianet.github.io/RstpHelperMovistar/install.sh | sh -s -- --solo-repo
```

Si tenías el plugin antiguo (instalado con su `install.sh`), su configuración se importa automáticamente y sus ficheros se eliminan.

## Actualización

Las nuevas versiones llegan como cualquier otro plugin: **Sistema > Firmware > Actualizaciones**. También aparece en **Sistema > Firmware > Plugins** como `os-rtsphelper`. Desde la consola: `pkg upgrade os-rtsphelper`.

## Configuración (Servicios > RTSP Helper)

- **Ajustes**
  - *Interfaz de entrada del vídeo*: la interfaz por la que llega el RTP. Con Movistar, la interfaz IPTV (VLAN 2); con otros operadores, normalmente la WAN.
  - *Detectar los servidores automáticamente*: en vez de usar la lista de servidores, toma como servidores RTSP (puerto 554) todas las redes que la tabla de rutas manda por la interfaz de vídeo (con Movistar, la ruta estática a `172.26.0.0/16` por la puerta de enlace IPTV). Revisa las rutas cada minuto. Si no hay ninguna ruta por esa interfaz, avisa en el registro. Desactivado por defecto mientras se prueba en OPNsense reales.
  - *Origen del vídeo permitido* (avanzado): por defecto sólo se acepta vídeo desde la red del servidor RTSP.
- **Servidores RTSP**: IP o red de los servidores. Vienen precargadas las de Movistar (`172.26.85.0/24` y `172.26.86.0/23`, puerto 554). Sólo se intercepta el tráfico hacia estas redes, así que las cámaras de tu LAN no se ven afectadas. Cada dirección usa una escucha local: evita redes mayores de /20 (límite configurable).
- **Clientes permitidos**: qué decos pueden usarlo y qué puertos UDP pueden pedir. Vacío = cualquier IP privada, puertos 1024-65535.
- **Sesiones activas**: decos conectados y puertos abiertos en este momento.

Pulsa **Aplicar** (*Apply*) tras cambiar algo. El registro está en **Servicios > RTSP Helper > Registro**; activa «Registro detallado» para ver cada petición.

Requisito con Movistar: el cortafuegos debe tener ruta hacia `172.26.0.0/16` por la puerta de enlace IPTV (configuración habitual de IPTV de Movistar en OPNsense).

## Idiomas

La interfaz está en inglés y se muestra en castellano si OPNsense está configurado en español (*Sistema > Configuración > General > Idioma*). Las traducciones están en `lang/`:

```sh
python3 scripts/i18n.py extract   # regenerar lang/os-rtsphelper.pot tras cambiar textos
python3 scripts/i18n.py update    # añadir las cadenas nuevas a cada lang/*.po
python3 scripts/i18n.py check     # la CI falla si falta alguna traducción
```

Para añadir un idioma, copia `lang/os-rtsphelper.pot` a `lang/<código>.po` (p. ej. `fr_FR.po`, el mismo código que usa OPNsense) y tradúcelo.

## Repositorio oficial de OPNsense

El plugin está preparado para proponerlo en [opnsense/plugins](https://github.com/opnsense/plugins). Los pasos y lo que cambia están en [docs/UPSTREAM.md](docs/UPSTREAM.md).

## Desinstalación

```sh
pkg delete os-rtsphelper
rm /usr/local/etc/pkg/repos/rtsphelper.conf /usr/local/etc/pkg/keys/rtsphelper.pub
```

## Desarrollo

```sh
python3 -m unittest discover -s tests -v
```

Los tests cubren el parser RTSP, permisos, generación de reglas pf, un proxy de extremo a extremo contra un servidor RTSP simulado y las traducciones. La CI comprueba además la sintaxis PHP, XML y shell.

Estructura: `src/` es el árbol que se instala en `/usr/local`; `+*.pre`/`+*.post` son los scripts del paquete (con el formato de opnsense/plugins); `lang/` las traducciones; `scripts/build-pkg.sh` construye el paquete y el repositorio (en FreeBSD).

## Publicar una versión

1. Sube `PLUGIN_VERSION` en el `Makefile` (p. ej. `1.0.1`) en una rama y fusiónala en `main`.
2. Al llegar a `main`, la CI construye el paquete en una VM FreeBSD y publica el repositorio pkg en GitHub Pages. Los OPNsense que lo tengan instalado verán la actualización en Sistema > Firmware.
3. Opcional: crea el tag (`git tag v1.0.1 && git push origin v1.0.1`) para tener una *Release* en GitHub con el `.pkg` adjunto.

Configuración inicial del repositorio de GitHub (una vez):

- *Settings > Pages > Source*: **GitHub Actions**.
- Opcional, para firmar el repositorio de paquetes: genera una clave con `openssl genrsa -out repo.key 4096` y guárdala en *Settings > Secrets > Actions* como `PKG_SIGNING_KEY`. La CI publicará la clave pública y `install.sh` la usará para verificar los paquetes. Guarda `repo.key` fuera del repositorio.

## Licencia

BSD 2-Clause. Basado en el trabajo de QuentinC y JGeek00.

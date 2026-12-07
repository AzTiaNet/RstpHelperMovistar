# Arquitectura

```
deco (LAN) ──TCP 554──▶ pf rdr (ancla rtsphelper/hN, tag RTSPHELPER) ──▶ 127.0.0.1:<puerto por servidor>
                                                                          │  proxy (rtsphelper.py)
                                                                          ├─▶ servidor RTSP (reenvío intacto)
                                                                          └─ SETUP/TEARDOWN ─▶ ancla rtsphelper:
                                                                               rdr udp <puerto> -> deco
                                                                               pass udp desde la red del servidor
```

## Piezas

| Fichero | Función |
|---|---|
| `src/opnsense/scripts/OPNsense/RTSPHelper/rtsphelper.py` | Demonio: escucha, proxy, parser RTSP, reglas pf |
| `src/opnsense/scripts/OPNsense/RTSPHelper/sessions.py` | Sesiones activas en JSON para la UI |
| `src/etc/rc.d/rtsphelper` | Arranque con `daemon(8)` (`-r`: se reinicia si muere) |
| `src/etc/inc/plugins.inc.d/rtsphelper.inc` | Registro del servicio, anclas pf (`rdr` y filtro en *head*) y log propio |
| `src/opnsense/mvc/...` | Modelo, API, formularios y vista (Servicios > RTSP Helper) |
| `src/opnsense/mvc/.../Migrations/M1_0_0.php` | Importa la configuración del plugin antiguo o crea los servidores de Movistar |
| `src/opnsense/service/...` | Acciones de configd y plantillas (`/usr/local/etc/rtsphelper/rtsphelper.conf`, `/etc/rc.conf.d/rtsphelper` y el filtro de syslog-ng que manda el programa `rtsphelper` a `/var/log/rtsphelper/`) |
| `+POST_INSTALL.post`, `+PRE_DEINSTALL.pre`, `+POST_DEINSTALL.post` | Pasos propios de instalación/desinstalación (formato de opnsense/plugins) |
| `scripts/build-pkg.sh` | Construye el paquete (añade los pasos estándar de `plugins.mk`) y el repositorio pkg |
| `lang/*.po`, `scripts/i18n.py`, `library/OPNsense/RTSPHelper/Translator.php` | Traducciones propias (dominio gettext `os-rtsphelper`) mientras el plugin no esté en opnsense/lang |

## Reglas pf que se generan

Ancla `rtsphelper` (enganchada por OPNsense como `rdr-anchor` y como `anchor` al principio del filtrado):

```
rdr-anchor "h0" inet proto tcp from any to 172.26.85.0/24 port 554
rdr on vlan0.2 inet proto udp from 172.26.85.0/24 to any port 5000 -> 10.0.5.20      # por cada puerto pedido
block in quick on vlan0.2 tagged RTSPHELPER
pass in quick inet proto tcp from { <clientes permitidos> } to 127.0.0.1 tagged RTSPHELPER keep state
block in quick tagged RTSPHELPER
pass in quick on vlan0.2 inet proto udp from 172.26.85.0/24 to 10.0.5.20 port 5000 keep state label "RTSPHELPER 10.0.5.20 5000"
```

Con la detección automática no hay sub-anclas: una sola regla para todas las redes detectadas (las rutas con puerta de enlace por la interfaz de vídeo, leídas de `netstat -rn -f inet` cada minuto):

```
rdr on ! vlan0.2 inet proto tcp from any to { 172.26.0.0/16 } port 554 tag RTSPHELPER -> 127.0.0.1 port N
```

Como todas las conexiones llegan a la misma escucha, el demonio pregunta a pf el destino original de cada una (`DIOCNATLOOK` sobre `/dev/pf`, como squid). Así el tamaño de la red no importa.

Sub-ancla `rtsphelper/h0`: una `rdr ... tag RTSPHELPER -> 127.0.0.1 port N` por dirección de la red.
La regla `rdr-anchor` con la red delante hace que el resto del tráfico no recorra esas reglas.

## Fallos del plugin original corregidos

1. **Se caía con rangos grandes**: `select()` no admite más de 1024 descriptores (una /22 ya lo superaba). Ahora `selectors` (kqueue) y límite de descriptores elevado; máximo de direcciones configurable.
2. **Bloqueo total** si un servidor no respondía (`connect()` bloqueante). Ahora conexión no bloqueante con tiempo límite.
3. **Pérdida de datos**: `send()` sin comprobar envíos parciales. Ahora buffers por sentido con control de flujo.
4. **Caída con datos binarios**: `line.decode()` sobre tramas RTP intercaladas. Ahora parser en bytes que salta tramas `$` y cuerpos.
5. **Cabeceras partidas** entre paquetes TCP no se detectaban. Ahora parser incremental.
6. **Audio + vídeo**: cada SETUP sustituía los puertos del anterior. Ahora se acumulan por sesión; se cierran en TEARDOWN o al cerrar la conexión.
7. **Permisos**: un puerto único (`554`) rompía el arranque; los rangos se comparaban como texto (`"999" > "1024"`); sin permisos no funcionaba nada en silencio. Ahora rangos numéricos y, si no hay permisos, se permiten IPs privadas.
8. **CPU**: bucle con `sleep(0.0001)` y estructuras compartidas entre instancias. Ahora un único bucle de eventos.
9. **Reglas de filtrado al final** (*tail*): «Bloquear redes privadas» en la interfaz IPTV descartaba el vídeo antes. Ahora el ancla de filtrado va al principio.
10. **Página antigua frágil**: guardaba `config` pero leía `config[0]` (sólo funcionaba tras recargar la configuración), sólo con 10 servidores y 3 permisos, sin registro (todo a `print`). Ahora MVC con listas ilimitadas y log propio en Servicios > RTSP Helper > Log.
11. **Cámaras de la LAN interceptadas**: sólo se redirigen las redes de servidores configuradas, y nunca el tráfico que entra por la interfaz IPTV.
12. **Instalación a mano** sin actualizaciones ni desinstalación. Ahora paquete `os-rtsphelper` en un repositorio pkg.

## Pendiente / por confirmar en un OPNsense real (con permiso)

- Probar la carga de reglas con `pfctl` (sintaxis `rdr-anchor` con filtro y `tag`) y el arranque en el arranque del sistema.
- Detección automática: confirmar `DIOCNATLOOK` (estructura de 76 bytes, dirección `PF_OUT` y después `PF_IN`) y el formato de `netstat -rn` en OPNsense. Cuando esté confirmado, activarla por defecto.
- Confirmar que las grabaciones de Movistar envían el RTP desde la misma red del servidor RTSP (si no, poner «Origen del vídeo» en «cualquiera»).

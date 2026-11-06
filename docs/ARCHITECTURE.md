# Arquitectura

```
deco (LAN) ──RTSP──▶ pf: divert-to 127.0.0.1:<port> ──▶ proxy asyncio (sin root)
                                                          │ getsockname() = destino original
                                                          ├─▶ servidor Movistar (reenvío intacto)
                                                          └─ SETUP/TEARDOWN ─▶ PinholeTable
                                                                              │
                                      ayudante root mínimo (pfctl, ancla) ◀───┘
```

- **Sin rutas**: una `rdr` genérica envía al proxy el TCP/554 que sale de las LAN hacia 172.16.0.0/12 (red privada de Movistar); los destinos en redes propias (cámaras, NVR) se excluyen con `no rdr`, detectadas por `ifconfig`; no hay lista de servidores (la guía de bandaancha usa 172.26.85.0/24 y 172.26.86.0/23, pero cambian).
- **Destino original**: el ayudante root lo lee de la tabla de estados de pf (`pfctl -ss`); `getsockname()` queda como alternativa si algún día se usa `divert-to`.
- **Interfaz IPTV**: detectada por su dirección 10.64.0.0/10 (o elegida en la UI).
- **Aperturas mínimas**: solo desde la IP del servidor, solo a ese deco y puerto, con caducidad por inactividad y cierre en TEARDOWN.
- **Separación de privilegios**: proxy como `_rtsphelper`; solo `pf_helper` toca `pfctl`, validando todo.
- **Detección de decos** (hecha la parte RTSP; falta DHCP/ARP): comportamiento (IGMP a 239.x, RTSP a 172.26.0.0/16), DHCP (OUI, opción 60, hostname), sesiones de igmpproxy. Modos «pendiente de aprobar» (defecto, fijado por MAC+IP) y «automático» (interfaces elegidas).

## Estado

| Pieza | Estado |
|---|---|
| Parser RTSP (`rtsp.py`) | hecho + tests |
| Tabla de aperturas (`policy.py`) | hecho + tests |
| Render/validación pf (`pf_helper.py`) | hecho + tests; redes permitidas fijadas por el ayudante |
| Transporte proxy→ayudante (`helper_ipc.py`, `pf_helperd.py`) | hecho + tests; el ayudante arranca en simulación (`apply = no`) |
| Proxy (`proxy.py`) | funcional contra servidor simulado (test e2e); sin probar con pf real |
| Plugin MVC (modelo, API, vistas, configd) | esqueleto sin probar en OPNsense |
| Interceptación `rdr` genérica + ancla (`registerAnchor`) | hecho + tests; sin probar en pf real |
| Destino original por tabla de estados | hecho + tests; **formato de `pfctl -ss` por confirmar** |
| Detección de interfaz IPTV y redes LAN | hecho + tests (parser de `ifconfig`) |
| Registro de decos (pendiente/automático) | hecho + tests; falta MAC desde ARP/DHCP y botón de aprobar |
| Choque de puertos entre decos | detectado y rechazado; falta reasignación |
| Widget del dashboard | pendiente |
| Empaquetado `.pkg` / CI | pendiente |

## Por confirmar en el OPNsense real (solo lectura, con permiso)

- Formato exacto de `pfctl -ss` para estados de una `rdr` (`127.0.0.1:8554 (172.26.x.x:554) <- deco:puerto`). La captura del 6/11 no tenía RTSP de Movistar activo; sí confirma el formato `dir (orig) flecha` en NAT.
- ~~Nombres de interfaces e IPTV en 10.64.x.x~~: confirmado (`vlan0.2`, 10.126.67.198/10; LAN `vtnet0`). Muestras en `tests/data/`.

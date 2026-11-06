# Arquitectura

```
deco (LAN) ──RTSP──▶ pf: divert-to 127.0.0.1:<port> ──▶ proxy asyncio (sin root)
                                                          │ getsockname() = destino original
                                                          ├─▶ servidor Movistar (reenvío intacto)
                                                          └─ SETUP/TEARDOWN ─▶ PinholeTable
                                                                              │
                                      ayudante root mínimo (pfctl, ancla) ◀───┘
```

- **Una sola regla pf** con `divert-to`; sin expandir CIDR.
- **Aperturas mínimas**: solo desde la IP del servidor, solo a ese deco y puerto, con caducidad por inactividad y cierre en TEARDOWN.
- **Separación de privilegios**: proxy como `_rtsphelper`; solo `pf_helper` toca `pfctl`, validando todo.
- **Detección de decos** (pendiente): comportamiento (IGMP a 239.x, RTSP a 172.26.0.0/16), DHCP (OUI, opción 60, hostname), sesiones de igmpproxy. Modos «pendiente de aprobar» (defecto, fijado por MAC+IP) y «automático» (interfaces elegidas).

## Estado

| Pieza | Estado |
|---|---|
| Parser RTSP (`rtsp.py`) | hecho + tests |
| Tabla de aperturas (`policy.py`) | hecho + tests |
| Render/validación pf (`pf_helper.py`) | hecho + tests; redes permitidas fijadas por el ayudante |
| Transporte proxy→ayudante (`helper_ipc.py`, `pf_helperd.py`) | hecho + tests; el ayudante arranca en simulación (`apply = no`) |
| Proxy (`proxy.py`) | funcional contra servidor simulado (test e2e); sin probar con pf real |
| Plugin MVC (modelo, API, vistas, configd) | esqueleto sin probar en OPNsense |
| Regla de desvío y ancla en OPNsense | pendiente; **riesgo de diseño**, ver abajo |
| Detección de decos, aprobación, widget | pendiente |
| Empaquetado `.pkg` / CI | pendiente |

## Riesgo de diseño: `divert-to` en OPNsense

Obtener el destino original con `getsockname()` solo funciona con `divert-to`, que es de OpenBSD.
En FreeBSD/OPNsense los proxies transparentes usan `rdr` y consultan `DIOCNATLOOK` en `/dev/pf` (root).
Hay que comprobar en el OPNsense real (con permiso) si `divert-to` funciona; si no, el destino original
lo resolvería el ayudante root (que ya existe) y se lo daría al proxy sin root.

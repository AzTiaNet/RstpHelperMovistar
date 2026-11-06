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
| Render/validación pf (`pf_helper.py`) | hecho + tests; falta transporte proxy→ayudante |
| Proxy (`proxy.py`) | funcional contra servidor simulado (test e2e); sin probar con pf real |
| Plugin MVC (modelo, API, vistas, configd) | esqueleto sin probar en OPNsense |
| Regla `divert-to` y ancla en OPNsense | pendiente (`plugins.inc`) |
| Detección de decos, aprobación, widget | pendiente |
| Empaquetado `.pkg` / CI | pendiente |

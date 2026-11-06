# RstpHelperMovistar

Plugin `os-rtsphelper` para OPNsense: proxy RTSP para Movistar IPTV (carta y grabaciones) con aperturas de firewall mínimas, caducidad y separación de privilegios. Sustituye a [JGeek00/opnsense-rtsp-helper](https://github.com/JGeek00/opnsense-rtsp-helper).

Ver [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) y [docs/firewall-rules.md](docs/firewall-rules.md).

## Desarrollo

```sh
python3 -m unittest discover -s tests -v     # tests
python3 tools/fake_rtsp_server.py            # servidor RTSP simulado
```

## Reglas de trabajo

- No tocar el OPNsense real sin permiso; desarrollar y probar con el servidor simulado.
- Para afinar la huella de los decos solo se lee (con permiso) MAC, modelo y datos DHCP.

## Estructura

- `src/` — árbol que se instala en OPNsense (MVC, configd, plantillas, rc.d, scripts Python).
- `tests/`, `tools/`, `docs/`, `.github/workflows/`.

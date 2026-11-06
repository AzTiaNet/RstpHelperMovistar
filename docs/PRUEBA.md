# Prueba manual en el OPNsense (sin instalar nada)

Se ejecuta a mano junto al plugin actual. **Ctrl+C y arrancar el viejo = todo como antes.**
No apliques todavía las reglas nuevas de IPTV: esta prueba asume las actuales.

## 0. Copiar el kit
Desde tu PC: `scp rtsphelper-prueba.tar.gz AzTiaSsh@router:/tmp/` y en el router:
```sh
cd /tmp && tar xzf rtsphelper-prueba.tar.gz && cd rtsphelper-prueba
sudo mkdir -p estado && sudo chown nobody estado
```

## 1. Parar el helper viejo (sin desinstalarlo)
*Lobby → Dashboard → Servicios* → **detener** `rtsphelper` (no desactivar en Settings: su
ancla `rtsphelper` sigue registrada en el firewall y la reutilizamos).
Comprueba que está vacía: `sudo pfctl -a rtsphelper -s nat` (no debe salir nada).

## 2. Ayudante en simulación (sesión SSH 1)
```sh
sudo env RTSPHELPER_STDERR=1 RTSPHELPER_CONF=/tmp/rtsphelper-prueba/prueba.conf \
  /usr/local/bin/python3 /tmp/rtsphelper-prueba/RtspHelper/pf_helperd.py
```
Debe decir `interfaz IPTV detectada: vlan0.2`, `redes de decos: 10.0.5.0/24` y mostrar las
reglas que cargaría (una `no rdr` con tus redes, la `rdr ... port 554 -> 127.0.0.1 port 8554` y un `pass`).
**No carga nada.** Pégame esa salida antes de seguir.

## 3. Cargar de verdad
Ctrl+C en la sesión 1, pon `apply = yes` en `prueba.conf` y vuelve a lanzar el comando del paso 2.
Comprueba: `sudo pfctl -a rtsphelper -s nat` → debe salir la `rdr ... port 554 -> 127.0.0.1 port 8554`.

## 4. Proxy sin root (sesión SSH 2)
```sh
sudo -u nobody env RTSPHELPER_STDERR=1 RTSPHELPER_CONF=/tmp/rtsphelper-prueba/prueba.conf \
  /usr/local/bin/python3 /tmp/rtsphelper-prueba/RtspHelper/rtsphelperd.py
```

## 5. Probar en el deco
Carta, una grabación, pausar/rebobinar el directo. En las sesiones deben salir líneas
`apertura PinholeKey(...)` y `ancla rtsphelper: N aperturas`. Comprobar: `sudo pfctl -a rtsphelper -s nat`.

## 6. Volver atrás (siempre)
Ctrl+C en ambas sesiones y:
```sh
sudo pfctl -a rtsphelper -F all
```
Luego **arranca** otra vez el `rtsphelper` viejo en Servicios.

# Reglas de IPTV acordadas (pendientes de aplicar)

Interfaz IPTV (`opt1`, 10.64.0.0/10), con igmpproxy (upstream IPTV, downstream LAN).

1. Pass · IGMP · any → 224.0.0.0/4 · allow options
2. Pass · UDP · any → 239.0.0.0/8 · allow options
3. Block · any · con log (opcional)

Desactivar (no borrar) las antiguas «UDP any→any», «IGMP any» y «red IPTV→any».
La lista de redes de igmpproxy se queda como está.

Probar tras aplicar: canales, zapping, carta, grabaciones y la otra casa (túnel).
**No se aplican sin permiso explícito.**

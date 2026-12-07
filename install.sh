#!/bin/sh
#
# Instala el plugin os-rtsphelper en OPNsense añadiendo su repositorio de
# paquetes. Después el plugin aparece en Sistema > Firmware > Plugins y se
# actualiza junto con el resto del sistema (Sistema > Firmware > Actualizaciones).
#
#   fetch -o - https://aztianet.github.io/RstpHelperMovistar/install.sh | sh
#
# Para añadir solo el repositorio e instalar después desde la interfaz web
# (Sistema > Firmware > Plugins):
#
#   fetch -o - https://aztianet.github.io/RstpHelperMovistar/install.sh | sh -s -- --solo-repo
#
set -eu

SOLO_REPO=no
[ "${1:-}" = "--solo-repo" ] && SOLO_REPO=yes

REPO_URL="${RTSPHELPER_REPO_URL:-https://aztianet.github.io/RstpHelperMovistar}"
CONF=/usr/local/etc/pkg/repos/rtsphelper.conf
KEY=/usr/local/etc/pkg/keys/rtsphelper.pub

if [ "$(id -u)" != "0" ]; then
	echo "Ejecuta este script como root." >&2
	exit 1
fi
if [ ! -f /usr/local/opnsense/version/core ]; then
	echo "Este script es para OPNsense." >&2
	exit 1
fi

mkdir -p /usr/local/etc/pkg/repos /usr/local/etc/pkg/keys

if fetch -q -o "${KEY}.new" "${REPO_URL}/rtsphelper.pub" 2>/dev/null && grep -q "BEGIN PUBLIC KEY" "${KEY}.new"; then
	mv "${KEY}.new" "${KEY}"
	SIG="signature_type: \"pubkey\",
  pubkey: \"${KEY}\","
	echo "Repositorio firmado: se usará la clave ${KEY}"
else
	rm -f "${KEY}.new"
	SIG="signature_type: \"none\","
	echo "Aviso: el repositorio no publica clave de firma; se instalará sin verificar firma."
fi

cat > "${CONF}" <<EOT
RTSPHelper: {
  url: "${REPO_URL}/repo",
  ${SIG}
  mirror_type: "none",
  priority: 5,
  enabled: yes
}
EOT

echo "Repositorio añadido en ${CONF}"
pkg update -f -r RTSPHelper

if [ "${SOLO_REPO}" = "yes" ]; then
	echo
	echo "Ahora en la interfaz web: Sistema > Firmware > Plugins, busca os-rtsphelper y pulsa +."
	exit 0
fi
pkg install -y -r RTSPHelper os-rtsphelper

echo
echo "Listo. Abre Servicios > RTSP Helper en la interfaz web."
echo "Las actualizaciones llegarán por Sistema > Firmware > Actualizaciones."

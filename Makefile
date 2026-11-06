PLUGIN_NAME=		rtsphelper
PLUGIN_VERSION=		0.1.0
PLUGIN_COMMENT=		RTSP Helper para Movistar IPTV (carta y grabaciones)
PLUGIN_MAINTAINER=	aztia@localhost
PLUGIN_DEPENDS=		python3
PLUGIN_WWW=		https://github.com/AzTiaNet/RstpHelperMovistar

# Uso: copiar este directorio a plugins/net/rtsphelper dentro del árbol
# opnsense/plugins (o usar tools/build-pkg.sh para el empaquetado en CI).
.include "../../Mk/plugins.mk"

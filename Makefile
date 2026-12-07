PLUGIN_NAME=		rtsphelper
PLUGIN_VERSION=		1.0.0
PLUGIN_REVISION=	0
PLUGIN_COMMENT=		Proxy RTSP que abre los puertos RTP necesarios (IPTV Movistar y otros)
PLUGIN_MAINTAINER=	AzTiaNet
PLUGIN_WWW=		https://github.com/AzTiaNet/RstpHelperMovistar
PLUGIN_NO_ABI=		yes

# Compatible con el árbol opnsense/plugins (copiar a net/rtsphelper).
# Para el repositorio propio se usa scripts/build-pkg.sh (ver README).
.include "../../Mk/plugins.mk"

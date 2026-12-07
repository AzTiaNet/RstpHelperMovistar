# --- os-rtsphelper: post-install ---
# Restos del plugin antiguo instalado con install.sh (JGeek00/QuentinC)
pkill -f '/usr/local/opnsense/scripts/net/rtsphelper/rtsphelper.py' > /dev/null 2>&1
rm -f /usr/local/www/services_rtsphelper.php /usr/local/www/status_rtsphelper.php
rm -rf /usr/local/opnsense/scripts/net/rtsphelper
rm -f /var/etc/rtsphelper.conf /tmp/rtsphelper.rules
mkdir -p /usr/local/etc/rtsphelper
# Cachés de menú y ACL de la interfaz web
rm -f /tmp/opnsense_menu_cache.xml /tmp/opnsense_acl_cache.json
if [ -f /usr/local/etc/rc.d/configd ]; then /usr/local/etc/rc.d/configd restart; fi
# Registrar el plugin en la configuración (si no, Firmware > Plugins lo marca «misconfigured»)
if [ -x /usr/local/opnsense/scripts/firmware/register.php ]; then /usr/local/opnsense/scripts/firmware/register.php install os-rtsphelper; fi
if [ -f /usr/local/opnsense/mvc/script/run_migrations.php ]; then /usr/local/opnsense/mvc/script/run_migrations.php OPNsense/RTSPHelper; fi
if [ -f /usr/local/etc/rc.configure_plugins ]; then echo "Reloading plugin configuration"; /usr/local/etc/rc.configure_plugins POST_INSTALL; fi
if [ -f /usr/local/sbin/configctl ]; then
	echo -n "Reloading template OPNsense/RTSPHelper: "
	/usr/local/sbin/configctl template reload OPNsense/RTSPHelper
	# registra el log propio (Servicios > RTSP Helper > Registro)
	/usr/local/sbin/configctl syslog restart > /dev/null
	/usr/local/sbin/configctl filter reload skip_alias > /dev/null
	/usr/local/sbin/configctl rtsphelper restart > /dev/null
fi

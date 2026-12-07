# --- os-rtsphelper: post-deinstall ---
rm -f /etc/rc.conf.d/rtsphelper /var/run/rtsphelper.json
rm -f /tmp/opnsense_menu_cache.xml /tmp/opnsense_acl_cache.json
if [ -x /usr/local/opnsense/scripts/firmware/register.php ]; then /usr/local/opnsense/scripts/firmware/register.php remove os-rtsphelper; fi
if [ -f /usr/local/etc/rc.d/configd ]; then /usr/local/etc/rc.d/configd restart; fi
if [ -f /usr/local/etc/rc.configure_plugins ]; then /usr/local/etc/rc.configure_plugins POST_DEINSTALL; fi
if [ -f /usr/local/sbin/configctl ]; then
	/usr/local/sbin/configctl filter reload skip_alias > /dev/null
	/usr/local/sbin/configctl syslog restart > /dev/null
fi

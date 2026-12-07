# --- os-rtsphelper: pre-deinstall ---
if [ -x /usr/local/etc/rc.d/rtsphelper ]; then /usr/local/etc/rc.d/rtsphelper onestop; fi
/usr/local/bin/python3 /usr/local/opnsense/scripts/OPNsense/RTSPHelper/rtsphelper.py --flush > /dev/null 2>&1
/sbin/pfctl -a rtsphelper -F rules > /dev/null 2>&1
/sbin/pfctl -a rtsphelper -F nat > /dev/null 2>&1

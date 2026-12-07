{% if helpers.exists('OPNsense.RTSPHelper.general.enabled') and OPNsense.RTSPHelper.general.enabled == '1' %}
rtsphelper_enable="YES"
{% else %}
rtsphelper_enable="NO"
{% endif %}

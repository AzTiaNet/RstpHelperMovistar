{% if helpers.exists('OPNsense.RtspHelper.general.enabled') and OPNsense.RtspHelper.general.enabled|default("0") == "1" %}
rtsphelper_enable="YES"
rtsphelperpf_enable="YES"
{% else %}
rtsphelper_enable="NO"
rtsphelperpf_enable="NO"
{% endif %}

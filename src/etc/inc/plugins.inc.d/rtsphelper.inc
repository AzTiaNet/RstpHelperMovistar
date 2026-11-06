<?php

/**
 * Registro del servicio en OPNsense (estado, arranque, reconfiguración).
 */
function rtsphelper_services()
{
    $services = array();

    $mdl = new \OPNsense\RtspHelper\RtspHelper();
    if ((string)$mdl->general->enabled == '1') {
        $services[] = array(
            'description' => gettext('RTSP Helper Movistar'),
            'configd' => array(
                'restart' => array('rtsphelper restart'),
                'start' => array('rtsphelper start'),
                'stop' => array('rtsphelper stop'),
            ),
            'pidfile' => '/var/run/rtsphelper.pid',
            'name' => 'rtsphelper',
        );
    }

    return $services;
}

/**
 * Registra el ancla "rtsphelper" para reglas rdr y de filtrado. El ayudante
 * carga en ella la interceptación de TCP/554 y las aperturas (igual que el
 * plugin original, probado en OPNsense 26.x).
 */
function rtsphelper_firewall($fw)
{
    $mdl = new \OPNsense\RtspHelper\RtspHelper();
    if ((string)$mdl->general->enabled != '1') {
        return;
    }
    $fw->registerAnchor('rtsphelper', 'rdr');
    $fw->registerAnchor('rtsphelper', 'fw');
}

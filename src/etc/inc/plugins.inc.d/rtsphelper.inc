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

/*
 * PENDIENTE (verificar contra la API de firewall de OPNsense 26.7):
 *   - registrar la regla pf única con `divert-to 127.0.0.1 port <port>` para
 *     TCP/554 (y el puerto RTSP de Movistar) desde las interfaces de decos;
 *   - registrar el ancla "rtsphelper" donde cargará el ayudante las aperturas.
 */

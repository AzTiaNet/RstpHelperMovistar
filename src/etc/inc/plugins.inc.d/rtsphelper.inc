<?php

/*
 * Copyright (C) 2026 AzTiaNet
 * All rights reserved. BSD 2-Clause, ver LICENSE.
 */

function rtsphelper_enabled()
{
    $model = new \OPNsense\RTSPHelper\RTSPHelper();
    return (string)$model->general->enabled == '1';
}

function rtsphelper_services()
{
    $services = [];

    if (!rtsphelper_enabled()) {
        return $services;
    }

    $services[] = [
        'description' => gettext('RTSP Helper'),
        'configd' => [
            'restart' => ['rtsphelper restart'],
            'start' => ['rtsphelper start'],
            'stop' => ['rtsphelper stop'],
        ],
        'pidfile' => '/var/run/rtsphelper.pid',
        'name' => 'rtsphelper',
    ];

    return $services;
}

/**
 * Engancha el ancla "rtsphelper" en las reglas de pf. El filtrado se coloca
 * al principio (head) para que reglas como "bloquear redes privadas" de la
 * interfaz IPTV no descarten el vídeo antes de llegar a nuestras aperturas.
 */
function rtsphelper_firewall($fw)
{
    if (!rtsphelper_enabled()) {
        return;
    }

    $fw->registerAnchor('rtsphelper', 'rdr');
    $fw->registerAnchor('rtsphelper', 'fw', 0, 'head');
}

function rtsphelper_syslog()
{
    return ['rtsphelper' => ['facility' => ['rtsphelper']]];
}

<?php

/*
 * Copyright (C) 2026 AzTiaNet
 * All rights reserved.
 *
 * Redistribution and use in source and binary forms, with or without
 * modification, are permitted provided that the following conditions are met:
 *
 * 1. Redistributions of source code must retain the above copyright notice,
 *    this list of conditions and the following disclaimer.
 *
 * 2. Redistributions in binary form must reproduce the above copyright
 *    notice, this list of conditions and the following disclaimer in the
 *    documentation and/or other materials provided with the distribution.
 *
 * THIS SOFTWARE IS PROVIDED ``AS IS'' AND ANY EXPRESS OR IMPLIED WARRANTIES,
 * INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY
 * AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE
 * AUTHOR BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY,
 * OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
 * SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
 * INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
 * CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
 * ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
 * POSSIBILITY OF SUCH DAMAGE.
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
 * Hook the "rtsphelper" anchor into the pf ruleset. Filter rules are placed
 * at the head so rules such as "block private networks" on the IPTV
 * interface do not drop the video before it reaches our pinholes.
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

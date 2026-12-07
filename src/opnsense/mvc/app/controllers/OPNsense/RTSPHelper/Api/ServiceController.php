<?php

/*
 * Copyright (C) 2026 AzTiaNet
 * All rights reserved. BSD 2-Clause, ver LICENSE.
 */

namespace OPNsense\RTSPHelper\Api;

use OPNsense\Base\ApiMutableServiceControllerBase;
use OPNsense\Core\Backend;

class ServiceController extends ApiMutableServiceControllerBase
{
    protected static $internalServiceClass = '\OPNsense\RTSPHelper\RTSPHelper';
    protected static $internalServiceTemplate = 'OPNsense/RTSPHelper';
    protected static $internalServiceEnabled = 'general.enabled';
    protected static $internalServiceName = 'rtsphelper';

    /**
     * recarga el cortafuegos para enganchar/desenganchar las anclas de pf
     */
    protected function invokeFirewallReload()
    {
        return true;
    }

    /**
     * sesiones RTSP activas y puertos abiertos
     */
    public function sessionsAction()
    {
        $response = (new Backend())->configdRun('rtsphelper sessions');
        $data = json_decode((string)$response, true);
        return is_array($data) ? $data : ['sessions' => []];
    }
}

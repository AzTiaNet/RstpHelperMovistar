<?php

namespace OPNsense\RtspHelper\Api;

use OPNsense\Base\ApiControllerBase;
use OPNsense\Core\Backend;

class StatusController extends ApiControllerBase
{
    // Sesiones activas (apertura, deco, caducidad); también alimenta el widget.
    public function sessionsAction()
    {
        $raw = trim((new Backend())->configdRun('rtsphelper sessions'));
        $data = json_decode($raw, true);
        return ['sessions' => is_array($data) ? $data : []];
    }
}

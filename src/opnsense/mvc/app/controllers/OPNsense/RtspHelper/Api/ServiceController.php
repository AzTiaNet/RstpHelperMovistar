<?php

namespace OPNsense\RtspHelper\Api;

use OPNsense\Base\ApiMutableServiceControllerBase;

class ServiceController extends ApiMutableServiceControllerBase
{
    protected static $internalServiceClass = '\OPNsense\RtspHelper\RtspHelper';
    protected static $internalServiceTemplate = 'OPNsense/RtspHelper';
    protected static $internalServiceEnabled = 'general.enabled';
    protected static $internalServiceName = 'rtsphelper';
}

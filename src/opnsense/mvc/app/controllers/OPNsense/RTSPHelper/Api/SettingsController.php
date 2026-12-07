<?php

/*
 * Copyright (C) 2026 AzTiaNet
 * All rights reserved. BSD 2-Clause, ver LICENSE.
 */

namespace OPNsense\RTSPHelper\Api;

use OPNsense\Base\ApiMutableModelControllerBase;

class SettingsController extends ApiMutableModelControllerBase
{
    protected static $internalModelName = 'rtsphelper';
    protected static $internalModelClass = '\OPNsense\RTSPHelper\RTSPHelper';

    public function searchHostAction()
    {
        return $this->searchBase('hosts.host', null, 'network');
    }

    public function getHostAction($uuid = null)
    {
        return $this->getBase('host', 'hosts.host', $uuid);
    }

    public function addHostAction()
    {
        return $this->addBase('host', 'hosts.host');
    }

    public function setHostAction($uuid)
    {
        return $this->setBase('host', 'hosts.host', $uuid);
    }

    public function delHostAction($uuid)
    {
        return $this->delBase('hosts.host', $uuid);
    }

    public function toggleHostAction($uuid, $enabled = null)
    {
        return $this->toggleBase('hosts.host', $uuid, $enabled);
    }

    public function searchPermissionAction()
    {
        return $this->searchBase('permissions.permission', null, 'network');
    }

    public function getPermissionAction($uuid = null)
    {
        return $this->getBase('permission', 'permissions.permission', $uuid);
    }

    public function addPermissionAction()
    {
        return $this->addBase('permission', 'permissions.permission');
    }

    public function setPermissionAction($uuid)
    {
        return $this->setBase('permission', 'permissions.permission', $uuid);
    }

    public function delPermissionAction($uuid)
    {
        return $this->delBase('permissions.permission', $uuid);
    }

    public function togglePermissionAction($uuid, $enabled = null)
    {
        return $this->toggleBase('permissions.permission', $uuid, $enabled);
    }
}

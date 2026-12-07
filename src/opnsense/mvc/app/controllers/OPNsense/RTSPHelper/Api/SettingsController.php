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

namespace OPNsense\RTSPHelper\Api;

use OPNsense\Base\ApiMutableModelControllerBase;
use OPNsense\RTSPHelper\Translator;

class SettingsController extends ApiMutableModelControllerBase
{
    protected static $internalModelName = 'rtsphelper';
    protected static $internalModelClass = '\OPNsense\RTSPHelper\RTSPHelper';

    /**
     * option labels and validation messages come from gettext(): use the
     * plugin catalogue for these API calls
     */
    public function beforeExecuteRoute($dispatcher)
    {
        $result = parent::beforeExecuteRoute($dispatcher);
        Translator::useDomain();
        return $result;
    }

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

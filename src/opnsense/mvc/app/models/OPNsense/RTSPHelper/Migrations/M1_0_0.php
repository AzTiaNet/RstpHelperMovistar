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

namespace OPNsense\RTSPHelper\Migrations;

use OPNsense\Base\BaseModelMigration;
use OPNsense\Core\Config;

/**
 * Import the settings of the legacy plugin (JGeek00/opnsense-rtsp-helper),
 * stored in installedpackages/rtsphelper/config, or create the default
 * Movistar servers when there is nothing to import.
 */
class M1_0_0 extends BaseModelMigration
{
    private $legacyFound = false;

    public function run($model)
    {
        parent::run($model);

        $cfg = Config::getInstance()->object();
        $legacy = null;
        if (isset($cfg->installedpackages->rtsphelper->config)) {
            $legacy = $cfg->installedpackages->rtsphelper->config;
            if (isset($legacy[0])) {
                $legacy = $legacy[0];
            }
        }

        if ($legacy !== null) {
            $this->legacyFound = true;
            $enable = trim((string)$legacy->enable);
            $model->general->enabled = ($enable !== '' && $enable !== '0' && $enable !== 'false') ? '1' : '0';
            if (!empty((string)$legacy->ext_iface)) {
                $model->general->interface = (string)$legacy->ext_iface;
            }
            for ($i = 1; $i <= 253; $i++) {
                $key = "forward{$i}";
                $value = trim((string)$legacy->$key);
                if ($value === '' || strpos($value, ':') === false) {
                    continue;
                }
                list($net, $port) = explode(':', $value, 2);
                $node = $model->hosts->host->Add();
                $node->network = $net;
                $node->port = $port !== '' ? $port : '554';
                $node->description = 'Imported from the previous plugin';
            }
            for ($i = 1; $i <= 3; $i++) {
                $key = "permuser{$i}";
                $value = preg_split('/\s+/', trim((string)$legacy->$key));
                if (empty($value[0])) {
                    continue;
                }
                $node = $model->permissions->permission->Add();
                $node->network = $value[0];
                $node->ports = !empty($value[1]) ? $value[1] : '1024-65535';
                $node->description = 'Imported from the previous plugin';
            }
        }

        if (count(iterator_to_array($model->hosts->host->iterateItems())) == 0) {
            foreach (['172.26.85.0/24', '172.26.86.0/23'] as $net) {
                $node = $model->hosts->host->Add();
                $node->network = $net;
                $node->port = '554';
                $node->description = 'Movistar IPTV';
            }
        }
    }

    public function post($model)
    {
        if ($this->legacyFound) {
            $cfg = Config::getInstance()->object();
            unset($cfg->installedpackages->rtsphelper);
            Config::getInstance()->save();
        }
    }
}

<?php

/*
 * Copyright (C) 2026 AzTiaNet
 * All rights reserved. BSD 2-Clause, ver LICENSE.
 */

namespace OPNsense\RTSPHelper\Migrations;

use OPNsense\Base\BaseModelMigration;
use OPNsense\Core\Config;

/**
 * Importa la configuración del plugin antiguo (JGeek00/opnsense-rtsp-helper),
 * guardada en installedpackages/rtsphelper/config, o crea los servidores de
 * Movistar por defecto si no había nada.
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
                $node->description = 'Importado del plugin anterior';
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
                $node->description = 'Importado del plugin anterior';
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

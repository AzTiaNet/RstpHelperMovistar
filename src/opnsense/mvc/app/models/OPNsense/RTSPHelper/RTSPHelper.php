<?php

/*
 * Copyright (C) 2026 AzTiaNet
 * All rights reserved. BSD 2-Clause, ver LICENSE.
 */

namespace OPNsense\RTSPHelper;

use OPNsense\Base\BaseModel;
use OPNsense\Base\Messages\Message;

class RTSPHelper extends BaseModel
{
    /**
     * número de direcciones que se escucharán para una red
     */
    public static function hostCount($network)
    {
        $parts = explode('/', trim((string)$network));
        $bits = isset($parts[1]) ? (int)$parts[1] : 32;
        if ($bits >= 31) {
            return $bits == 32 ? 1 : 2;
        }
        return (1 << (32 - $bits)) - 2;
    }

    public function performValidation($validateFullModel = false)
    {
        $messages = parent::performValidation($validateFullModel);

        foreach ($this->permissions->permission->iterateItems() as $perm) {
            if (!$validateFullModel && !$perm->ports->isFieldChanged()) {
                continue;
            }
            $range = explode('-', (string)$perm->ports);
            foreach ($range as $port) {
                if ((int)$port < 1 || (int)$port > 65535) {
                    $messages->appendMessage(new Message(
                        gettext('Los puertos deben estar entre 1 y 65535.'),
                        $perm->ports->__reference
                    ));
                    break;
                }
            }
        }

        $total = 0;
        foreach ($this->hosts->host->iterateItems() as $host) {
            if ((string)$host->enabled == '1') {
                $total += self::hostCount((string)$host->network);
            }
        }
        if ($total > (int)(string)$this->general->max_hosts) {
            foreach ($this->hosts->host->iterateItems() as $host) {
                if ($host->network->isFieldChanged() || $host->enabled->isFieldChanged()) {
                    $messages->appendMessage(new Message(
                        sprintf(
                            gettext('Las redes activas suman %d direcciones y el máximo es %d. Usa redes más pequeñas o sube el máximo en Ajustes.'),
                            $total,
                            (int)(string)$this->general->max_hosts
                        ),
                        $host->network->__reference
                    ));
                }
            }
        }

        return $messages;
    }
}

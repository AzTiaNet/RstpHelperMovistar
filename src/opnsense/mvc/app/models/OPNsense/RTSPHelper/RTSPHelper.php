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

namespace OPNsense\RTSPHelper;

use OPNsense\Base\BaseModel;
use OPNsense\Base\Messages\Message;

class RTSPHelper extends BaseModel
{
    /**
     * number of addresses that will be listened on for a network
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
                        gettext('Ports must be between 1 and 65535.'),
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
                            gettext('The enabled networks add up to %d addresses and the maximum is %d. Use smaller networks or raise the maximum in Settings.'),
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

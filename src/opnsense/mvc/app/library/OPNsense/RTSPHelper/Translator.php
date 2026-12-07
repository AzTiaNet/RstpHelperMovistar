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

/**
 * Translations shipped with the plugin (gettext domain "os-rtsphelper").
 *
 * OPNsense translates its GUI from a single gettext domain ("OPNsense")
 * provided by the opnsense/lang package, which a third-party plugin cannot
 * extend. Until the strings are part of opnsense/lang, the plugin ships its
 * own catalogue and looks strings up there first, falling back to the core
 * catalogue. When the plugin is accepted upstream this class can go away
 * (see docs/UPSTREAM.md).
 */
class Translator
{
    const DOMAIN = 'os-rtsphelper';
    const LOCALEDIR = '/usr/local/share/locale';

    private static $bound = false;

    /** @var object|null core view translator */
    private $core;

    public static function bind()
    {
        if (!self::$bound && function_exists('bindtextdomain')) {
            bindtextdomain(self::DOMAIN, self::LOCALEDIR);
            bind_textdomain_codeset(self::DOMAIN, 'UTF-8');
            self::$bound = true;
        }
    }

    /**
     * make gettext() use the plugin catalogue for the rest of the request
     */
    public static function useDomain()
    {
        self::bind();
        if (function_exists('textdomain')) {
            textdomain(self::DOMAIN);
        }
    }

    /**
     * back to the core catalogue
     */
    public static function restoreDomain()
    {
        if (function_exists('textdomain')) {
            textdomain('OPNsense');
        }
    }

    /**
     * translate a single string: plugin catalogue first, then core
     */
    public static function text($msgid)
    {
        self::bind();
        $msg = function_exists('dgettext') ? dgettext(self::DOMAIN, $msgid) : $msgid;
        return $msg !== $msgid ? $msg : gettext($msgid);
    }

    /**
     * @param object|null $core translator normally assigned to the view as "lang"
     */
    public function __construct($core = null)
    {
        self::bind();
        $this->core = $core;
    }

    /**
     * volt: {{ lang._('...') }}
     */
    public function _($translateKey, array $placeholders = [])
    {
        $msg = function_exists('dgettext') ? dgettext(self::DOMAIN, $translateKey) : $translateKey;
        if ($msg === $translateKey && $this->core !== null) {
            return $this->core->_($translateKey, $placeholders);
        }
        foreach ($placeholders as $key => $value) {
            $msg = str_replace('%' . $key . '%', $value, $msg);
        }
        return function_exists('view_html_safe') ? view_html_safe($msg) : htmlspecialchars($msg, ENT_QUOTES);
    }

    public function __call($name, $arguments)
    {
        return $this->core->$name(...$arguments);
    }
}

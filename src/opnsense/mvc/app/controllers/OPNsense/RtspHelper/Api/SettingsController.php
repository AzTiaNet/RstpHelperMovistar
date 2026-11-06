<?php

namespace OPNsense\RtspHelper\Api;

use OPNsense\Base\ApiMutableModelControllerBase;

class SettingsController extends ApiMutableModelControllerBase
{
    protected static $internalModelName = 'rtsphelper';
    protected static $internalModelClass = 'OPNsense\RtspHelper\RtspHelper';

    // Decos detectados / aprobados (CRUD sobre decos.deco)
    public function searchDecoAction()
    {
        return $this->searchBase('decos.deco', ['enabled', 'description', 'mac', 'ip', 'approved']);
    }

    public function getDecoAction($uuid = null)
    {
        return $this->getBase('deco', 'decos.deco', $uuid);
    }

    public function setDecoAction($uuid)
    {
        return $this->setBase('deco', 'decos.deco', $uuid);
    }

    public function delDecoAction($uuid)
    {
        return $this->delBase('decos.deco', $uuid);
    }

    // TODO: approveDecoAction ("aprobar con un clic": fija el deco por MAC e IP).
}

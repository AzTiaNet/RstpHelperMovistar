<?php

namespace OPNsense\RtspHelper;

class IndexController extends \OPNsense\Base\IndexController
{
    public function indexAction()
    {
        $this->view->generalForm = $this->getForm('general');
        $this->view->pick('OPNsense/RtspHelper/general');
    }

    public function statusAction()
    {
        $this->view->pick('OPNsense/RtspHelper/status');
    }
}

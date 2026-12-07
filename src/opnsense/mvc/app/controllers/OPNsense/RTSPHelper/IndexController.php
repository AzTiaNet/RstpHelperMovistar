<?php

/*
 * Copyright (C) 2026 AzTiaNet
 * All rights reserved. BSD 2-Clause, ver LICENSE.
 */

namespace OPNsense\RTSPHelper;

class IndexController extends \OPNsense\Base\IndexController
{
    public function indexAction()
    {
        $this->view->generalForm = $this->getForm('general');
        $this->view->formDialogHost = $this->getForm('dialogHost');
        $this->view->formGridHost = $this->getFormGrid('dialogHost');
        $this->view->formDialogPermission = $this->getForm('dialogPermission');
        $this->view->formGridPermission = $this->getFormGrid('dialogPermission');
        $this->view->pick('OPNsense/RTSPHelper/index');
    }
}

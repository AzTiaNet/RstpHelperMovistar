{#
 # Copyright (C) 2026 AzTiaNet
 # All rights reserved. BSD 2-Clause, ver LICENSE.
 #}

<script>
    $(document).ready(function () {
        mapDataToFormUI({'frm_general': '/api/rtsphelper/settings/get'}).done(function () {
            $('.selectpicker').selectpicker('refresh');
        });

        $("#{{ formGridHost['table_id'] }}").UIBootgrid({
            search: '/api/rtsphelper/settings/search_host',
            get: '/api/rtsphelper/settings/get_host/',
            set: '/api/rtsphelper/settings/set_host/',
            add: '/api/rtsphelper/settings/add_host/',
            del: '/api/rtsphelper/settings/del_host/',
            toggle: '/api/rtsphelper/settings/toggle_host/'
        });

        $("#{{ formGridPermission['table_id'] }}").UIBootgrid({
            search: '/api/rtsphelper/settings/search_permission',
            get: '/api/rtsphelper/settings/get_permission/',
            set: '/api/rtsphelper/settings/set_permission/',
            add: '/api/rtsphelper/settings/add_permission/',
            del: '/api/rtsphelper/settings/del_permission/',
            toggle: '/api/rtsphelper/settings/toggle_permission/'
        });

        $("#reconfigureAct").SimpleActionButton({
            onPreAction: function () {
                const dfObj = new $.Deferred();
                saveFormToEndpoint('/api/rtsphelper/settings/set', 'frm_general',
                    function () { dfObj.resolve(); }, true, function () { dfObj.reject(); });
                return dfObj;
            }
        });

        updateServiceControlUI('rtsphelper');

        function loadSessions() {
            ajaxGet('/api/rtsphelper/service/sessions', {}, function (data) {
                const body = $('#sessions_body');
                body.empty();
                const sessions = (data && data.sessions) ? data.sessions : [];
                if (sessions.length === 0) {
                    body.append($('<tr>').append($('<td colspan="4">').text("{{ lang._('No hay sesiones activas.') }}")));
                    return;
                }
                sessions.forEach(function (s) {
                    const since = new Date(s.since * 1000).toLocaleString();
                    body.append($('<tr>')
                        .append($('<td>').text(s.client))
                        .append($('<td>').text(s.server))
                        .append($('<td>').text((s.ports || []).join(', ')))
                        .append($('<td>').text(since)));
                });
            });
        }

        let sessionTimer = null;
        $('a[data-toggle="tab"]').on('shown.bs.tab', function (e) {
            clearInterval(sessionTimer);
            if (e.target.id === 'tab_sessions_link') {
                loadSessions();
                sessionTimer = setInterval(loadSessions, 5000);
            }
        });
    });
</script>

<ul class="nav nav-tabs" data-tabs="tabs" id="maintabs">
    <li class="active"><a data-toggle="tab" href="#tab_general">{{ lang._('Ajustes') }}</a></li>
    <li><a data-toggle="tab" href="#tab_hosts">{{ lang._('Servidores RTSP') }}</a></li>
    <li><a data-toggle="tab" href="#tab_permissions">{{ lang._('Clientes permitidos') }}</a></li>
    <li><a data-toggle="tab" id="tab_sessions_link" href="#tab_sessions">{{ lang._('Sesiones activas') }}</a></li>
</ul>
<div class="tab-content content-box">
    <div id="tab_general" class="tab-pane fade in active">
        {{ partial("layout_partials/base_form", ['fields': generalForm, 'id': 'frm_general']) }}
    </div>
    <div id="tab_hosts" class="tab-pane fade in">
        <div class="alert alert-info" role="alert" style="margin: 10px;">
            {{ lang._('Sólo se interceptan las conexiones RTSP a estas direcciones. Cada dirección usa una escucha local: evita redes mayores de /20.') }}
        </div>
        {{ partial('layout_partials/base_bootgrid_table', formGridHost) }}
    </div>
    <div id="tab_permissions" class="tab-pane fade in">
        <div class="alert alert-info" role="alert" style="margin: 10px;">
            {{ lang._('Si la lista está vacía se permite cualquier cliente con IP privada y puertos 1024-65535.') }}
        </div>
        {{ partial('layout_partials/base_bootgrid_table', formGridPermission) }}
    </div>
    <div id="tab_sessions" class="tab-pane fade in">
        <table class="table table-striped table-condensed">
            <thead>
                <tr>
                    <th>{{ lang._('Cliente') }}</th>
                    <th>{{ lang._('Servidor') }}</th>
                    <th>{{ lang._('Puertos UDP abiertos') }}</th>
                    <th>{{ lang._('Desde') }}</th>
                </tr>
            </thead>
            <tbody id="sessions_body"></tbody>
        </table>
    </div>
</div>

{{ partial('layout_partials/base_apply_button', {'data_endpoint': '/api/rtsphelper/service/reconfigure', 'data_service_widget': 'rtsphelper'}) }}
{{ partial('layout_partials/base_dialog', ['fields': formDialogHost, 'id': formGridHost['edit_dialog_id'], 'label': lang._('Editar servidor RTSP')]) }}
{{ partial('layout_partials/base_dialog', ['fields': formDialogPermission, 'id': formGridPermission['edit_dialog_id'], 'label': lang._('Editar cliente permitido')]) }}

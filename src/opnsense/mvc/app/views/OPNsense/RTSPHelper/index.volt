{#
 # Copyright (C) 2026 AzTiaNet
 # All rights reserved.
 #
 # Redistribution and use in source and binary forms, with or without
 # modification, are permitted provided that the following conditions are met:
 #
 # 1. Redistributions of source code must retain the above copyright notice,
 #    this list of conditions and the following disclaimer.
 #
 # 2. Redistributions in binary form must reproduce the above copyright
 #    notice, this list of conditions and the following disclaimer in the
 #    documentation and/or other materials provided with the distribution.
 #
 # THIS SOFTWARE IS PROVIDED ``AS IS'' AND ANY EXPRESS OR IMPLIED WARRANTIES,
 # INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY
 # AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE
 # AUTHOR BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY,
 # OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
 # SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
 # INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
 # CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
 # ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
 # POSSIBILITY OF SUCH DAMAGE.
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
                    body.append($('<tr>').append($('<td colspan="4">').text("{{ lang._('No active sessions.') }}")));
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
    <li class="active"><a data-toggle="tab" href="#tab_general">{{ lang._('Settings') }}</a></li>
    <li><a data-toggle="tab" href="#tab_hosts">{{ lang._('RTSP servers') }}</a></li>
    <li><a data-toggle="tab" href="#tab_permissions">{{ lang._('Allowed clients') }}</a></li>
    <li><a data-toggle="tab" id="tab_sessions_link" href="#tab_sessions">{{ lang._('Active sessions') }}</a></li>
</ul>
<div class="tab-content content-box">
    <div id="tab_general" class="tab-pane fade in active">
        {{ partial("layout_partials/base_form", ['fields': generalForm, 'id': 'frm_general']) }}
    </div>
    <div id="tab_hosts" class="tab-pane fade in">
        <div class="alert alert-info" role="alert" style="margin: 10px;">
            {{ lang._('Only RTSP connections to these addresses are intercepted. Each address uses a local listener: avoid networks larger than /20.') }}
        </div>
        {{ partial('layout_partials/base_bootgrid_table', formGridHost) }}
    </div>
    <div id="tab_permissions" class="tab-pane fade in">
        <div class="alert alert-info" role="alert" style="margin: 10px;">
            {{ lang._('If the list is empty, any client with a private IP address may use ports 1024-65535.') }}
        </div>
        {{ partial('layout_partials/base_bootgrid_table', formGridPermission) }}
    </div>
    <div id="tab_sessions" class="tab-pane fade in">
        <table class="table table-striped table-condensed">
            <thead>
                <tr>
                    <th>{{ lang._('Client') }}</th>
                    <th>{{ lang._('Server') }}</th>
                    <th>{{ lang._('Open UDP ports') }}</th>
                    <th>{{ lang._('Since') }}</th>
                </tr>
            </thead>
            <tbody id="sessions_body"></tbody>
        </table>
    </div>
</div>

{{ partial('layout_partials/base_apply_button', {'data_endpoint': '/api/rtsphelper/service/reconfigure', 'data_service_widget': 'rtsphelper'}) }}
{{ partial('layout_partials/base_dialog', ['fields': formDialogHost, 'id': formGridHost['edit_dialog_id'], 'label': lang._('Edit RTSP server')]) }}
{{ partial('layout_partials/base_dialog', ['fields': formDialogPermission, 'id': formGridPermission['edit_dialog_id'], 'label': lang._('Edit allowed client')]) }}

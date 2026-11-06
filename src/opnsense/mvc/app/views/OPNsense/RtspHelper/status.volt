<script>
    $(document).ready(function () {
        function refresh() {
            ajaxGet('/api/rtsphelper/status/sessions', {}, function (data) {
                const body = $('#sessions tbody').empty();
                (data.sessions || []).forEach(function (s) {
                    body.append($('<tr>')
                        .append($('<td>').text(s.server_ip))
                        .append($('<td>').text(s.deco_ip))
                        .append($('<td>').text(s.port))
                        .append($('<td>').text(s.remaining)));
                });
            });
        }
        refresh();
        setInterval(refresh, 5000);
    });
</script>

<div class="content-box">
    <table id="sessions" class="table table-condensed table-striped">
        <thead>
            <tr>
                <th>{{ lang._('Servidor') }}</th>
                <th>{{ lang._('Deco') }}</th>
                <th>{{ lang._('Puerto') }}</th>
                <th>{{ lang._('Caduca en (s)') }}</th>
            </tr>
        </thead>
        <tbody></tbody>
    </table>
</div>

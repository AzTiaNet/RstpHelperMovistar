<script>
    $(document).ready(function () {
        mapDataToFormUI({'frm_general': '/api/rtsphelper/settings/get'}).done(function () {
            formatTokenizersUI();
            $('.selectpicker').selectpicker('refresh');
        });
        $('#saveAct').click(function () {
            saveFormToEndpoint('/api/rtsphelper/settings/set', 'frm_general', function () {
                ajaxCall('/api/rtsphelper/service/reconfigure', {}, function () {});
            });
        });
    });
</script>

<div class="content-box">
    {{ partial('layout_partials/base_form', ['fields': generalForm, 'id': 'frm_general']) }}
    <div class="col-md-12">
        <button class="btn btn-primary" id="saveAct" type="button"><b>{{ lang._('Guardar') }}</b></button>
    </div>
</div>

/* Moved unchanged from an inline <script> in templates/admin/send_email.html so the CSP
   needs no inline script (UPG-25). */
    // Show/hide audience sub-pickers
    // and the one that shows must be answered (UPG-842)
    const eventSelect = document.querySelector('#eventPicker select');
    const roleSelect  = document.querySelector('#rolePicker select');
    function showPicker() {
        const picked = document.querySelector('input[name="audience"]:checked');
        const value  = picked ? picked.value : '';
        document.getElementById('eventPicker').style.display = value === 'event_regs' ? 'block' : 'none';
        document.getElementById('rolePicker').style.display = value === 'role_filter' ? 'block' : 'none';
        eventSelect.required = value === 'event_regs';
        roleSelect.required  = value === 'role_filter';
    }
    document.querySelectorAll('input[name="audience"]').forEach(function(radio) {
        radio.addEventListener('change', showPicker);
    });
    showPicker();                                    // also when the form came back filled in

    // Live message preview + char counter
    const msgBody   = document.getElementById('msgBody');
    const preview   = document.getElementById('previewText');
    const charCount = document.getElementById('charCount');

    function showMessage() {
        preview.textContent  = msgBody.value || 'Your message will appear here…';
        charCount.textContent = msgBody.value.length + ' characters';
    }
    msgBody.addEventListener('input', showMessage);
    showMessage();

    // Confirm before sending to all
    document.getElementById('emailForm').addEventListener('submit', function(e) {
        const audience = document.querySelector('input[name="audience"]:checked').value;
        // Who, by name and number (UPG-842)
        const label    = audience === 'all_users'   ? 'EVERY account on the portal (' + this.dataset.everybody + ')'
                       : audience === 'event_regs'  ? 'everyone registered for ' + eventSelect.selectedOptions[0].text
                       : 'everyone with the role ' + roleSelect.selectedOptions[0].text;
        if (!confirm('Send "' + document.querySelector('[name=subject]').value + '" to ' + label + '?')) {
            e.preventDefault();
        } else {
            document.getElementById('sendBtn').innerHTML =
                '<i class="fas fa-spinner fa-spin me-2"></i> Sending…';
            document.getElementById('sendBtn').disabled = true;
        }
    });

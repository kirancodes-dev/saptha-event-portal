/* Moved unchanged from an inline <script> in templates/admin/org_units.html so the CSP
   needs no inline script (UPG-25). */
        // Only the list for what was chosen shows, and only that one is sent (UPG-842)
        function handleScopeChange() {
            const st = document.getElementById('scope_type_select').value;
            document.querySelectorAll('[data-scope]').forEach(function (box) {
                box.hidden = box.dataset.scope !== st;
                box.querySelector('select').disabled = box.hidden;
            });
        }
        handleScopeChange();                          // the browser may bring back an earlier choice

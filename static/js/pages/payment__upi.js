/* Checkout, UPI part (UPG-533): when a coupon changes the total, the QR code,
   the "open your UPI app" link and the amount follow it. The server prices
   the QR itself from the coupon, so nothing here sets what anyone pays. */
(function () {
    'use strict';
    var section = document.querySelector('[data-upi]');
    var total = document.getElementById('total-amount-display');
    if (!section || !total) return;
    var qr = document.getElementById('upi-qr');
    var open = document.getElementById('upi-open');
    var amountEl = document.getElementById('upi-amount');
    var couponField = document.getElementById('upi-coupon');
    var couponInput = document.getElementById('coupon-input');
    var base = qr.getAttribute('src');

    function sync() {
        var text = (total.textContent || '').replace(/[^0-9.]/g, '');
        var amount = parseFloat(text);
        if (!isFinite(amount)) return;
        var coupon = (couponInput && couponInput.value || '').trim().toUpperCase();
        couponField.value = coupon;
        qr.src = base + (coupon ? '?coupon=' + encodeURIComponent(coupon) : '');
        amountEl.textContent = '₹' + text;
        var link = open.getAttribute('data-upi-link').replace(/([?&]am=)[^&]*/, '$1' + amount.toFixed(2));
        open.setAttribute('href', link);
    }
    new MutationObserver(sync).observe(total, { childList: true, characterData: true, subtree: true });
    var utr = document.getElementById('upi-utr');
    if (utr) utr.addEventListener('input', function () {
        utr.value = utr.value.replace(/[^0-9 ]/g, '');
    });
})();

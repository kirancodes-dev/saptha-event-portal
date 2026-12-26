/* Camera previews on iPhone and iPad (UPG-536). iOS Safari shows a video
   full screen, or not at all, unless it is playsinline and muted. The QR
   scanners' library makes its own <video>; this marks any video added to
   the page that way, so the camera shows inside the scanner box. */
(function () {
    'use strict';
    function inline(video) {
        video.setAttribute('playsinline', '');
        video.setAttribute('webkit-playsinline', '');
        video.setAttribute('muted', '');
        video.muted = true;
        video.playsInline = true;
    }
    function scan(node) {
        if (!node || node.nodeType !== 1) return;
        if (node.tagName === 'VIDEO') inline(node);
        else if (node.querySelectorAll) node.querySelectorAll('video').forEach(inline);
    }
    scan(document.documentElement);
    new MutationObserver(function (changes) {
        changes.forEach(function (c) { c.addedNodes.forEach(scan); });
    }).observe(document.documentElement, { childList: true, subtree: true });
})();

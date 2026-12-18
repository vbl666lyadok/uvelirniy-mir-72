/* Account APIs and cookies require HTTP, even when a page is opened from Finder. */
(function () {
  'use strict';
  if (window.location.protocol !== 'file:') return;
  var file = window.location.pathname.split('/').pop() || 'index.html';
  if (!/^[a-z0-9-]+\.html$/i.test(file)) file = 'index.html';
  window.location.replace('http://127.0.0.1:8767/' + file + window.location.search + window.location.hash);
})();

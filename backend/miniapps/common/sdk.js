// Stories 小程序公共 SDK：凭证只走请求头，初始化后立刻从地址栏移除 token
(function () {
  var qs = new URLSearchParams(location.search);
  var TOKEN = qs.get('token') || '';
  try {
    if (qs.has('token')) {
      qs.delete('token');
      var q = qs.toString();
      history.replaceState(null, '', location.pathname + (q ? '?' + q : '') + location.hash);
    }
  } catch (_) {}
  function api(path, opts) {
    opts = opts || {};
    var headers = { 'Content-Type': 'application/json' };
    if (TOKEN) headers['X-App-Token'] = TOKEN;
    return fetch(path, {
      method: opts.method || 'GET',
      headers: headers,
      credentials: 'same-origin',
      body: opts.body ? JSON.stringify(opts.body) : undefined
    }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    });
  }
  window.MINI = {
    api: api,
    kvGet: function (app, key) {
      return api('/api/mini/kv?app=' + encodeURIComponent(app) + '&key=' + encodeURIComponent(key));
    },
    kvSet: function (app, key, value) {
      return api('/api/mini/kv', { method: 'POST', body: { app: app, key: key, value: value } });
    },
    event: function (app, content, cid) {
      return api('/api/mini/events', { method: 'POST', body: { app: app, content: content, cid: cid || 0 } });
    },
    weather: function (city) {
      return api('/api/mini/weather?city=' + encodeURIComponent(city));
    },
    esc: function (s) {
      return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
        return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
      });
    }
  };
})();

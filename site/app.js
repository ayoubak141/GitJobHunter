// GitJobHunter workflow generator: runs entirely in the browser, no backend.
(function () {
  'use strict';

  var ACTION_REF = 'ayoubak141/GitJobHunter@v1';
  var FEEDS_PATH = '.github/gitjobhunter-feeds.json';
  var FIELDS = ['keywords', 'exclude', 'frequency', 'hour', 'max-jobs'];

  // Order here is the order in the YAML and setup steps
  var OUTPUTS = [
    { id: 'discord', secrets: ['DISCORD_WEBHOOK_URL'],
      inputs: [['discord-webhook', 'DISCORD_WEBHOOK_URL']] },
    { id: 'slack', secrets: ['SLACK_WEBHOOK_URL'],
      inputs: [['slack-webhook', 'SLACK_WEBHOOK_URL']] },
    { id: 'telegram', secrets: ['TELEGRAM_BOT_TOKEN', 'TELEGRAM_CHAT_ID'],
      inputs: [['telegram-bot-token', 'TELEGRAM_BOT_TOKEN'], ['telegram-chat-id', 'TELEGRAM_CHAT_ID']] }
  ];

  var state = {
    defaultFeeds: [],
    off: {},        // url -> true when a default feed is unchecked
    custom: []      // user-added feeds
  };
  var loading = true;
  var currentYaml = '';

  var $ = function (id) { return document.getElementById(id); };

  // --- Helpers -----------------------------------------------------------------

  function yamlQuote(value) {
    return "'" + String(value).replace(/'/g, "''") + "'";
  }

  function splitList(raw) {
    return raw.split(/[,\n]/).map(function (s) { return s.trim(); }).filter(Boolean);
  }

  function uniqueList(items) {
    var seen = {};
    return items.filter(function (k) {
      var key = k.toLowerCase();
      if (seen[key]) return false;
      seen[key] = true;
      return true;
    });
  }

  function isHttpUrl(value) {
    try {
      var u = new URL(value);
      return u.protocol === 'https:' || u.protocol === 'http:';
    } catch (e) {
      return false;
    }
  }

  function hostOf(url) {
    try { return new URL(url).hostname.replace(/^www\./, ''); } catch (e) { return ''; }
  }

  function pad(n) { return (n < 10 ? '0' : '') + n; }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  // --- Schedule: local hour -> UTC cron ---------------------------------------------

  function localToUtc(hour) {
    var d = new Date();
    d.setHours(hour, 0, 0, 0);
    return { h: d.getUTCHours(), m: d.getUTCMinutes() };
  }

  function buildCron() {
    var freq = $('frequency').value;
    var t = localToUtc(parseInt($('hour').value, 10) || 0);
    if (freq === '6h') return '0 */6 * * *';
    if (freq === '12h') return t.m + ' ' + t.h + ',' + ((t.h + 12) % 24) + ' * * *';
    if (freq === 'weekdays') return t.m + ' ' + t.h + ' * * 1-5';
    return t.m + ' ' + t.h + ' * * *';
  }

  function describeSchedule() {
    var freq = $('frequency').value;
    if (freq === '6h') return 'Runs at 00:00, 06:00, 12:00 and 18:00 UTC.';
    var t = localToUtc(parseInt($('hour').value, 10) || 0);
    var tz = '';
    try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (e) { /* ignore */ }
    var text = 'That is ' + pad(t.h) + ':' + pad(t.m) + ' UTC';
    if (freq === '12h') text += ' and ' + pad((t.h + 12) % 24) + ':' + pad(t.m) + ' UTC';
    text += tz ? ', based on your time zone (' + tz + ').' : '.';
    return text + ' GitHub may start scheduled runs a few minutes late.';
  }

  // --- Generation ---------------------------------------------------------------------

  function selectedDefaults() {
    return state.defaultFeeds.filter(function (f) { return !state.off[f.url]; });
  }

  function feedListChanged() {
    return selectedDefaults().length !== state.defaultFeeds.length || state.custom.length > 0;
  }

  function maxJobs() {
    return Math.min(100, Math.max(1, parseInt($('max-jobs').value, 10) || 25));
  }

  function selectedOutputs() {
    return OUTPUTS.filter(function (o) { return $('out-' + o.id).checked; });
  }

  function buildFeedsJson() {
    return JSON.stringify({ feeds: selectedDefaults().concat(state.custom) }, null, 2) + '\n';
  }

  function buildYaml() {
    var keywords = uniqueList(splitList($('keywords').value)).join(', ');
    var exclude = uniqueList(splitList($('exclude').value)).join(', ');
    var lines = [
      'name: GitJobHunter',
      '',
      'on:',
      '  schedule:',
      '    - cron: ' + yamlQuote(buildCron()),
      '  workflow_dispatch:',
      '',
      'permissions:',
      '  contents: write  # commits .gitjobhunter/ state',
      '',
      'jobs:',
      '  hunt:',
      '    runs-on: ubuntu-latest',
      '    steps:',
      '      - uses: actions/checkout@v4',
      '      - uses: ' + ACTION_REF,
      '        with:'
    ];
    selectedOutputs().forEach(function (o) {
      o.inputs.forEach(function (pair) {
        lines.push('          ' + pair[0] + ': ${{ secrets.' + pair[1] + ' }}');
      });
    });
    if (keywords) lines.push('          keywords: ' + yamlQuote(keywords));
    if (exclude) lines.push('          exclude-keywords: ' + yamlQuote(exclude));
    if (maxJobs() !== 25) lines.push('          max-jobs: ' + yamlQuote(maxJobs()));
    if (feedListChanged()) lines.push('          feeds-file: ' + yamlQuote(FEEDS_PATH));
    return lines.join('\n') + '\n';
  }

  // Light YAML coloring with DOM nodes (no innerHTML)
  function renderYaml(target, text) {
    target.textContent = '';
    var lines = text.replace(/\n$/, '').split('\n');
    lines.forEach(function (line, i) {
      var m = line.match(/^(\s*(?:- )?)([A-Za-z_][\w-]*)(:)(.*)$/);
      if (m) {
        target.append(m[1], el('span', 'k', m[2]), m[3]);
        appendValue(target, m[4]);
      } else {
        target.append(line);
      }
      if (i < lines.length - 1) target.append('\n');
    });
  }

  function appendValue(target, rest) {
    rest.split(/(\s+#.*$|'(?:[^']|'')*'|\$\{\{[^}]*\}\})/).forEach(function (p) {
      if (!p) return;
      if (/^\s+#/.test(p)) target.append(el('span', 'c', p));
      else if (p.charAt(0) === "'") target.append(el('span', 's', p));
      else if (p.indexOf('${{') === 0) target.append(el('span', 'e', p));
      else target.append(p);
    });
  }

  // --- Render ----------------------------------------------------------------------

  function render() {
    currentYaml = buildYaml();
    renderYaml($('yaml-out'), currentYaml);

    var chosen = selectedOutputs().map(function (o) { return o.id; });
    document.querySelectorAll('[data-output]').forEach(function (node) {
      node.hidden = chosen.indexOf(node.getAttribute('data-output')) === -1;
    });
    var names = [];
    selectedOutputs().forEach(function (o) { names = names.concat(o.secrets); });
    var box = $('secret-names');
    box.textContent = '';
    names.forEach(function (name, i) {
      if (i > 0) box.append(i === names.length - 1 ? ' and ' : ', ');
      box.append(el('code', null, name));
    });

    $('hour-field').hidden = $('frequency').value === '6h';
    $('schedule-help').textContent = describeSchedule();

    var changed = feedListChanged();
    var feedsJson = changed ? buildFeedsJson() : '';
    $('feeds-file-block').hidden = !changed;
    $('feeds-out').textContent = feedsJson;

    var total = state.defaultFeeds.length + state.custom.length;
    var on = selectedDefaults().length + state.custom.length;
    $('feed-count').textContent = !total ? '' : (on === 0 ? 'none selected' : on + ' of ' + total);

    saveToUrl();
  }

  // --- Feed list ---------------------------------------------------------------------

  function feedGroup(title) {
    var wrap = el('div');
    wrap.appendChild(el('p', 'feed-group-title', title));
    return wrap;
  }

  function renderFeeds() {
    var box = $('feeds');
    box.textContent = '';

    var groups = {};
    var order = [];
    state.defaultFeeds.forEach(function (f) {
      var g = (f.category || 'other').split('/')[0];
      if (!groups[g]) { groups[g] = []; order.push(g); }
      groups[g].push(f);
    });

    order.forEach(function (g) {
      var wrap = feedGroup(g);
      groups[g].forEach(function (feed) {
        var label = el('label', 'feed');
        var cb = el('input');
        cb.type = 'checkbox';
        cb.checked = !state.off[feed.url];
        cb.addEventListener('change', function () {
          if (cb.checked) delete state.off[feed.url]; else state.off[feed.url] = true;
          render();
        });
        label.append(cb, el('span', '', feed.name), el('span', 'host', hostOf(feed.url)));
        wrap.appendChild(label);
      });
      box.appendChild(wrap);
    });

    if (state.custom.length) {
      var wrap = feedGroup('yours');
      state.custom.forEach(function (feed, i) {
        var row = el('div', 'feed');
        var rm = el('button', 'link remove', 'Remove');
        rm.type = 'button';
        rm.setAttribute('aria-label', 'Remove ' + feed.name);
        rm.addEventListener('click', function () {
          state.custom.splice(i, 1);
          renderFeeds();
          render();
        });
        row.append(el('span', '', feed.name), el('span', 'host', hostOf(feed.url)), rm);
        wrap.appendChild(row);
      });
      box.appendChild(wrap);
    }
  }

  function addCustomFeed() {
    var name = $('custom-name').value.trim();
    var url = $('custom-url').value.trim();
    var err = $('custom-error');
    var message = '';
    if (!name || !isHttpUrl(url)) {
      message = 'Enter a name and a full http(s) URL to an RSS or Atom feed.';
    } else if (state.defaultFeeds.concat(state.custom).some(function (f) { return f.url === url; })) {
      message = 'That feed is already in the list.';
    }
    err.textContent = message;
    err.hidden = !message;
    if (message) return;

    state.custom.push({ name: name, url: url, source: name, category: 'custom', params: null });
    $('custom-name').value = '';
    $('custom-url').value = '';
    renderFeeds();
    render();
    $('custom-name').focus();
  }

  // --- URL state: shareable and survives refresh ---------------------------------------

  function saveToUrl() {
    if (loading) return;
    var p = new URLSearchParams();
    FIELDS.forEach(function (id) {
      var input = $(id);
      var def = input.tagName === 'SELECT'
        ? (Array.prototype.find.call(input.options, function (o) { return o.defaultSelected; }) || input.options[0]).value
        : input.defaultValue;
      if (input.value && input.value !== def) p.set(id, input.value);
    });
    var outs = selectedOutputs().map(function (o) { return o.id; }).join(',');
    if (outs !== 'discord') p.set('output', outs);
    var off = state.defaultFeeds.filter(function (f) { return state.off[f.url]; })
      .map(function (f) { return f.url; });
    if (off.length) p.set('off', JSON.stringify(off));
    if (state.custom.length) {
      p.set('custom', JSON.stringify(state.custom.map(function (f) { return [f.name, f.url]; })));
    }
    var hash = p.toString();
    history.replaceState(null, '', hash ? '#' + hash : location.pathname + location.search);
  }

  function loadFromUrl() {
    var p = new URLSearchParams(location.hash.slice(1));
    FIELDS.forEach(function (id) {
      if (!p.has(id)) return;
      var input = $(id), value = p.get(id);
      if (input.tagName === 'SELECT' && !Array.prototype.some.call(input.options, function (o) { return o.value === value; })) return;
      input.value = value;
    });
    if (p.has('output')) {
      // 'both' was the old Discord + Telegram value
      var wanted = p.get('output').replace('both', 'discord,telegram').split(',');
      var valid = OUTPUTS.filter(function (o) { return wanted.indexOf(o.id) !== -1; });
      if (valid.length) {
        OUTPUTS.forEach(function (o) { $('out-' + o.id).checked = valid.indexOf(o) !== -1; });
      }
    }
    try {
      JSON.parse(p.get('off') || '[]').forEach(function (u) { state.off[u] = true; });
      JSON.parse(p.get('custom') || '[]').forEach(function (pair) {
        if (Array.isArray(pair) && pair[0] && isHttpUrl(pair[1])) {
          var name = String(pair[0]).slice(0, 100);
          state.custom.push({ name: name, url: pair[1], source: name, category: 'custom', params: null });
        }
      });
    } catch (e) { /* ignore a malformed hash */ }
  }

  // --- Actions ---------------------------------------------------------------------

  function flash(button, text) {
    if (button.dataset.label === undefined) button.dataset.label = button.textContent;
    clearTimeout(button._t);
    button.textContent = text;
    button.classList.add('done');
    button._t = setTimeout(function () {
      button.textContent = button.dataset.label;
      button.classList.remove('done');
    }, 1400);
  }

  function copyText(text, button) {
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () { flash(button, 'Copied'); });
      return;
    }
    var ta = el('textarea');
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    ta.remove();
    flash(button, 'Copied');
  }

  function download(name, text) {
    var a = el('a');
    a.href = URL.createObjectURL(new Blob([text], { type: 'text/yaml' }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 0);
  }

  function addPreset(button) {
    var merged = uniqueList(splitList($('keywords').value).concat(splitList(button.dataset.preset)));
    $('keywords').value = merged.join(', ');
    flash(button, 'Added');
    render();
  }

  function syncThemeLabel() {
    $('theme-toggle').textContent =
      document.documentElement.classList.contains('dark') ? 'Light mode' : 'Dark mode';
  }

  // --- Init ------------------------------------------------------------------------

  (function fillHours() {
    var sel = $('hour');
    for (var h = 0; h < 24; h++) {
      var o = el('option', '', pad(h) + ':00');
      o.value = String(h);
      if (h === 8) { o.selected = true; o.defaultSelected = true; }
      sel.appendChild(o);
    }
  })();

  FIELDS.forEach(function (id) {
    $(id).addEventListener('input', render);
    $(id).addEventListener('change', render);
  });
  OUTPUTS.forEach(function (o) {
    $('out-' + o.id).addEventListener('change', function (e) {
      // Keep at least one output selected
      if (!selectedOutputs().length) e.target.checked = true;
      render();
    });
  });
  $('custom-add').addEventListener('click', addCustomFeed);
  $('custom-url').addEventListener('keydown', function (e) {
    if (e.key === 'Enter') { e.preventDefault(); addCustomFeed(); }
  });
  $('feeds-all').addEventListener('click', function () { state.off = {}; renderFeeds(); render(); });
  $('feeds-none').addEventListener('click', function () {
    state.defaultFeeds.forEach(function (f) { state.off[f.url] = true; });
    renderFeeds();
    render();
  });
  document.querySelectorAll('[data-copy]').forEach(function (b) {
    b.addEventListener('click', function () { copyText($(b.dataset.copy).textContent, b); });
  });
  document.querySelectorAll('[data-preset]').forEach(function (b) {
    b.addEventListener('click', function () { addPreset(b); });
  });
  $('download').addEventListener('click', function () { download('gitjobhunter.yml', currentYaml); });
  $('theme-toggle').addEventListener('click', function () {
    var dark = document.documentElement.classList.toggle('dark');
    localStorage.setItem('gjh-theme', dark ? 'dark' : 'light');
    syncThemeLabel();
  });

  syncThemeLabel();
  loadFromUrl();
  render();

  fetch('config.json')
    .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(function (cfg) {
      state.defaultFeeds = (cfg.feeds || []).filter(function (f) { return f.enabled !== false; });
      renderFeeds();
    })
    .catch(function () {
      $('feeds').textContent = '';
      $('feeds').appendChild(el('p', 'error', 'Feed list failed to load. The workflow still uses the built-in feeds.'));
    })
    .then(function () {
      loading = false;
      render();
    });
})();

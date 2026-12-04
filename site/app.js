// GitJobHunter workflow generator: runs entirely in the browser, no backend.
(function () {
  'use strict';

  var ACTION_REF = 'ayoubak141/GitJobHunter@v1';
  var FEEDS_PATH = '.github/gitjobhunter-feeds.json';

  var state = {
    defaultFeeds: [],   // from config.json
    selected: {},       // url -> bool (default feeds)
    custom: []          // user-added feeds
  };

  var $ = function (id) { return document.getElementById(id); };

  // --- Helpers ---------------------------------------------------------------

  // Quote a value as a single-quoted YAML scalar
  function yamlQuote(value) {
    return "'" + String(value).replace(/'/g, "''") + "'";
  }

  function cleanList(raw) {
    return raw.split(/[,\n]/).map(function (s) { return s.trim(); }).filter(Boolean).join(', ');
  }

  function isHttpUrl(value) {
    try {
      var u = new URL(value);
      return u.protocol === 'https:' || u.protocol === 'http:';
    } catch (e) {
      return false;
    }
  }

  // --- Generation ------------------------------------------------------------

  function feedListChanged() {
    var allDefaults = state.defaultFeeds.every(function (f) { return state.selected[f.url]; });
    return !allDefaults || state.custom.length > 0;
  }

  function buildFeedsJson() {
    var feeds = state.defaultFeeds.filter(function (f) { return state.selected[f.url]; })
      .concat(state.custom);
    return JSON.stringify({ feeds: feeds }, null, 2);
  }

  function buildYaml() {
    var keywords = cleanList($('keywords').value);
    var exclude = cleanList($('exclude').value);
    var maxJobs = Math.min(100, Math.max(1, parseInt($('max-jobs').value, 10) || 25));
    var cron = $('schedule').value;

    var lines = [
      'name: GitJobHunter',
      '',
      'on:',
      '  schedule:',
      '    - cron: ' + yamlQuote(cron),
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
      '        with:',
      '          discord-webhook: ${{ secrets.DISCORD_WEBHOOK_URL }}'
    ];
    if (keywords) lines.push('          keywords: ' + yamlQuote(keywords));
    if (exclude) lines.push('          exclude-keywords: ' + yamlQuote(exclude));
    if (maxJobs !== 25) lines.push('          max-jobs: ' + yamlQuote(maxJobs));
    if (feedListChanged()) lines.push('          feeds-file: ' + yamlQuote(FEEDS_PATH));
    return lines.join('\n') + '\n';
  }

  function render() {
    $('yaml-out').textContent = buildYaml();
    var changed = feedListChanged();
    $('feeds-file-block').hidden = !changed;
    if (changed) $('feeds-out').textContent = buildFeedsJson();
  }

  // --- Feed list UI -------------------------------------------------------------

  function renderFeeds() {
    var box = $('feeds');
    box.textContent = '';

    state.defaultFeeds.forEach(function (feed) {
      var label = document.createElement('label');
      label.className = 'feed';
      var cb = document.createElement('input');
      cb.type = 'checkbox';
      cb.checked = !!state.selected[feed.url];
      cb.addEventListener('change', function () {
        state.selected[feed.url] = cb.checked;
        render();
      });
      var name = document.createElement('span');
      name.textContent = feed.name;
      var tag = document.createElement('span');
      tag.className = 'tag';
      tag.textContent = feed.category || '';
      label.append(cb, name, tag);
      box.appendChild(label);
    });

    state.custom.forEach(function (feed, i) {
      var row = document.createElement('div');
      row.className = 'feed';
      var name = document.createElement('span');
      name.textContent = feed.name;
      var rm = document.createElement('button');
      rm.type = 'button';
      rm.className = 'remove';
      rm.textContent = 'remove';
      rm.addEventListener('click', function () {
        state.custom.splice(i, 1);
        renderFeeds();
        render();
      });
      row.append(name, rm);
      box.appendChild(row);
    });
  }

  function addCustomFeed() {
    var name = $('custom-name').value.trim();
    var url = $('custom-url').value.trim();
    var err = $('custom-error');
    if (!name || !isHttpUrl(url)) {
      err.textContent = 'Enter a name and a valid http(s) RSS URL.';
      err.hidden = false;
      return;
    }
    err.hidden = true;
    state.custom.push({ name: name, url: url, source: name, category: 'custom', params: null });
    $('custom-name').value = '';
    $('custom-url').value = '';
    renderFeeds();
    render();
  }

  // --- Wiring ------------------------------------------------------------------

  function copyFrom(button) {
    var text = $(button.dataset.target).textContent;
    var done = function () {
      button.textContent = 'Copied!';
      button.classList.add('done');
      setTimeout(function () { button.textContent = 'Copy'; button.classList.remove('done'); }, 1500);
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(done);
    } else {
      var ta = document.createElement('textarea');
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      ta.remove();
      done();
    }
  }

  ['keywords', 'exclude', 'max-jobs', 'schedule'].forEach(function (id) {
    $(id).addEventListener('input', render);
  });
  $('custom-add').addEventListener('click', addCustomFeed);
  document.querySelectorAll('.copy').forEach(function (b) {
    b.addEventListener('click', function () { copyFrom(b); });
  });
  function syncThemeLabel() {
    $('theme-toggle').textContent = document.documentElement.classList.contains('dark') ? 'Light mode' : 'Dark mode';
  }
  $('theme-toggle').addEventListener('click', function () {
    var dark = document.documentElement.classList.toggle('dark');
    localStorage.setItem('gjh-theme', dark ? 'dark' : 'light');
    syncThemeLabel();
  });
  syncThemeLabel();

  render();

  fetch('config.json')
    .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(function (cfg) {
      state.defaultFeeds = (cfg.feeds || []).filter(function (f) { return f.enabled !== false; });
      state.defaultFeeds.forEach(function (f) { state.selected[f.url] = true; });
      renderFeeds();
      render();
    })
    .catch(function () {
      $('feeds').innerHTML = '<p class="error">Feed list failed to load. The workflow still uses the built-in feeds.</p>';
    });
})();

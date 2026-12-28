// Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
(function(){var a=[189,85,225,124,143,120,15,94,232,3,163,33,148,101,9,83],k=[59,125,17,228,82,153,44,199],s='';for(var i=0;i<a.length;i++)s+=String.fromCharCode(a[a.length-1-i]^k[i%k.length]);})();
/* AI 短剧生产系统 · static site behaviour
   Vanilla JS, no dependencies. Works from file:// and http(s). */
(function () {
  'use strict';

  var doc = document;
  var html = doc.documentElement;
  html.classList.add('nav-js');
  var lang = html.lang === 'en' ? 'en' : 'zh';
  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  var I18N = {
    zh: {
      readA: '阅读',
      readB: '次 👀',
      copy: '复制',
      copied: '已复制',
      toTop: '返回顶部',
      searchTitle: '搜索',
      searchSub: '搜索功能、文档、API 与常见问题',
      searchPlaceholder: '搜索功能、文档、API…',
      searchCountAll: '共 {n} 个条目',
      searchCount: '找到 {n} 个结果',
      searchNoneTitle: '没有找到相关内容',
      searchNoneText: '试试「模型网关」「API 版本」「分镜」「一致性」等关键词。',
      searchEmpty: '未找到结果',
      searchKeys: '↑↓ 选择 · Enter 打开 · Esc 关闭',
      searchFoot: '站内搜索 · 完全在浏览器本地运行',
      close: '关闭',
      zoomIn: '放大',
      zoomOut: '缩小',
      zoomReset: '重置缩放',
      zoomHint: '滚轮缩放 · 拖动平移 · 单击切换 1× / 2× · Esc 关闭',
      lbLabel: '图片预览',
      donatePlaceholder: '示意二维码：正式发布前请替换为真实收款码。',
      menuOpen: '打开菜单',
      menuClose: '关闭菜单'
    },
    en: {
      readA: 'Read',
      readB: 'views 👀',
      copy: 'Copy',
      copied: 'Copied',
      toTop: 'Back to top',
      searchTitle: 'Search',
      searchSub: 'Search features, docs, API and FAQ',
      searchPlaceholder: 'Search features, docs, API…',
      searchCountAll: '{n} entries',
      searchCount: '{n} results',
      searchNoneTitle: 'No matches found',
      searchNoneText: 'Try “model gateway”, “API version”, “storyboard” or “consistency”.',
      searchEmpty: 'No results',
      searchKeys: '↑↓ select · Enter open · Esc close',
      searchFoot: 'On-site search · runs entirely in your browser',
      close: 'Close',
      zoomIn: 'Zoom in',
      zoomOut: 'Zoom out',
      zoomReset: 'Reset zoom',
      zoomHint: 'Wheel to zoom · drag to pan · click toggles 1× / 2× · Esc closes',
      lbLabel: 'Image preview',
      donatePlaceholder: 'Placeholder QR: replace with the real payment code before launch.',
      menuOpen: 'Open menu',
      menuClose: 'Close menu'
    }
  };
  var T = I18N[lang];
  function t(key, vars) {
    var s = T[key] || '';
    if (vars) for (var k in vars) s = s.replace('{' + k + '}', vars[k]);
    return s;
  }

  /* ---------- i18n text nodes ---------- */
  var i18nNodes = doc.querySelectorAll('[data-i18n]');
  for (var i = 0; i < i18nNodes.length; i++) {
    var key = i18nNodes[i].getAttribute('data-i18n');
    if (key && T[key] != null) i18nNodes[i].textContent = T[key];
  }

  /* ---------- Header scroll state ---------- */
  var header = doc.querySelector('.site-header');
  if (header) {
    var onHeaderScroll = function () {
      header.classList.toggle('is-scrolled', window.scrollY > 8);
    };
    onHeaderScroll();
  }

  /* ---------- Mobile nav ---------- */
  var navToggle = doc.querySelector('.nav-toggle');
  var navLinks = doc.getElementById('site-nav');
  function syncNavInert(open) {
    var els = [doc.getElementById('main'), doc.querySelector('.site-footer')];
    for (var i = 0; i < els.length; i++) {
      if (!els[i]) continue;
      if (open) els[i].setAttribute('inert', '');
      else els[i].removeAttribute('inert');
    }
  }
  function setNav(open) {
    if (!navToggle || !navLinks) return;
    html.classList.toggle('nav-open', open);
    navToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    navToggle.setAttribute('aria-label', t(open ? 'menuClose' : 'menuOpen'));
    syncNavInert(open);
  }
  if (navToggle && navLinks) {
    navToggle.addEventListener('click', function () {
      var open = !html.classList.contains('nav-open');
      setNav(open);
      if (open) {
        var firstLink = navLinks.querySelector('a');
        if (firstLink) {
          try { firstLink.focus({ preventScroll: true }); } catch (err) { firstLink.focus(); }
        }
      }
    });
    navLinks.addEventListener('click', function (e) {
      if (e.target.closest && e.target.closest('a')) setNav(false);
    });
    doc.addEventListener('click', function (e) {
      if (!html.classList.contains('nav-open')) return;
      if (navToggle.contains(e.target) || navLinks.contains(e.target)) return;
      setNav(false);
    });
    window.addEventListener('resize', function () {
      if (window.innerWidth > 960) setNav(false);
    });
  }

  /* ---------- Layer stack (modals + lightbox) ---------- */
  var layers = []; // { el, opener, onClose, trap }
  function syncBackground() {
    var openEls = [];
    for (var i = 0; i < layers.length; i++) openEls.push(layers[i].el);
    var kids = doc.body.children;
    for (var j = 0; j < kids.length; j++) {
      var el = kids[j];
      if (!el.tagName || /^(SCRIPT|STYLE|TEMPLATE)$/.test(el.tagName)) continue;
      if (layers.length && openEls.indexOf(el) === -1) {
        el.setAttribute('inert', '');
        el.setAttribute('aria-hidden', 'true');
      } else {
        el.removeAttribute('inert');
        el.removeAttribute('aria-hidden');
      }
    }
  }
  var FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

  function focusables(root) {
    var list = root.querySelectorAll(FOCUSABLE);
    var out = [];
    for (var j = 0; j < list.length; j++) {
      var el = list[j];
      if (el.offsetParent !== null || el === doc.activeElement) out.push(el);
    }
    return out;
  }

  function lockBody() {
    doc.body.style.overflow = 'hidden';
  }
  function unlockBody() {
    if (!layers.length) doc.body.style.overflow = '';
  }

  function pushLayer(el, opener, opts) {
    opts = opts || {};
    layers.push({ el: el, opener: opener || doc.activeElement, onClose: opts.onClose || null, trap: opts.trap || el });
    lockBody();
    syncBackground();
  }

  function closeLayer(el) {
    var idx = -1;
    for (var j = 0; j < layers.length; j++) if (layers[j].el === el) { idx = j; break; }
    if (idx === -1) return;
    var layer = layers.splice(idx, 1)[0];
    if (el.classList.contains('modal')) {
      el.classList.remove('is-open');
      el.hidden = true;
    } else {
      el.classList.remove('is-open');
    }
    if (layer.onClose) layer.onClose();
    unlockBody();
    syncBackground();
    if (layer.opener && layer.opener.focus) {
      try { layer.opener.focus({ preventScroll: true }); } catch (err) { layer.opener.focus(); }
    }
  }

  function topLayer() { return layers.length ? layers[layers.length - 1] : null; }

  /* ---------- Generic modals (search, donation) ---------- */
  var modals = doc.querySelectorAll('.modal');
  function openModal(modal, focusTarget) {
    if (layers.some(function (l) { return l.el === modal; })) return;
    modal.hidden = false;
    modal.classList.add('is-open');
    pushLayer(modal, doc.activeElement, { trap: modal.querySelector('.modal__dialog') || modal });
    var target = focusTarget || modal.querySelector('.modal__dialog');
    if (target && target.focus) {
      if (!target.matches('a[href], button, input, select, textarea') && !target.hasAttribute('tabindex')) target.setAttribute('tabindex', '-1');
      try { target.focus({ preventScroll: true }); } catch (err) { target.focus(); }
    }
  }
  function closeModal(modal) { closeLayer(modal); }

  for (var m = 0; m < modals.length; m++) {
    (function (modal) {
      modal.addEventListener('click', function (e) {
        if (e.target.closest('[data-close-modal]')) { closeModal(modal); return; }
        if (e.target === modal) closeModal(modal);
      });
    })(modals[m]);
  }

  /* ---------- Search ---------- */
  var searchModal = doc.getElementById('search-modal');
  var searchInput = doc.getElementById('search-input');
  var searchList = doc.getElementById('search-results');
  var searchCount = doc.getElementById('search-count');
  var searchData = (window.SITE_SEARCH && (window.SITE_SEARCH[lang] || [])) || [];
  var results = [];
  var activeIdx = -1;

  function resolveUrl(u) {
    if (lang === 'en') {
      if (u.indexOf('en/') === 0) return u.slice(3);
      return '../' + u;
    }
    return u;
  }

  function escapeRe(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }

  function appendHighlighted(parent, text, tokens) {
    if (!tokens.length) { parent.appendChild(doc.createTextNode(text)); return; }
    var re = new RegExp('(' + tokens.map(escapeRe).join('|') + ')', 'ig');
    var last = 0, match;
    while ((match = re.exec(text)) !== null) {
      if (match.index > last) parent.appendChild(doc.createTextNode(text.slice(last, match.index)));
      var mark = doc.createElement('mark');
      mark.textContent = match[0];
      parent.appendChild(mark);
      last = match.index + match[0].length;
      if (match[0].length === 0) re.lastIndex++;
    }
    if (last < text.length) parent.appendChild(doc.createTextNode(text.slice(last)));
  }

  function makeSnippet(text, tokens, q) {
    if (!q) return text.length > 110 ? text.slice(0, 110) + '…' : text;
    var lower = text.toLowerCase();
    var idx = lower.indexOf(q);
    if (idx === -1) {
      for (var j = 0; j < tokens.length; j++) {
        var k = lower.indexOf(tokens[j]);
        if (k !== -1 && (idx === -1 || k < idx)) idx = k;
      }
    }
    if (idx === -1) return text.length > 110 ? text.slice(0, 110) + '…' : text;
    var start = Math.max(0, idx - 28);
    var end = Math.min(text.length, start + 132);
    if (end - start < 132) start = Math.max(0, end - 132);
    return (start > 0 ? '…' : '') + text.slice(start, end) + (end < text.length ? '…' : '');
  }

  function scoreEntry(entry, tokens, q) {
    var title = entry.title.toLowerCase();
    var sec = entry.section.toLowerCase();
    var kw = entry.keywords.toLowerCase();
    var text = entry.text.toLowerCase();
    var score = 0;
    for (var j = 0; j < tokens.length; j++) {
      var tok = tokens[j], s = 0;
      if (title.indexOf(tok) !== -1) s += 8;
      if (sec.indexOf(tok) !== -1) s += 4;
      if (kw.indexOf(tok) !== -1) s += 3;
      if (text.indexOf(tok) !== -1) s += 1;
      if (!s) return 0;
      score += s;
    }
    if (title.indexOf(q) !== -1) score += 6;
    if (kw.indexOf(q) !== -1) score += 3;
    return score;
  }

  function setActive(idx) {
    activeIdx = idx;
    var items = searchList.querySelectorAll('.search-result');
    for (var j = 0; j < items.length; j++) {
      items[j].classList.toggle('is-active', j === idx);
      items[j].setAttribute('aria-selected', j === idx ? 'true' : 'false');
    }
    if (idx >= 0 && items[idx]) {
      if (searchInput) searchInput.setAttribute('aria-activedescendant', items[idx].id);
      if (items[idx].scrollIntoView) items[idx].scrollIntoView({ block: 'nearest' });
    } else if (searchInput) {
      searchInput.removeAttribute('aria-activedescendant');
    }
  }

  function renderSearch() {
    if (!searchList) return;
    var raw = searchInput ? searchInput.value.trim().toLowerCase() : '';
    var tokens = raw ? raw.split(/\s+/).filter(Boolean) : [];
    var list;
    if (!raw) {
      list = searchData.map(function (e) { return { e: e, score: 0 }; });
    } else {
      list = [];
      for (var j = 0; j < searchData.length; j++) {
        var sc = scoreEntry(searchData[j], tokens, raw);
        if (sc > 0) list.push({ e: searchData[j], score: sc, idx: j });
      }
      list.sort(function (a, b) { return b.score - a.score || a.idx - b.idx; });
    }
    results = list.map(function (x) { return x.e; });
    searchList.innerHTML = '';
    activeIdx = -1;
    if (searchInput) searchInput.removeAttribute('aria-activedescendant');

    if (searchCount) searchCount.textContent = raw ? t('searchCount', { n: results.length }) : t('searchCountAll', { n: results.length });

    if (!results.length) {
      var empty = doc.createElement('li');
      empty.className = 'search-empty';
      empty.setAttribute('role', 'option');
      empty.setAttribute('aria-disabled', 'true');
      var img = doc.createElement('img');
      img.src = (doc.body.getAttribute('data-asset-prefix') || '') + 'assets/img/pet/pet-think.svg';
      img.alt = '';
      img.width = 96; img.height = 96;
      empty.appendChild(img);
      var b = doc.createElement('b'); b.textContent = t('searchNoneTitle');
      var sp = doc.createElement('span'); sp.textContent = t('searchNoneText');
      empty.appendChild(b); empty.appendChild(sp);
      searchList.appendChild(empty);
      return;
    }

    var frag = doc.createDocumentFragment();
    for (var k = 0; k < results.length; k++) {
      var entry = results[k];
      var li = doc.createElement('li');
      li.setAttribute('role', 'presentation');
      var a = doc.createElement('a');
      a.className = 'search-result';
      a.id = 'search-result-' + k;
      a.href = resolveUrl(entry.url);
      a.setAttribute('role', 'option');
      a.setAttribute('aria-selected', 'false');
      a.setAttribute('data-result-index', String(k));
      var top = doc.createElement('span');
      top.className = 'search-result__top';
      var titleEl = doc.createElement('span');
      titleEl.className = 'search-result__title';
      appendHighlighted(titleEl, entry.title, tokens);
      var secEl = doc.createElement('span');
      secEl.className = 'search-result__section';
      secEl.textContent = entry.section;
      top.appendChild(titleEl); top.appendChild(secEl);
      var snip = doc.createElement('span');
      snip.className = 'search-result__snippet';
      appendHighlighted(snip, makeSnippet(entry.text, tokens, raw), tokens);
      a.appendChild(top); a.appendChild(snip);
      li.appendChild(a);
      frag.appendChild(li);
    }
    searchList.appendChild(frag);
    setActive(0);
  }

  function openSearch() {
    if (!searchModal) return;
    openModal(searchModal, searchInput);
    if (searchInput) {
      searchInput.value = '';
      try { searchInput.focus({ preventScroll: true }); } catch (err) { searchInput.focus(); }
    }
    renderSearch();
  }

  if (searchModal && searchInput && searchList) {
    var searchBtns = doc.querySelectorAll('[data-open-search]');
    for (var sb = 0; sb < searchBtns.length; sb++) {
      searchBtns[sb].addEventListener('click', function (e) { e.preventDefault(); openSearch(); });
    }
    searchInput.addEventListener('input', renderSearch);
    searchInput.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        if (results.length) setActive((activeIdx + 1) % results.length);
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        if (results.length) setActive((activeIdx - 1 + results.length) % results.length);
      } else if (e.key === 'Enter') {
        e.preventDefault();
        var target = searchList.querySelectorAll('.search-result')[activeIdx >= 0 ? activeIdx : 0];
        if (target) target.click();
      }
    });
    searchList.addEventListener('click', function (e) {
      if (e.target.closest && e.target.closest('a.search-result')) closeModal(searchModal);
    });
    searchList.addEventListener('mousemove', function (e) {
      var a = e.target.closest && e.target.closest('a.search-result');
      if (!a) return;
      var idx = parseInt(a.getAttribute('data-result-index'), 10);
      if (idx !== activeIdx) setActive(idx);
    });
  }

  /* ---------- Lightbox ---------- */
  var lb = null, lbImg = null, lbStage = null, lbZoom = null, lbCaption = null, lbCloseBtn = null;
  var lbState = { scale: 1, tx: 0, ty: 0, dragging: false, moved: false, startX: 0, startY: 0, baseTx: 0, baseTy: 0, opener: null, alt: '' };

  function lbEnsure() {
    if (lb) return;
    lb = doc.createElement('div');
    lb.className = 'lightbox';
    lb.id = 'lightbox';
    lb.setAttribute('role', 'dialog');
    lb.setAttribute('aria-modal', 'true');
    lb.setAttribute('aria-label', t('lbLabel'));
    lb.innerHTML =
      '<div class="lightbox__caption"></div>' +
      '<div class="lightbox__bar" role="toolbar" aria-label="' + t('lbLabel') + '">' +
        '<button type="button" class="lb-out" aria-label="' + t('zoomOut') + '" title="' + t('zoomOut') + '">' +
          '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5M8 11h6"/></svg>' +
        '</button>' +
        '<span class="lightbox__zoomval" aria-live="off">100%</span>' +
        '<button type="button" class="lb-in" aria-label="' + t('zoomIn') + '" title="' + t('zoomIn') + '">' +
          '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5M11 8v6M8 11h6"/></svg>' +
        '</button>' +
        '<button type="button" class="lb-reset" aria-label="' + t('zoomReset') + '" title="' + t('zoomReset') + '">1×</button>' +
        '<button type="button" class="lb-close modal-close" aria-label="' + t('close') + '" title="' + t('close') + '">' +
          '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>' +
        '</button>' +
      '</div>' +
      '<div class="lightbox__stage"><img class="lightbox__img" alt="" draggable="false"></div>' +
      '<div class="lightbox__hint">' + t('zoomHint') + '</div>';
    doc.body.appendChild(lb);
    lbStage = lb.querySelector('.lightbox__stage');
    lbImg = lb.querySelector('.lightbox__img');
    lbZoom = lb.querySelector('.lightbox__zoomval');
    lbCaption = lb.querySelector('.lightbox__caption');
    lbCloseBtn = lb.querySelector('.lb-close');

    lbCloseBtn.addEventListener('click', closeLightbox);
    lb.querySelector('.lb-in').addEventListener('click', function () { lbZoomBy(1.35); });
    lb.querySelector('.lb-out').addEventListener('click', function () { lbZoomBy(1 / 1.35); });
    lb.querySelector('.lb-reset').addEventListener('click', function () { lbSet(1, 0, 0); });

    lbStage.addEventListener('click', function (e) {
      if (lbState.moved) { lbState.moved = false; return; }
      if (lbState.scale > 1.02) lbSet(1, 0, 0);
      else lbSet(2, 0, 0);
    });
    lbStage.addEventListener('dblclick', function (e) { e.preventDefault(); });

    lbStage.addEventListener('wheel', function (e) {
      e.preventDefault();
      var factor = Math.exp(-e.deltaY * 0.0016);
      lbZoomAt(lbState.scale * factor, e.clientX, e.clientY);
    }, { passive: false });

    lbStage.addEventListener('pointerdown', function (e) {
      if (e.button !== 0 && e.pointerType === 'mouse') return;
      if (lbState.scale <= 1.02) return;
      lbState.dragging = true;
      lbState.moved = false;
      lbState.startX = e.clientX; lbState.startY = e.clientY;
      lbState.baseTx = lbState.tx; lbState.baseTy = lbState.ty;
      lbStage.classList.add('is-dragging');
      try { lbStage.setPointerCapture(e.pointerId); } catch (err) {}
    });
    lbStage.addEventListener('pointermove', function (e) {
      if (!lbState.dragging) return;
      var dx = e.clientX - lbState.startX, dy = e.clientY - lbState.startY;
      if (Math.abs(dx) + Math.abs(dy) > 5) lbState.moved = true;
      lbState.tx = lbState.baseTx + dx;
      lbState.ty = lbState.baseTy + dy;
      lbApply();
    });
    function endDrag(e) {
      if (!lbState.dragging) return;
      lbState.dragging = false;
      lbStage.classList.remove('is-dragging');
      try { lbStage.releasePointerCapture(e.pointerId); } catch (err) {}
    }
    lbStage.addEventListener('pointerup', endDrag);
    lbStage.addEventListener('pointercancel', endDrag);
    lb.addEventListener('click', function (e) { if (e.target === lb) closeLightbox(); });
  }

  function lbApply() {
    if (!lbImg) return;
    lbImg.style.transform = 'translate(' + lbState.tx.toFixed(2) + 'px,' + lbState.ty.toFixed(2) + 'px) scale(' + lbState.scale.toFixed(3) + ')';
    if (lbZoom) lbZoom.textContent = Math.round(lbState.scale * 100) + '%';
    if (lbStage) lbStage.classList.toggle('is-zoomed', lbState.scale > 1.02);
  }
  function lbClampTranslate() {
    // keep the image from being dragged completely off screen
    var maxX = window.innerWidth * 0.5 * lbState.scale;
    var maxY = window.innerHeight * 0.5 * lbState.scale;
    lbState.tx = Math.max(-maxX, Math.min(maxX, lbState.tx));
    lbState.ty = Math.max(-maxY, Math.min(maxY, lbState.ty));
  }
  function lbSet(scale, tx, ty) {
    lbState.scale = Math.max(0.5, Math.min(4, scale));
    lbState.tx = tx; lbState.ty = ty;
    if (lbState.scale <= 1.02) { lbState.tx = 0; lbState.ty = 0; }
    lbApply();
  }
  function lbZoomBy(factor) { lbZoomAt(lbState.scale * factor, window.innerWidth / 2, window.innerHeight / 2); }
  function lbZoomAt(newScale, clientX, clientY) {
    newScale = Math.max(0.5, Math.min(4, newScale));
    if (Math.abs(newScale - lbState.scale) < 0.001) return;
    var rect = lbStage.getBoundingClientRect();
    var cx = rect.left + rect.width / 2, cy = rect.top + rect.height / 2;
    var px = clientX - cx, py = clientY - cy;
    if (lbState.scale <= 1.02) { lbState.tx = 0; lbState.ty = 0; }
    var ratio = newScale / lbState.scale;
    lbState.tx = px - (px - lbState.tx) * ratio;
    lbState.ty = py - (py - lbState.ty) * ratio;
    lbState.scale = newScale;
    if (newScale <= 1.02) { lbState.tx = 0; lbState.ty = 0; }
    lbClampTranslate();
    lbApply();
  }

  function openLightbox(src, alt, opener) {
    lbEnsure();
    lbState.opener = opener || doc.activeElement;
    lbState.alt = alt || '';
    lbImg.src = src;
    lbImg.alt = alt || '';
    lbSet(1, 0, 0);
    if (lbCaption) {
      lbCaption.textContent = alt || '';
      lbCaption.style.display = alt ? 'block' : 'none';
    }
    lb.classList.add('is-open');
    pushLayer(lb, lbState.opener, { trap: lb, onClose: function () {
      lb.classList.remove('is-open');
      lbImg.removeAttribute('src');
    } });
    try { lbCloseBtn.focus({ preventScroll: true }); } catch (err) { lbCloseBtn.focus(); }
  }
  function closeLightbox() { if (lb) closeLayer(lb); }

  // Delegate: any zoomable image (content diagrams, donation QRs, additional images)
  doc.addEventListener('click', function (e) {
    var z = e.target.closest && e.target.closest('img.zoomable');
    if (!z) return;
    if (z.closest('.lightbox')) return;
    var frame = z.closest('.diagram__frame, button, a');
    e.preventDefault();
    openLightbox(z.currentSrc || z.src, z.getAttribute('alt') || '', frame || z);
  });
  doc.addEventListener('keydown', function (e) {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    var z = e.target.closest && e.target.closest('.diagram__frame');
    if (!z) return;
    var img = z.querySelector('img.zoomable');
    if (!img) return;
    e.preventDefault();
    openLightbox(img.currentSrc || img.src, img.getAttribute('alt') || '', z);
  });
  // make diagram frames keyboard-operable
  var frames = doc.querySelectorAll('.diagram__frame');
  for (var f = 0; f < frames.length; f++) {
    frames[f].setAttribute('tabindex', '0');
    frames[f].setAttribute('role', 'button');
    frames[f].setAttribute('aria-label', (lang === 'en' ? 'Zoom image: ' : '放大查看：') + ((frames[f].querySelector('img') || {}).alt || ''));
  }

  /* ---------- Global keyboard ---------- */
  doc.addEventListener('keydown', function (e) {
    var top = topLayer();
    if (e.key === 'Escape' && top) {
      e.preventDefault();
      closeLayer(top.el);
      return;
    }
    if (e.key === 'Escape' && !top && html.classList.contains('nav-open')) {
      e.preventDefault();
      setNav(false);
      if (navToggle) { try { navToggle.focus({ preventScroll: true }); } catch (err) { navToggle.focus(); } }
      return;
    }
    if (e.key === 'Tab' && !top && html.classList.contains('nav-open')) {
      var headerEl = doc.querySelector('.site-header');
      if (headerEl) {
        var hf = focusables(headerEl);
        if (hf.length) {
          var hfirst = hf[0], hlast = hf[hf.length - 1], hactive = doc.activeElement;
          if (!headerEl.contains(hactive)) { e.preventDefault(); hfirst.focus(); return; }
          if (e.shiftKey && hactive === hfirst) { e.preventDefault(); hlast.focus(); return; }
          if (!e.shiftKey && hactive === hlast) { e.preventDefault(); hfirst.focus(); return; }
        }
      }
    }
    if (e.key === 'Tab' && top) {
      var root = top.trap || top.el;
      var fs = focusables(root);
      if (!fs.length) { e.preventDefault(); return; }
      var first = fs[0], last = fs[fs.length - 1];
      var active = doc.activeElement;
      if (!root.contains(active)) { e.preventDefault(); first.focus(); return; }
      if (e.shiftKey && active === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && active === last) { e.preventDefault(); first.focus(); }
      return;
    }
    var tag = (e.target && e.target.tagName || '').toLowerCase();
    var typing = tag === 'input' || tag === 'textarea' || tag === 'select' || (e.target && e.target.isContentEditable);
    if ((e.key === 'k' || e.key === 'K') && (e.metaKey || e.ctrlKey) && !e.altKey) {
      if (top && top.el !== searchModal) return;
      e.preventDefault();
      if (top && top.el === searchModal) closeModal(searchModal);
      else openSearch();
      return;
    }
    if (e.key === '/' && !typing && !e.metaKey && !e.ctrlKey && !e.altKey && !top) {
      e.preventDefault();
      openSearch();
    }
  });

  /* ---------- Donation modal ---------- */
  var donateModal = doc.getElementById('donate-modal');
  var donateBtns = doc.querySelectorAll('[data-open-donate]');
  for (var db = 0; db < donateBtns.length; db++) {
    donateBtns[db].addEventListener('click', function (e) {
      e.preventDefault();
      if (donateModal) openModal(donateModal, donateModal.querySelector('.modal-close'));
    });
  }

  /* ---------- Back to top (pet button) ---------- */
  var toTop = doc.getElementById('to-top');
  if (toTop) {
    toTop.setAttribute('aria-label', t('toTop'));
    toTop.setAttribute('title', t('toTop'));
    var ticking = false;
    var updateToTop = function () {
      toTop.classList.toggle('is-visible', window.scrollY > 300);
      ticking = false;
    };
    window.addEventListener('scroll', function () {
      if (!ticking) { ticking = true; window.requestAnimationFrame(updateToTop); }
    }, { passive: true });
    updateToTop();
    toTop.addEventListener('click', function () {
      window.scrollTo({ top: 0, behavior: reduceMotion ? 'auto' : 'smooth' });
      var brand = doc.querySelector('.brand');
      if (brand) { try { brand.focus({ preventScroll: true }); } catch (err) {} }
    });
  }

  /* ---------- Copy buttons ---------- */
  var copyBtns = doc.querySelectorAll('.copy-btn');
  for (var cb = 0; cb < copyBtns.length; cb++) {
    (function (btn) {
      btn.addEventListener('click', function () {
        var block = btn.closest('.code-block');
        var codeEl = block ? block.querySelector('pre code, pre') : null;
        if (!codeEl) return;
        var text = codeEl.innerText || codeEl.textContent || '';
        var done = function () {
          btn.textContent = t('copied');
          btn.classList.add('is-done');
          window.setTimeout(function () {
            btn.textContent = t('copy');
            btn.classList.remove('is-done');
          }, 1600);
        };
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(done, function () { fallbackCopy(text, done); });
        } else {
          fallbackCopy(text, done);
        }
      });
    })(copyBtns[cb]);
  }
  function fallbackCopy(text, done) {
    try {
      var ta = doc.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      doc.body.appendChild(ta);
      ta.select();
      doc.execCommand('copy');
      doc.body.removeChild(ta);
      done();
    } catch (err) { /* clipboard unavailable: no-op */ }
  }

  /* ---------- Scroll reveal ---------- */
  var revealEls = doc.querySelectorAll('[data-reveal]');
  if (revealEls.length && 'IntersectionObserver' in window && !reduceMotion) {
    html.classList.add('reveal-init');
    var io = new IntersectionObserver(function (entries) {
      for (var j = 0; j < entries.length; j++) {
        if (entries[j].isIntersecting) {
          entries[j].target.classList.add('is-in');
          io.unobserve(entries[j].target);
        }
      }
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.06 });
    for (var re = 0; re < revealEls.length; re++) io.observe(revealEls[re]);
  }

  /* ---------- Footer year ---------- */
  var yearEls = doc.querySelectorAll('[data-year]');
  for (var y = 0; y < yearEls.length; y++) yearEls[y].textContent = String(new Date().getFullYear());

  /* ---------- External links safety ---------- */
  var blanks = doc.querySelectorAll('a[target="_blank"]');
  for (var b = 0; b < blanks.length; b++) {
    var rel = blanks[b].getAttribute('rel') || '';
    if (rel.indexOf('noopener') === -1) blanks[b].setAttribute('rel', (rel + ' noopener noreferrer').trim());
  }
})();

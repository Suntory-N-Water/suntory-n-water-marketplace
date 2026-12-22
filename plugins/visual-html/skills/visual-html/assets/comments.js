(() => {
  // file:// で開かれた場合はサーバーが無いためコメント機能・自動リロードを有効化しない
  if (location.protocol !== 'http:' && location.protocol !== 'https:') {
    return;
  }
  if (location.hostname !== '127.0.0.1' && location.hostname !== 'localhost') {
    return;
  }

  const main = document.getElementById('main');
  if (!main) {
    return;
  }

  const CONTEXT_LENGTH = 32;
  const POLL_INTERVAL_MS = 1500;
  const PANEL_PREF_KEY = 'vh-comments-panel-open';
  const docPath = decodeURIComponent(location.pathname.replace(/^\//, ''));
  const docQuery = `doc=${encodeURIComponent(docPath)}`;

  let annotations = [];
  let showResolved = false;
  let activeId = null;
  let pendingSelector = null;
  let editingId = null;
  let knownMtime = null;
  let knownCommentsMtime = null;
  let reloadPending = false;
  let panelOpen = false;
  let userToggledPanel = false;

  // トグルボタンをヘッダー右側（無ければ本文上部ツールバー）に配置する
  const toggleBtn = document.createElement('button');
  toggleBtn.type = 'button';
  toggleBtn.className = 'vh-toggle-btn';
  toggleBtn.setAttribute('aria-controls', 'vh-comment-panel');
  toggleBtn.setAttribute('aria-expanded', 'false');
  toggleBtn.innerHTML =
    'コメント <span class="vh-toggle-badge" data-count="0">0</span>';
  const badge = toggleBtn.querySelector('.vh-toggle-badge');

  const headerInner = document.querySelector('.site-header__inner');
  if (headerInner) {
    const rightGroup = document.createElement('div');
    rightGroup.className = 'vh-header-right';
    const metaEl = headerInner.querySelector('.site-header__meta');
    if (metaEl) {
      rightGroup.append(metaEl);
    }
    rightGroup.append(toggleBtn);
    headerInner.append(rightGroup);
  } else {
    const toolbar = document.createElement('div');
    toolbar.className = 'vh-toolbar';
    toolbar.append(toggleBtn);
    main.parentNode?.insertBefore(toolbar, main);
  }

  // 本文とコメントパネルを横並びにするラッパーを構築する
  const layout = document.createElement('div');
  layout.className = 'vh-layout';
  main.parentNode?.insertBefore(layout, main);
  layout.append(main);

  const panel = document.createElement('aside');
  panel.id = 'vh-comment-panel';
  panel.className = 'vh-panel';
  panel.setAttribute('aria-label', 'コメント一覧');
  panel.innerHTML = `
    <div class="vh-panel__header">
      <h2 class="vh-panel__title">コメント</h2>
      <button type="button" class="vh-panel__close">閉じる</button>
    </div>
    <div class="vh-panel__body"></div>
    <div class="vh-panel__footer">
      <label><input type="checkbox" class="vh-show-resolved"> 解決済みも表示</label>
      <span class="vh-status"></span>
    </div>
  `;
  layout.append(panel);

  const panelBody = panel.querySelector('.vh-panel__body');
  const panelClose = panel.querySelector('.vh-panel__close');
  const showResolvedCheckbox = panel.querySelector('.vh-show-resolved');
  const statusSpan = panel.querySelector('.vh-status');

  const selBtn = document.createElement('button');
  selBtn.type = 'button';
  selBtn.className = 'vh-sel-btn';
  selBtn.hidden = true;
  selBtn.textContent = 'コメント';

  const popover = document.createElement('div');
  popover.className = 'vh-popover';
  popover.hidden = true;
  popover.innerHTML = `
    <p class="vh-popover__quote"></p>
    <textarea class="vh-textarea" placeholder="コメント"></textarea>
    <div class="vh-popover__actions">
      <div class="vh-popover__buttons">
        <button type="button" class="vh-btn vh-popover__cancel">キャンセル</button>
        <button type="button" class="vh-btn vh-btn--primary vh-popover__save">保存</button>
      </div>
    </div>
  `;
  const popQuote = popover.querySelector('.vh-popover__quote');
  const popInput = popover.querySelector('.vh-textarea');
  const popCancel = popover.querySelector('.vh-popover__cancel');
  const popSave = popover.querySelector('.vh-popover__save');

  const reloadBanner = document.createElement('div');
  reloadBanner.className = 'vh-reload-banner';
  reloadBanner.hidden = true;
  reloadBanner.innerHTML = `
    <span>更新あり</span>
    <button type="button" class="vh-btn vh-btn--primary vh-reload-now">再読み込み</button>
  `;
  reloadBanner
    .querySelector('.vh-reload-now')
    .addEventListener('click', () => location.reload());

  document.body.append(selBtn, popover, reloadBanner);

  function setPanelOpen(open, persist) {
    panelOpen = open;
    document.body.dataset.vhComments = open ? 'open' : 'closed';
    toggleBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (persist) {
      userToggledPanel = true;
      try {
        localStorage.setItem(PANEL_PREF_KEY, open ? '1' : '0');
      } catch {
        // localStorage が使えない環境は無視する
      }
    }
  }

  // 保存済みの開閉状態があれば復元する（初回は閉じた状態）
  try {
    const saved = localStorage.getItem(PANEL_PREF_KEY);
    if (saved === '1' || saved === '0') {
      userToggledPanel = true;
      setPanelOpen(saved === '1', false);
    } else {
      setPanelOpen(false, false);
    }
  } catch {
    setPanelOpen(false, false);
  }

  function setStatus(text) {
    statusSpan.textContent = text;
  }

  function isUserTyping() {
    if (!popover.hidden || editingId !== null) {
      return true;
    }
    const el = document.activeElement;
    return el && (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT');
  }

  function collectTextNodes(root) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const nodes = [];
    let current = walker.nextNode();
    while (current !== null) {
      nodes.push(current);
      current = walker.nextNode();
    }
    return nodes;
  }

  function mainText() {
    return collectTextNodes(main)
      .map((n) => n.data)
      .join('');
  }

  function nearestSectionHeading(node) {
    const el = node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement;
    if (!el) {
      return '';
    }
    const sec = el.closest('section');
    if (!sec) {
      return '';
    }
    const h = sec.querySelector('h2');
    return h ? (h.textContent || '').trim() : '';
  }

  function selectorFromSelection() {
    const selection = window.getSelection();
    if (!selection || selection.isCollapsed || selection.rangeCount === 0) {
      return null;
    }
    const range = selection.getRangeAt(0);
    if (
      !main.contains(range.startContainer) ||
      !main.contains(range.endContainer)
    ) {
      return null;
    }
    const exact = range.toString();
    if (exact.trim() === '') {
      return null;
    }
    const preRange = document.createRange();
    preRange.selectNodeContents(main);
    preRange.setEnd(range.startContainer, range.startOffset);
    const start = preRange.toString().length;
    const full = mainText();
    return {
      exact,
      prefix: full.slice(Math.max(0, start - CONTEXT_LENGTH), start),
      suffix: full.slice(
        start + exact.length,
        start + exact.length + CONTEXT_LENGTH,
      ),
      section: nearestSectionHeading(range.startContainer),
      rect: range.getBoundingClientRect(),
    };
  }

  function commonPrefixLen(a, b) {
    let i = 0;
    while (i < a.length && i < b.length && a[i] === b[i]) {
      i++;
    }
    return i;
  }

  function commonSuffixLen(a, b) {
    let i = 0;
    while (
      i < a.length &&
      i < b.length &&
      a[a.length - 1 - i] === b[b.length - 1 - i]
    ) {
      i++;
    }
    return i;
  }

  function locateAnnotation(ann, fullText) {
    const candidates = [];
    let idx = fullText.indexOf(ann.exact);
    while (idx !== -1) {
      candidates.push(idx);
      idx = fullText.indexOf(ann.exact, idx + 1);
    }
    if (candidates.length === 0) {
      return -1;
    }
    if (candidates.length === 1) {
      return candidates[0];
    }
    let best = candidates[0];
    let bestScore = -1;
    const pre = ann.prefix || '';
    const suf = ann.suffix || '';
    for (const c of candidates) {
      const p = fullText.slice(Math.max(0, c - pre.length), c);
      const s = fullText.slice(
        c + ann.exact.length,
        c + ann.exact.length + suf.length,
      );
      const score = commonSuffixLen(p, pre) + commonPrefixLen(s, suf);
      if (score > bestScore) {
        bestScore = score;
        best = c;
      }
    }
    return best;
  }

  function clearHighlights() {
    const marks = Array.from(main.querySelectorAll('mark.vh-highlight'));
    for (const mark of marks) {
      const parent = mark.parentNode;
      if (!parent) {
        continue;
      }
      while (mark.firstChild) {
        parent.insertBefore(mark.firstChild, mark);
      }
      parent.removeChild(mark);
      parent.normalize();
    }
  }

  function applyHighlights() {
    clearHighlights();
    const visible = annotations.filter((a) => showResolved || !a.resolved);
    if (visible.length === 0) {
      return;
    }

    const fullText = mainText();
    const placements = [];
    for (const ann of visible) {
      const start = locateAnnotation(ann, fullText);
      if (start !== -1) {
        placements.push({ ann, start, end: start + ann.exact.length });
      }
    }
    // 後ろから置換して前方オフセットがずれないようにする
    placements.sort((a, b) => b.start - a.start);

    for (const { ann, start, end } of placements) {
      const nodes = collectTextNodes(main);
      let pos = 0;
      const targets = [];
      for (const node of nodes) {
        const nextPos = pos + node.data.length;
        if (nextPos > start && pos < end) {
          targets.push({
            node,
            s: Math.max(0, start - pos),
            e: Math.min(node.data.length, end - pos),
          });
        }
        pos = nextPos;
      }
      for (let i = targets.length - 1; i >= 0; i--) {
        const { node, s, e } = targets[i];
        const parent = node.parentNode;
        if (!parent || parent.closest?.('mark.vh-highlight')) {
          continue;
        }
        const before = node.data.slice(0, s);
        const mid = node.data.slice(s, e);
        const after = node.data.slice(e);
        const mark = document.createElement('mark');
        mark.className = 'vh-highlight';
        if (ann.resolved) {
          mark.classList.add('vh-highlight--resolved');
        }
        if (ann.id === activeId) {
          mark.classList.add('vh-highlight--active');
        }
        mark.dataset.commentId = ann.id;
        mark.textContent = mid;
        mark.addEventListener('click', (ev) => {
          ev.stopPropagation();
          focusComment(ann.id, true);
        });
        const frag = document.createDocumentFragment();
        if (before) {
          frag.append(document.createTextNode(before));
        }
        frag.append(mark);
        if (after) {
          frag.append(document.createTextNode(after));
        }
        parent.replaceChild(frag, node);
      }
    }
  }

  function focusComment(id, openPanel) {
    activeId = id;
    if (openPanel) {
      setPanelOpen(true, true);
    }
    render();
    const item = panelBody.querySelector(`[data-item-id="${CSS.escape(id)}"]`);
    if (item) {
      item.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  }

  function scrollToHighlight(id) {
    activeId = id;
    render();
    const mark = main.querySelector(
      `mark.vh-highlight[data-comment-id="${CSS.escape(id)}"]`,
    );
    if (mark) {
      mark.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }

  function renderPanel() {
    const unresolvedCount = annotations.filter((a) => !a.resolved).length;
    badge.textContent = String(unresolvedCount);
    badge.dataset.count = String(unresolvedCount);

    // ユーザーが手動で閉じていなければ、未対応コメントがあるときだけ自動で開く
    if (!userToggledPanel && unresolvedCount > 0 && !panelOpen) {
      setPanelOpen(true, false);
    }

    const list = annotations.filter((a) => showResolved || !a.resolved);
    panelBody.innerHTML = '';
    if (list.length === 0) {
      const p = document.createElement('p');
      p.className = 'vh-panel__empty';
      p.textContent = 'コメントなし';
      panelBody.append(p);
      return;
    }

    for (const ann of list) {
      const card = document.createElement('div');
      card.className = 'vh-comment-item';
      if (ann.resolved) {
        card.classList.add('vh-comment-item--resolved');
      }
      if (ann.id === activeId) {
        card.classList.add('vh-comment-item--active');
      }
      card.dataset.itemId = ann.id;

      if (ann.section) {
        const sec = document.createElement('p');
        sec.className = 'vh-comment-section';
        sec.textContent = ann.section;
        card.append(sec);
      }

      const quote = document.createElement('p');
      quote.className = 'vh-comment-quote';
      quote.textContent =
        ann.exact.length > 100 ? `${ann.exact.slice(0, 100)}…` : ann.exact;
      quote.title = '本文の該当箇所へ移動';
      quote.addEventListener('click', () => scrollToHighlight(ann.id));
      card.append(quote);

      if (editingId === ann.id) {
        const ta = document.createElement('textarea');
        ta.className = 'vh-textarea';
        ta.value = ann.comment;
        const actions = document.createElement('div');
        actions.className = 'vh-comment-actions';
        const cancelBtn = document.createElement('button');
        cancelBtn.type = 'button';
        cancelBtn.className = 'vh-btn';
        cancelBtn.textContent = 'キャンセル';
        cancelBtn.addEventListener('click', () => {
          editingId = null;
          renderPanel();
        });
        const saveBtn = document.createElement('button');
        saveBtn.type = 'button';
        saveBtn.className = 'vh-btn vh-btn--primary';
        saveBtn.textContent = '保存';
        saveBtn.addEventListener('click', async () => {
          const text = ta.value.trim();
          if (!text) {
            return;
          }
          await updateComment(ann.id, text);
          editingId = null;
          await loadComments();
        });
        actions.append(cancelBtn, saveBtn);
        card.append(ta, actions);
      } else {
        const text = document.createElement('p');
        text.className = 'vh-comment-text';
        text.textContent = ann.comment;
        card.append(text);

        const actions = document.createElement('div');
        actions.className = 'vh-comment-actions';
        const editBtn = document.createElement('button');
        editBtn.type = 'button';
        editBtn.className = 'vh-btn';
        editBtn.textContent = '編集';
        editBtn.addEventListener('click', () => {
          editingId = ann.id;
          renderPanel();
        });
        const delBtn = document.createElement('button');
        delBtn.type = 'button';
        delBtn.className = 'vh-btn vh-btn--danger';
        delBtn.textContent = '削除';
        delBtn.addEventListener('click', async () => {
          await deleteComment(ann.id);
          await loadComments();
        });
        actions.append(editBtn, delBtn);
        card.append(actions);
      }

      panelBody.append(card);
    }
  }

  function render() {
    applyHighlights();
    renderPanel();
  }

  async function loadComments() {
    try {
      const res = await fetch(`/api/comments?${docQuery}`, {
        cache: 'no-store',
      });
      if (!res.ok) {
        return;
      }
      const data = await res.json();
      annotations = Array.isArray(data.annotations) ? data.annotations : [];
      render();
    } catch {
      setStatus('サーバー接続エラー');
    }
  }

  async function createComment(selector, commentText) {
    const res = await fetch(`/api/comments?${docQuery}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        exact: selector.exact,
        prefix: selector.prefix,
        suffix: selector.suffix,
        section: selector.section,
        comment: commentText,
      }),
    });
    if (res.ok) {
      const created = await res.json();
      activeId = created.id;
      setStatus('');
    } else {
      setStatus('保存に失敗しました');
    }
  }

  async function updateComment(id, commentText) {
    const res = await fetch(
      `/api/comments?${docQuery}&id=${encodeURIComponent(id)}`,
      {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ comment: commentText }),
      },
    );
    setStatus(res.ok ? '' : '更新に失敗しました');
  }

  async function deleteComment(id) {
    const res = await fetch(
      `/api/comments?${docQuery}&id=${encodeURIComponent(id)}`,
      {
        method: 'DELETE',
      },
    );
    if (activeId === id) {
      activeId = null;
    }
    setStatus(res.ok ? '' : '削除に失敗しました');
  }

  function hideSelectionUi() {
    selBtn.hidden = true;
    popover.hidden = true;
    pendingSelector = null;
  }

  function openPopover(selector) {
    pendingSelector = selector;
    selBtn.hidden = true;
    popQuote.textContent =
      selector.exact.length > 100
        ? `${selector.exact.slice(0, 100)}…`
        : selector.exact;
    popInput.value = '';
    const top = Math.max(12, window.scrollY + selector.rect.bottom + 8);
    const left = Math.max(
      16,
      Math.min(window.innerWidth - 400, window.scrollX + selector.rect.left),
    );
    popover.style.top = `${top}px`;
    popover.style.left = `${left}px`;
    popover.hidden = false;
    popInput.focus();
  }

  async function submitPopover() {
    if (!pendingSelector) {
      return;
    }
    const text = popInput.value.trim();
    if (!text) {
      return;
    }
    const sel = pendingSelector;
    hideSelectionUi();
    window.getSelection()?.removeAllRanges();
    await createComment(sel, text);
    setPanelOpen(true, true);
    await loadComments();
  }

  document.addEventListener('mouseup', (ev) => {
    if (
      popover.contains(ev.target) ||
      selBtn.contains(ev.target) ||
      panel.contains(ev.target)
    ) {
      return;
    }
    const sel = selectorFromSelection();
    if (!sel) {
      selBtn.hidden = true;
      return;
    }
    pendingSelector = sel;
    // 選択範囲の下に配置して上の見出しや行に被らないようにする
    const top = Math.max(8, window.scrollY + sel.rect.bottom + 8);
    const left = Math.max(
      16,
      Math.min(window.innerWidth - 180, window.scrollX + sel.rect.left),
    );
    selBtn.style.top = `${top}px`;
    selBtn.style.left = `${left}px`;
    selBtn.hidden = false;
  });

  document.addEventListener('mousedown', (ev) => {
    if (
      !popover.hidden &&
      !popover.contains(ev.target) &&
      !selBtn.contains(ev.target)
    ) {
      hideSelectionUi();
    }
    if (!selBtn.hidden && !selBtn.contains(ev.target)) {
      selBtn.hidden = true;
    }
  });

  selBtn.addEventListener('click', () => {
    if (pendingSelector) {
      openPopover(pendingSelector);
    }
  });

  popCancel.addEventListener('click', hideSelectionUi);
  popSave.addEventListener('click', submitPopover);
  popInput.addEventListener('keydown', (ev) => {
    if ((ev.metaKey || ev.ctrlKey) && ev.key === 'Enter') {
      ev.preventDefault();
      submitPopover();
    } else if (ev.key === 'Escape') {
      ev.preventDefault();
      hideSelectionUi();
    }
  });

  toggleBtn.addEventListener('click', () => {
    setPanelOpen(!panelOpen, true);
  });
  panelClose.addEventListener('click', () => {
    setPanelOpen(false, true);
  });
  showResolvedCheckbox.addEventListener('change', () => {
    showResolved = showResolvedCheckbox.checked;
    render();
  });

  // 自動リロード: ファイル更新を軽量ポーリングで検知する
  async function checkVersion() {
    if (document.hidden) {
      return;
    }
    try {
      const res = await fetch(`/api/version?${docQuery}`, {
        cache: 'no-store',
      });
      if (!res.ok) {
        return;
      }
      const data = await res.json();
      if (knownMtime === null) {
        knownMtime = data.mtime;
        knownCommentsMtime = data.commentsMtime ?? '';
        return;
      }
      if (data.mtime !== knownMtime) {
        if (isUserTyping()) {
          reloadPending = true;
          reloadBanner.hidden = false;
        } else {
          location.reload();
        }
        return;
      }
      const nextCommentsMtime = data.commentsMtime ?? '';
      if (nextCommentsMtime !== knownCommentsMtime) {
        knownCommentsMtime = nextCommentsMtime;
        if (!isUserTyping()) {
          await loadComments();
        }
      }
    } catch {
      // サーバー停止中などは無視して次回に再試行する
    }
  }

  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && reloadPending && !isUserTyping()) {
      location.reload();
    }
  });

  loadComments();
  checkVersion();
  setInterval(checkVersion, POLL_INTERVAL_MS);
})();

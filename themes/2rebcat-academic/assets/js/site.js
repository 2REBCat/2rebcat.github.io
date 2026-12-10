(() => {
  'use strict';

  const header = document.querySelector('[data-site-header]');
  const searchPanel = document.querySelector('[data-search-panel]');
  const translateMenu = document.querySelector('[data-translate-menu]');

  const isOpen = (el) => el && !el.hidden;

  /* ---------- 헤더: 아래로 스크롤하면 숨기고, 위로 올리면 보이기 ---------- */
  if (header) {
    let lastY = window.scrollY;
    let ticking = false;
    const update = () => {
      const y = window.scrollY;
      const goingDown = y > lastY;
      const busy = isOpen(searchPanel) || isOpen(translateMenu);
      header.classList.toggle('is-hidden', goingDown && y > 240 && !busy);
      lastY = y;
      ticking = false;
    };
    window.addEventListener('scroll', () => {
      if (!ticking) {
        window.requestAnimationFrame(update);
        ticking = true;
      }
    }, { passive: true });
    header.addEventListener('focusin', () => header.classList.remove('is-hidden'));
  }

  /* ---------- 검색 ---------- */
  const searchInput = document.querySelector('[data-search-input]');
  const searchList = document.querySelector('[data-search-list]');
  const searchStatus = document.querySelector('[data-search-status]');
  const searchMore = document.querySelector('[data-search-more]');
  const searchOpeners = document.querySelectorAll('[data-search-open]');
  const PAGE_SIZE = 8;
  const DEFAULT_STATUS = searchStatus ? searchStatus.innerHTML : '';
  let index = null;
  let indexPromise = null;
  let results = [];
  let shown = 0;
  let active = -1;
  let lastOpener = null;

  const escapeHtml = (value) => String(value || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');

  const escapeRegExp = (value) => value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const normalize = (value) => String(value || '').toLowerCase().replace(/\s+/g, ' ').trim();

  const loadIndex = () => {
    if (index) return Promise.resolve(index);
    if (!indexPromise) {
      const indexUrl = (searchPanel && searchPanel.dataset.index) || '/index.json';
      indexPromise = fetch(indexUrl, { headers: { Accept: 'application/json' } })
        .then((res) => {
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
          return res.json();
        })
        .then((data) => {
          index = data.map((item) => ({
            ...item,
            _title: normalize(item.title),
            _summary: normalize(item.summary),
            _content: normalize(item.content),
            _section: normalize(item.section),
          }));
          return index;
        })
        .catch((error) => {
          indexPromise = null;
          throw error;
        });
    }
    return indexPromise;
  };

  const highlight = (text, tokens) => {
    if (!tokens.length) return escapeHtml(text);
    const pattern = new RegExp(`(${tokens.map(escapeRegExp).join('|')})`, 'gi');
    return String(text).split(pattern).map((part, i) => (i % 2 === 1 ? `<mark>${escapeHtml(part)}</mark>` : escapeHtml(part))).join('');
  };

  const excerpt = (item, tokens) => {
    const source = (item.content || item.summary || '').replace(/\s+/g, ' ').trim();
    const chars = Array.from(source);
    const lower = source.toLowerCase();
    let at = -1;
    for (const token of tokens) {
      const found = lower.indexOf(token);
      if (found !== -1 && (at === -1 || found < at)) at = found;
    }
    if (at === -1 || (item.summary && tokens.some((t) => item._summary.includes(t)))) {
      return item.summary || chars.slice(0, 70).join('');
    }
    const charIndex = Array.from(source.slice(0, at)).length;
    const start = Math.max(0, charIndex - 30);
    const end = Math.min(chars.length, charIndex + 60);
    return `${start > 0 ? '…' : ''}${chars.slice(start, end).join('')}${end < chars.length ? '…' : ''}`;
  };

  const setActive = (next) => {
    const items = searchList.querySelectorAll('[role="option"]');
    if (!items.length) {
      active = -1;
      searchInput.removeAttribute('aria-activedescendant');
      return;
    }
    active = (next + items.length) % items.length;
    items.forEach((el, i) => el.setAttribute('aria-selected', i === active ? 'true' : 'false'));
    const current = items[active];
    searchInput.setAttribute('aria-activedescendant', current.id);
    current.scrollIntoView({ block: 'nearest' });
  };

  const renderResults = (tokens) => {
    const visible = results.slice(0, shown);
    searchList.innerHTML = visible.map((item, i) => {
      const meta = [item.section, item.date].filter(Boolean).map(escapeHtml).join(' · ');
      return `<li><a class="search-result" role="option" id="search-option-${i}" aria-selected="false" href="${escapeHtml(item.url)}">`
        + `<strong>${highlight(item.title, tokens)}</strong>`
        + `<span class="search-meta">${meta}</span>`
        + `<span class="search-excerpt">${highlight(excerpt(item, tokens), tokens)}</span>`
        + '</a></li>';
    }).join('');
    const rest = results.length - shown;
    searchMore.hidden = rest <= 0;
    if (rest > 0) searchMore.textContent = `결과 ${rest}개 더 보기`;
    searchInput.setAttribute('aria-expanded', visible.length ? 'true' : 'false');
    active = -1;
  };

  const runSearch = async () => {
    const query = normalize(searchInput.value);
    if (!query) {
      results = [];
      searchList.innerHTML = '';
      searchMore.hidden = true;
      searchStatus.innerHTML = DEFAULT_STATUS;
      searchInput.setAttribute('aria-expanded', 'false');
      return;
    }
    let data;
    try {
      data = await loadIndex();
    } catch (error) {
      searchStatus.textContent = '검색 목록을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.';
      return;
    }
    if (normalize(searchInput.value) !== query) return;
    const tokens = query.split(' ').filter(Boolean);
    results = data
      .map((item) => {
        let score = 0;
        for (const t of tokens) {
          const inTitle = item._title.includes(t);
          const inSummary = item._summary.includes(t);
          const inContent = item._content.includes(t) || item._section.includes(t);
          if (!inTitle && !inSummary && !inContent) return null;
          score += (inTitle ? 6 : 0) + (inSummary ? 3 : 0) + (inContent ? 1 : 0);
        }
        return { item, score };
      })
      .filter(Boolean)
      .sort((a, b) => b.score - a.score)
      .map((r) => r.item);
    shown = Math.min(PAGE_SIZE, results.length);
    searchStatus.textContent = results.length
      ? `${results.length}개의 결과 · Enter로 첫 결과 열기`
      : '검색 결과가 없습니다. 다른 낱말로 검색해 보세요.';
    renderResults(tokens);
  };

  const openSearch = (opener) => {
    if (!searchPanel) return;
    closeTranslate();
    lastOpener = opener || null;
    searchPanel.hidden = false;
    searchOpeners.forEach((btn) => btn.setAttribute('aria-expanded', 'true'));
    if (header) header.classList.remove('is-hidden');
    searchInput.focus();
    searchInput.select();
    loadIndex().catch(() => {});
  };

  const closeSearch = (restoreFocus = true) => {
    if (!isOpen(searchPanel)) return;
    searchPanel.hidden = true;
    searchOpeners.forEach((btn) => btn.setAttribute('aria-expanded', 'false'));
    if (restoreFocus && lastOpener) lastOpener.focus();
  };

  if (searchPanel && searchInput) {
    searchOpeners.forEach((btn) => btn.addEventListener('click', () => {
      if (isOpen(searchPanel) && header && header.contains(btn)) closeSearch();
      else {
        if (!header || !header.contains(btn)) window.scrollTo({ top: 0 });
        openSearch(btn);
      }
    }));

    let timer;
    searchInput.addEventListener('input', () => {
      clearTimeout(timer);
      timer = setTimeout(runSearch, 80);
    });

    searchInput.addEventListener('keydown', (event) => {
      if (event.key === 'ArrowDown') {
        event.preventDefault();
        setActive(active + 1);
      } else if (event.key === 'ArrowUp') {
        event.preventDefault();
        setActive(active - 1);
      } else if (event.key === 'Enter') {
        const items = searchList.querySelectorAll('[role="option"]');
        const target = items[active >= 0 ? active : 0];
        if (target) {
          event.preventDefault();
          window.location.href = target.href;
        }
      } else if (event.key === 'Escape') {
        event.preventDefault();
        closeSearch();
      }
    });

    searchMore.addEventListener('click', () => {
      shown = results.length;
      renderResults(normalize(searchInput.value).split(' ').filter(Boolean));
      searchInput.focus();
    });

    document.addEventListener('keydown', (event) => {
      if (event.key !== '/' || event.metaKey || event.ctrlKey || event.altKey) return;
      const el = document.activeElement;
      if (el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName))) return;
      event.preventDefault();
      openSearch(document.querySelector('.header-tools [data-search-open]'));
    });

    document.addEventListener('click', (event) => {
      if (!isOpen(searchPanel)) return;
      if (searchPanel.contains(event.target)) return;
      if (event.target.closest && event.target.closest('[data-search-open]')) return;
      closeSearch(false);
    });
  }

  /* ---------- 번역 (Google 번역 웹 프록시) ---------- */
  const translateRoot = document.querySelector('[data-translate-root]');
  const translateToggle = document.querySelector('[data-translate-toggle]');
  const SOURCE = translateRoot ? translateRoot.dataset.source || 'ko' : 'ko';
  const HOST = translateRoot ? translateRoot.dataset.host : '';
  const onProxy = /\.translate\.goog$/.test(location.hostname);
  const PREF_KEY = 'rebcat:translate';
  const DISMISS_KEY = 'rebcat:translate-dismissed';

  const storage = {
    get: (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set: (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* 저장 불가 환경 */ } },
  };

  const proxyUrl = (lang) => {
    const proxyHost = `${HOST.replace(/-/g, '--').replace(/\./g, '-')}.translate.goog`;
    const q = `_x_tr_sl=${SOURCE}&_x_tr_tl=${encodeURIComponent(lang)}&_x_tr_hl=${encodeURIComponent(lang)}&_x_tr_pto=wapp`;
    return `https://${proxyHost}${location.pathname}?${q}${location.hash}`;
  };
  const originalUrl = () => `https://${HOST}${location.pathname}?lang=${SOURCE}${location.hash}`;
  // 구글은 한국에서 URL 방식 페이지 번역(translate.goog)을 막아 두었습니다.
  const inKorea = (() => {
    try { return Intl.DateTimeFormat().resolvedOptions().timeZone === 'Asia/Seoul'; } catch (e) { return false; }
  })();

  function closeTranslate() {
    if (!translateMenu || translateMenu.hidden) return;
    translateMenu.hidden = true;
    translateToggle.setAttribute('aria-expanded', 'false');
  }

  if (translateRoot && translateMenu && translateToggle && HOST) {
    if (inKorea && !onProxy) {
      const note = document.createElement('p');
      note.className = 'translate-note translate-region';
      note.textContent = 'Google blocks this translation in Korea. Please use your browser\'s built-in translate.';
      translateMenu.querySelector('.translate-note')?.after(note);
    }
    translateMenu.querySelectorAll('[data-lang]').forEach((link) => {
      link.href = proxyUrl(link.dataset.lang);
      link.addEventListener('click', () => {
        if (!onProxy && storage.get(PREF_KEY)) storage.set(PREF_KEY, link.dataset.lang);
      });
    });
    const original = translateMenu.querySelector('[data-translate-original]');
    if (onProxy && original) {
      original.hidden = false;
      original.href = originalUrl();
    }
    translateToggle.addEventListener('click', () => {
      const willOpen = translateMenu.hidden;
      closeSearch(false);
      translateMenu.hidden = !willOpen;
      translateToggle.setAttribute('aria-expanded', String(willOpen));
      if (willOpen) {
        const first = translateMenu.querySelector('a:not([hidden])');
        first && first.focus();
      }
    });
    translateMenu.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        closeTranslate();
        translateToggle.focus();
      }
    });
    document.addEventListener('click', (event) => {
      if (!translateRoot.contains(event.target)) closeTranslate();
    });
  }

  // 한국어가 아닌 브라우저로 들어온 독자에게 번역을 권합니다.
  const BANNER_TEXT = {
    en: ['This blog is written in Korean.', 'Read in English', 'Always translate', 'Not now'],
    ja: ['このブログは韓国語で書かれています。', '日本語で読む', '常に翻訳', '閉じる'],
    'zh-CN': ['本博客以韩语撰写。', '用简体中文阅读', '始终翻译', '关闭'],
    'zh-TW': ['本部落格以韓文撰寫。', '以繁體中文閱讀', '一律翻譯', '關閉'],
    es: ['Este blog está escrito en coreano.', 'Leer en español', 'Traducir siempre', 'Ahora no'],
    fr: ['Ce blog est rédigé en coréen.', 'Lire en français', 'Toujours traduire', 'Plus tard'],
    de: ['Dieser Blog ist auf Koreanisch geschrieben.', 'Auf Deutsch lesen', 'Immer übersetzen', 'Nicht jetzt'],
    pt: ['Este blog é escrito em coreano.', 'Ler em português', 'Sempre traduzir', 'Agora não'],
    vi: ['Blog này được viết bằng tiếng Hàn.', 'Đọc bằng tiếng Việt', 'Luôn dịch', 'Để sau'],
    id: ['Blog ini ditulis dalam bahasa Korea.', 'Baca dalam bahasa Indonesia', 'Selalu terjemahkan', 'Nanti saja'],
  };

  const readerLanguage = () => {
    const raw = (navigator.languages && navigator.languages[0]) || navigator.language || '';
    const lang = raw.toLowerCase();
    if (!lang || lang.startsWith(SOURCE)) return null;
    if (lang.startsWith('zh')) return /(tw|hk|mo|hant)/.test(lang) ? 'zh-TW' : 'zh-CN';
    return lang.split('-')[0];
  };

  const showBanner = () => {
    if (!HOST || onProxy) return;
    const testing = new URLSearchParams(location.search).has('translate-test');
    if (location.hostname !== HOST && !testing) return;
    if (!testing && (storage.get(DISMISS_KEY) || storage.get(PREF_KEY) || inKorea)) return;
    const lang = testing ? (new URLSearchParams(location.search).get('translate-test') || 'en') : readerLanguage();
    if (!lang) return;
    const text = BANNER_TEXT[lang] || BANNER_TEXT.en;
    const banner = document.createElement('div');
    banner.className = 'translate-banner';
    banner.setAttribute('role', 'region');
    banner.setAttribute('aria-label', 'Translation');
    banner.lang = BANNER_TEXT[lang] ? lang : 'en';
    banner.innerHTML = `<p>${escapeHtml(text[0])}<small>Google Translate</small></p>`
      + `<button type="button" data-primary>${escapeHtml(text[1])}</button>`
      + `<button type="button" data-always>${escapeHtml(text[2])}</button>`
      + `<button type="button" data-dismiss>${escapeHtml(text[3])}</button>`;
    banner.querySelector('[data-primary]').addEventListener('click', () => { window.location.href = proxyUrl(lang); });
    banner.querySelector('[data-always]').addEventListener('click', () => {
      storage.set(PREF_KEY, lang);
      window.location.href = proxyUrl(lang);
    });
    banner.querySelector('[data-dismiss]').addEventListener('click', () => {
      storage.set(DISMISS_KEY, '1');
      banner.remove();
    });
    document.body.appendChild(banner);
  };
  showBanner();

  /* ---------- 코드 블록: 언어 표시 + 복사 ---------- */
  const copyText = async (text) => {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return;
    }
    const area = document.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.appendChild(area);
    area.select();
    document.execCommand('copy');
    area.remove();
  };

  document.querySelectorAll('.prose .highlight').forEach((block) => {
    const pre = block.querySelector('pre');
    const code = block.querySelector('pre code');
    if (!pre || !code) return;
    const tools = document.createElement('div');
    tools.className = 'code-tools';
    const label = document.createElement('span');
    label.textContent = code.dataset.lang || 'code';
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'code-copy';
    button.textContent = '복사';
    button.setAttribute('aria-label', `${label.textContent} 코드 복사`);
    button.addEventListener('click', async () => {
      try {
        await copyText(code.innerText.replace(/\n$/, ''));
        button.textContent = '복사됨';
      } catch (e) {
        button.textContent = '복사 실패';
      }
      setTimeout(() => { button.textContent = '복사'; }, 1800);
    });
    tools.append(label, button);
    block.insertBefore(tools, pre);
  });

  /* ---------- 공유 ---------- */
  const share = document.querySelector('[data-share]');
  if (share) {
    const status = share.querySelector('[data-share-status]');
    const url = share.dataset.url;
    const nativeButton = share.querySelector('[data-share-native]');
    if (navigator.share && nativeButton) {
      nativeButton.hidden = false;
      nativeButton.addEventListener('click', () => {
        navigator.share({ title: share.dataset.title, url }).catch(() => {});
      });
    }
    const copyButton = share.querySelector('[data-copy-link]');
    copyButton && copyButton.addEventListener('click', async () => {
      try {
        await copyText(url);
        status.textContent = '링크를 복사했습니다.';
      } catch (e) {
        status.textContent = '복사하지 못했습니다. 주소창의 링크를 이용해 주세요.';
      }
      setTimeout(() => { status.textContent = ''; }, 2500);
    });
  }
})();

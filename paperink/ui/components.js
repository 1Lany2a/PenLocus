(() => {
  'use strict';

  const motionReduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

  function setHistoryStart(list) {
    const cards = list.children.length;
    const columns = Number(getComputedStyle(list).getPropertyValue('--pv-columns')) || 1;
    const first = cards ? columns - ((cards - 1) % columns) : 1;
    list.style.setProperty('--pv-start', first);
  }

  function mountHistory(list) {
    let previous = new Map();
    function positionCards(animate) {
      setHistoryStart(list);
      const next = new Map();
      for (const item of list.children) {
        const current = { x: item.offsetLeft, y: item.offsetTop };
        const old = previous.get(item);
        next.set(item, current);
        if (!animate || motionReduced() || !item.animate) continue;
        const dx = old ? old.x - current.x : 24;
        const dy = old ? old.y - current.y : 0;
        if (dx || dy) {
          item.animate([
            { transform: 'translate(' + dx + 'px,' + dy + 'px)', opacity: old ? 1 : 0 },
            { transform: 'none', opacity: 1 }
          ], { duration: 220, easing: 'cubic-bezier(.2,.7,.3,1)' });
        }
      }
      previous = next;
    }
    const observer = new ResizeObserver(() => positionCards(false));
    observer.observe(list);
    positionCards(false);
    return {
      update: () => positionCards(true),
      disconnect: () => observer.disconnect(),
    };
  }
  function playSignal(rail, tone = 'explicit') {
    if (motionReduced() || !rail.animate) return;
    const wave = document.createElement('i');
    wave.className = 'pv-signal-wave';
    wave.dataset.tone = tone;
    wave.setAttribute('aria-hidden', 'true');
    rail.append(wave);
    const time = getComputedStyle(rail).getPropertyValue('--pv-time-signal').trim();
    const duration = parseFloat(time) * (time.endsWith('ms') ? 1 : 1000);
    const animation = wave.animate([
      { transform: 'scaleX(0)', opacity: 1 },
      { transform: 'scaleX(1)', opacity: 1, offset: .64 },
      { transform: 'scaleX(1)', opacity: 0 },
    ], { duration: Number.isFinite(duration) ? duration : 680, easing: 'linear' });
    animation.finished.then(() => wave.remove(), () => wave.remove());
  }

  function mountTooltips(root) {
    const tip = document.createElement('div');
    tip.className = 'pv-tip';
    tip.setAttribute('aria-hidden', 'true');
    tip.hidden = true;
    let active = null;
    const hide = () => {
      active = null;
      tip.hidden = true;
    };
    function show(event) {
      const target = event.target.closest('[data-pv-tip]');
      if (!target || target === active || !target.getClientRects().length) return;
      active = target;
      (target.closest('dialog') || root).append(tip);
      tip.textContent = target.dataset.pvTip;
      tip.hidden = false;
      const targetRect = target.getBoundingClientRect();
      const tipRect = tip.getBoundingClientRect();
      const below = targetRect.bottom + 6;
      tip.style.left = Math.max(8, Math.min(targetRect.left, innerWidth - tipRect.width - 8)) + 'px';
      tip.style.top = (below + tipRect.height < innerHeight ? below : Math.max(8, targetRect.top - tipRect.height - 6)) + 'px';
    }
    const leave = (event) => { if (!active?.contains(event.relatedTarget)) hide(); };
    const bindings = [
      ['focusin', show], ['pointerover', show], ['focusout', leave], ['pointerout', leave],
      ['keydown', hide], ['click', hide], ['scroll', hide, true],
    ];
    for (const [type, handler, capture] of bindings) root.addEventListener(type, handler, capture);
    return () => {
      for (const [type, handler, capture] of bindings) root.removeEventListener(type, handler, capture);
      tip.remove();
    };
  }

  function element(tag, className, ...children) {
    const node = document.createElement(tag);
    node.className = className;
    node.append(...children.filter(child => child != null));
    return node;
  }

  function button(label, onClick) {
    const node = element('button', 'pv-button', label);
    node.type = 'button';
    if (onClick) node.addEventListener('click', onClick);
    return node;
  }

  function panel(title, content, actions = []) {
    const head = element('header', 'pv-heading', element('h2', '', title));
    if (actions.length) head.append(element('div', 'pv-tools', ...actions));
    return element('section', 'pv-panel', head, element('div', 'pv-body', content));
  }

  function well(...items) {
    return element('div', 'pv-well', ...items);
  }

  function status(label, state = 'normal') {
    const badge = element('span', 'pv-tag pv-status', label);
    badge.dataset.state = state;
    return badge;
  }

  function card({ title, to, tags = [], state = 'normal', label, preview, onOpen }) {
    const heading = element('span', 'pv-card-title', element('strong', 'pv-party', title));
    if (to) {
      heading.dataset.route = '';
      heading.append('→', element('strong', 'pv-party', to));
    }
    const node = element(onOpen ? 'button' : 'article', 'pv-card', heading);
    node.dataset.state = state;
    if (label || tags.length) {
      const row = element('span', 'pv-tags');
      if (label) row.append(status(label, state));
      for (const text of tags) row.append(element('span', 'pv-tag', text));
      node.append(row);
    }
    if (preview) node.append(element('span', 'pv-preview', preview));
    if (onOpen) {
      node.type = 'button';
      node.addEventListener('click', onOpen);
    }
    return node;
  }

  function disclosure(title, content, open = false) {
    const node = element('details', 'pv-fold pv-section',
      element('summary', '', title), element('div', 'pv-row', content));
    node.open = open;
    return node;
  }

  function select(label, options, value, onChange) {
    const node = element('select', 'pv-select');
    node.setAttribute('aria-label', label);
    for (const option of options) node.add(new Option(option.label, option.value));
    if (value != null) node.value = value;
    if (onChange) node.addEventListener('change', () => onChange(node.value));
    return node;
  }

  function dialog(title, content) {
    const node = element('dialog', 'pv-panel pv-dialog');
    node.setAttribute('aria-label', title);
    const close = button('×', () => node.close());
    close.classList.add('pv-icon-button', 'pv-close');
    close.setAttribute('aria-label', '关闭');
    close.dataset.pvTip = '关闭';
    node.append(element('header', 'pv-heading', element('h2', '', title), close),
      element('div', 'pv-body', content));
    node.addEventListener('click', event => {
      if (event.target !== node) return;
      const rect = node.getBoundingClientRect();
      if (event.clientX < rect.left || event.clientX > rect.right ||
          event.clientY < rect.top || event.clientY > rect.bottom) node.close();
    });
    return node;
  }

  window.PersonalVisual = {
    button, panel, well, status, card, disclosure, select, dialog,
    mountHistory, mountTooltips, playSignal
  };
})();

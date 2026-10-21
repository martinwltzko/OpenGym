/* Native, keyboard-accessible parameter controls. The original number inputs
   remain the source of truth for forms and backend requests. */
(() => {
  'use strict';
  const storageKey = 'opengym.parameter-ranges.v1';
  const definitions = [
    {id:'create-steps', name:'Schritte', group:'Bild erstellen', suggested:50},
    {id:'create-cfg', name:'Prompt-Stärke', group:'Bild erstellen', suggested:3},
    {id:'create-count', name:'Anzahl', group:'Bild erstellen', suggested:1, stepper:true},
    {id:'edit-steps', name:'Schritte', group:'Bild bearbeiten', suggested:25},
    {id:'chat-temperature', name:'Kreativität', group:'Chat', suggested:0.7},
    {id:'audio-duration', name:'Dauer', group:'Audio', suggested:10, unit:'s'},
    {id:'audio-bpm', name:'Tempo', group:'Audio', suggested:120, unit:'BPM'}
  ];
  const controls = new Map();
  const readPreferences = () => {
    try {
      const value = JSON.parse(localStorage.getItem(storageKey) || '{}');
      return value && typeof value === 'object' && !Array.isArray(value) ? value : {};
    } catch { return {}; }
  };
  let preferences = readPreferences();
  const format = value => new Intl.NumberFormat(window.OpenGymI18n?.locale || document.documentElement.lang || 'de-DE', {maximumFractionDigits:3}).format(value);
  const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
  const round = value => Number(value.toFixed(6));
  function limits(input) {
    return {min:Number(input.min), max:Number(input.max), step:Number(input.step) || 1};
  }
  function snapped(value, bounds) {
    return round(clamp(bounds.min + Math.round((value - bounds.min) / bounds.step) * bounds.step, bounds.min, bounds.max));
  }
  function preferredBounds(id, bounds) {
    const saved = preferences[id];
    if (!saved || !Number.isFinite(saved.min) || !Number.isFinite(saved.max)) return bounds;
    const min = snapped(saved.min, bounds), max = snapped(saved.max, bounds);
    return max > min ? {...bounds, min, max} : bounds;
  }
  function refresh(control) {
    const {input, slider, field, minLabel, maxLabel, decrement, increment} = control;
    const bounds = limits(input), value = input.valueAsNumber;
    const valid = Number.isFinite(value) && value >= bounds.min && value <= bounds.max;
    field.classList.toggle('parameter-disabled', input.disabled);
    if (slider) {
      const preferred = preferredBounds(input.id, bounds);
      // Changing a preferred range must never silently change the submitted value.
      const min = control.dragBounds ? clamp(control.dragBounds.min, bounds.min, bounds.max) : valid ? Math.min(preferred.min, value) : preferred.min;
      const max = control.dragBounds ? clamp(control.dragBounds.max, bounds.min, bounds.max) : valid ? Math.max(preferred.max, value) : preferred.max;
      slider.min = String(min); slider.max = String(max); slider.step = String(bounds.step);
      slider.value = String(valid ? value : min);
      slider.disabled = input.disabled;
      slider.setAttribute('aria-valuetext', format(Number(slider.value)) + (control.definition.unit ? ' ' + control.definition.unit : ''));
      slider.style.setProperty('--parameter-fill', ((Number(slider.value) - min) / (max - min) * 100) + '%');
      minLabel.textContent = format(min); maxLabel.textContent = format(max);
    }
    if (decrement) {
      decrement.disabled = input.disabled || (valid && value <= bounds.min);
      increment.disabled = input.disabled || (valid && value >= bounds.max);
    }
    control.reset.disabled = input.disabled;
  }
  function setValue(control, value) {
    control.input.value = String(snapped(value, limits(control.input)));
    control.input.dispatchEvent(new Event('input', {bubbles:true}));
    control.input.dispatchEvent(new Event('change', {bubbles:true}));
  }
  function enhance(definition) {
    const input = document.getElementById(definition.id);
    if (!input || controls.has(input.id)) return;
    const originalLabel = input.closest('label');
    if (!originalLabel) return;
    const field = document.createElement('div');
    field.className = 'parameter-field' + (definition.stepper ? ' parameter-stepper-field' : '');
    if (originalLabel.id) field.id = originalLabel.id;
    field.hidden = originalLabel.hidden;
    const heading = document.createElement('div'); heading.className = 'parameter-heading';
    const label = document.createElement('label'); label.htmlFor = input.id;
    label.id = input.id + '-label'; label.textContent = definition.name;
    const valueWrap = document.createElement('div'); valueWrap.className = 'parameter-value';
    input.classList.add('parameter-number');
    input.required = true;
    input.setAttribute('inputmode', limits(input).step < 1 ? 'decimal' : 'numeric');
    input.setAttribute('aria-label', definition.name + ' – exakter Wert');
    const reset = document.createElement('button'); reset.type = 'button'; reset.className = 'parameter-reset';
    reset.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 9a7 7 0 1 1 0 7M5 4v5h5"/></svg>';
    reset.title = definition.name + ' zurücksetzen'; reset.setAttribute('aria-label', reset.title);
    if (definition.unit) { const unit = document.createElement('span'); unit.textContent = definition.unit; unit.className = 'parameter-unit'; valueWrap.append(unit); }
    valueWrap.prepend(input);
    heading.append(label, valueWrap, reset); field.append(heading);
    const control = {input, field, reset, definition};
    if (definition.stepper) {
      const decrement = document.createElement('button'), increment = document.createElement('button');
      for (const button of [decrement, increment]) { button.type = 'button'; button.className = 'parameter-step'; }
      decrement.textContent = '−'; decrement.setAttribute('aria-label', 'Ein Bild weniger');
      increment.textContent = '+'; increment.setAttribute('aria-label', 'Ein Bild mehr');
      valueWrap.prepend(decrement); valueWrap.append(increment);
      Object.assign(control, {decrement, increment});
      decrement.addEventListener('click', () => setValue(control, (Number.isFinite(input.valueAsNumber) ? input.valueAsNumber : definition.suggested) - limits(input).step));
      increment.addEventListener('click', () => setValue(control, (Number.isFinite(input.valueAsNumber) ? input.valueAsNumber : definition.suggested) + limits(input).step));
    } else {
      const slider = document.createElement('input'); slider.type = 'range'; slider.className = 'parameter-slider';
      slider.id = input.id + '-slider'; slider.setAttribute('aria-labelledby', label.id);
      const scale = document.createElement('div'); scale.className = 'parameter-scale'; scale.setAttribute('aria-hidden', 'true');
      const minLabel = document.createElement('span'), maxLabel = document.createElement('span');
      scale.append(minLabel, maxLabel); field.append(slider, scale);
      Object.assign(control, {slider, minLabel, maxLabel});
      slider.addEventListener('pointerdown', () => { control.dragBounds = {min:Number(slider.min), max:Number(slider.max)}; });
      slider.addEventListener('keydown', event => {
        if (['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End','PageUp','PageDown'].includes(event.key)) control.dragBounds = {min:Number(slider.min), max:Number(slider.max)};
      });
      const endDrag = () => { control.dragBounds = null; refresh(control); };
      slider.addEventListener('pointerup', endDrag);
      slider.addEventListener('pointercancel', endDrag);
      slider.addEventListener('keyup', endDrag);
      slider.addEventListener('blur', endDrag);
      slider.addEventListener('input', () => {
        input.value = slider.value;
        input.dispatchEvent(new Event('input', {bubbles:true}));
      });
      slider.addEventListener('change', () => { control.dragBounds = null; input.dispatchEvent(new Event('change', {bubbles:true})); });
    }
    reset.addEventListener('click', () => setValue(control, definition.suggested));
    originalLabel.replaceWith(field);
    input.addEventListener('input', () => refresh(control));
    input.addEventListener('change', () => refresh(control));
    // Model changes update the original constraints, including audio duration.
    new MutationObserver(() => refresh(control)).observe(input, {attributes:true, attributeFilter:['min','max','step','disabled','value']});
    controls.set(input.id, control); refresh(control);
  }
  definitions.forEach(enhance);
  document.addEventListener('reset', () => setTimeout(() => controls.forEach(refresh), 0));

  function createSettings() {
    const dialog = document.getElementById('settings-dialog');
    if (!dialog) return;
    const tab = document.createElement('button'); tab.dataset.settingsView = 'controls'; tab.textContent = 'Regler';
    dialog.querySelector('.settings-tabs').append(tab);
    const panel = document.createElement('section'); panel.dataset.settingsSection = 'controls'; panel.hidden = true;
    panel.innerHTML = '<h3>Reglerbereiche</h3><p class="settings-help">Bevorzugte Bereiche für diesen Browser. Exakte Werte kannst du weiterhin direkt eingeben. Die Grenzen des ausgewählten Modells gelten immer.</p><form id="parameter-settings-form"><div class="parameter-settings-list"></div><p class="parameter-settings-status" role="status"></p><div class="parameter-settings-actions"><button type="button" class="secondary" data-parameter-defaults>Standardbereiche</button><button type="submit" class="primary">Speichern</button></div></form>';
    dialog.append(panel);
    const form = panel.querySelector('form'), list = panel.querySelector('.parameter-settings-list'), status = panel.querySelector('[role=status]');
    function render() {
      list.replaceChildren(); status.textContent = '';
      let group;
      for (const definition of definitions.filter(item => !item.stepper)) {
        const control = controls.get(definition.id); if (!control) continue;
        if (group !== definition.group) { group = definition.group; const title = document.createElement('h4'); title.textContent = group; list.append(title); }
        const bounds = limits(control.input), preferred = preferredBounds(definition.id, bounds);
        const row = document.createElement('div'); row.className = 'parameter-range-row'; row.dataset.parameter = definition.id;
        const name = document.createElement('div'); name.className = 'parameter-range-title';
        const strong = document.createElement('strong'); strong.textContent = definition.name;
        const hint = document.createElement('small'); hint.textContent = 'Modellgrenze: ' + format(bounds.min) + ' – ' + format(bounds.max) + (definition.unit ? ' ' + definition.unit : '');
        name.append(strong, hint); row.append(name);
        for (const end of ['min','max']) {
          const label = document.createElement('label'); label.textContent = end === 'min' ? 'Von' : 'Bis';
          const input = document.createElement('input'); input.type = 'number'; input.required = true;
          input.name = definition.id + '-' + end; input.dataset.rangeEnd = end;
          input.min = String(bounds.min); input.max = String(bounds.max); input.step = String(bounds.step); input.value = String(preferred[end]);
          input.setAttribute('inputmode', bounds.step < 1 ? 'decimal' : 'numeric');
          input.setAttribute('aria-label', definition.group + ', ' + definition.name + ', ' + (end === 'min' ? 'untere Grenze' : 'obere Grenze'));
          label.append(input); row.append(label);
        }
        list.append(row);
      }
    }
    tab.addEventListener('click', render);
    form.addEventListener('input', () => { status.textContent = ''; form.querySelectorAll('input').forEach(input => input.setCustomValidity('')); });
    form.addEventListener('submit', event => {
      event.preventDefault(); const next = {};
      for (const row of list.querySelectorAll('[data-parameter]')) {
        const minInput = row.querySelector('[data-range-end=min]'), maxInput = row.querySelector('[data-range-end=max]');
        const control = controls.get(row.dataset.parameter), bounds = limits(control.input);
        const min = minInput.valueAsNumber, max = maxInput.valueAsNumber;
        // Re-check current model constraints in case the model changed elsewhere.
        if (!Number.isFinite(min) || !Number.isFinite(max) || min < bounds.min || max > bounds.max || min >= max) {
          const message = 'Wähle einen aufsteigenden Bereich innerhalb der Modellgrenze.';
          maxInput.setCustomValidity((window.OpenGymI18n?.t(message) || message) + ' (' + format(bounds.min) + '–' + format(bounds.max) + ')');
          maxInput.reportValidity(); return;
        }
        next[row.dataset.parameter] = {min:snapped(min, bounds), max:snapped(max, bounds)};
      }
      try { localStorage.setItem(storageKey, JSON.stringify(next)); preferences = next; }
      catch { status.textContent = 'Der Browser konnte die Bereiche nicht speichern.'; return; }
      controls.forEach(refresh); status.textContent = 'Reglerbereiche gespeichert.';
    });
    panel.querySelector('[data-parameter-defaults]').addEventListener('click', () => {
      try { localStorage.removeItem(storageKey); preferences = {}; }
      catch { status.textContent = 'Der Browser konnte die Bereiche nicht zurücksetzen.'; return; }
      controls.forEach(refresh); render(); status.textContent = 'Standardbereiche wiederhergestellt.';
    });
    render();
  }
  createSettings();
  window.addEventListener('storage', event => {
    if (event.key === storageKey || event.key === null) { preferences = readPreferences(); controls.forEach(refresh); }
  });
  window.OpenGymControls = Object.freeze({refresh:() => controls.forEach(refresh)});
  document.addEventListener('opengym:language', () => controls.forEach(refresh));
})();

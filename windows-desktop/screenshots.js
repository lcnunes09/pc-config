'use strict';

(() => {
  const section = document.querySelector('[data-page="screenshots"]');
  const label = id => document.getElementById('shot-' + id);
  let selection;
  let pendingFile;
  let imageUrl;
  let busy = false;
  let items = [];
  let categories = [];

  function route(action, values = {}) {
    const query = new URLSearchParams(values);
    return 'screenshots' + (action ? '/' + action : '') + (query.size ? '?' + query : '');
  }

  async function request(action, values, options = {}) {
    const response = await fetch('/api/' + route(action, values), {
      ...options, headers: { Authorization: 'Bearer ' + token, ...options.headers }
    });
    if (!response.ok) {
      const failure = await response.json().catch(() => ({}));
      throw new Error(failure.error || 'The screenshot request failed.');
    }
    return action === 'image' ? response.blob() : response.json();
  }

  const post = (action, values) => request(action, values, { method: 'POST' });
  const status = value => { label('status').textContent = value; };
  const describe = item => new Date(item.createdAt).toLocaleDateString() + ' · ' + item.category;
  const errorStatus = error => status(error.message);

  function fillFolders(select) {
    const value = select.value;
    select.replaceChildren(...categories.map(category => new Option(category, category)));
    if (categories.includes(value)) select.value = value;
  }

  function drawList() {
    const buttons = items.map(item => {
      const row = document.createElement('li');
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'plain';
      button.textContent = item.title + ' · ' + describe(item);
      button.setAttribute('aria-pressed', String(item.id === selection?.id));
      button.addEventListener('click', () => selectShot(item).catch(errorStatus));
      row.append(button);
      return row;
    });
    label('list').replaceChildren(...(buttons.length ? buttons : [node('li', 'No screenshots saved yet.', 'muted')]));
  }

  function resetPreview() {
    if (imageUrl) URL.revokeObjectURL(imageUrl);
    imageUrl = undefined;
    label('preview').removeAttribute('src');
    label('preview').alt = '';
  }

  async function selectShot(item) {
    selection = item;
    drawList();
    resetPreview();
    label('detail').hidden = !item;
    label('empty').hidden = Boolean(item);
    label('ocr-output').hidden = true;
    label('link-fallback').hidden = true;
    if (!item) return;
    label('edit-title').value = item.title;
    label('edit-category').value = item.category;
    const blob = await request('image', { id: item.id });
    if (selection !== item) return;
    imageUrl = URL.createObjectURL(blob);
    label('preview').src = imageUrl;
    label('preview').alt = item.title;
  }

  async function loadShots() {
    const library = await request('');
    categories = library.categories;
    items = library.items;
    fillFolders(label('category'));
    fillFolders(label('edit-category'));
    drawList();
  }

  function stageFile(file) {
    if (!file || !['image/png', 'image/jpeg'].includes(file.type)) {
      status('Choose a PNG or JPEG image.');
      return;
    }
    if (file.size > 15 * 1024 * 1024) { status('Images must be 15 MB or smaller.'); return; }
    pendingFile = file;
    label('save').disabled = false;
    label('pending').textContent = file.name || 'Screenshot from clipboard';
    if (!label('title').value && file.name && file.name !== 'image.png') {
      label('title').value = file.name.replace(/\.(png|jpe?g)$/i, '').slice(0, 70);
    }
    if (label('suggest-folder').checked) {
      const suggested = petGaming ? 'Gaming' : focusActive && !focusActive.isBreak ? 'Work' : 'Inbox';
      if (categories.includes(suggested)) label('category').value = suggested;
    }
    status('');
  }

  async function work(operation) {
    if (busy) return;
    busy = true;
    try { await operation(); }
    catch (error) { errorStatus(error); }
    finally { busy = false; }
  }

  document.querySelector('[data-view="screenshots"]').addEventListener('click', () => loadShots().catch(errorStatus));
  label('capture').addEventListener('click', () => work(async () => {
    await post('capture');
    status('After taking the snip, return to this page and press Ctrl+V.');
  }));
  label('folder').addEventListener('click', () => work(() => post('folder')));
  label('import').addEventListener('click', () => label('file').click());
  label('paste').addEventListener('click', () => work(async () => {
    try {
      const clipboard = await navigator.clipboard.read();
      for (const item of clipboard) {
        const type = item.types.find(type => ['image/png', 'image/jpeg'].includes(type));
        if (!type) continue;
        stageFile(await item.getType(type));
        return;
      }
      status('No PNG or JPEG image is on the clipboard.');
    } catch { status('Clipboard access was unavailable. Press Ctrl+V on this page.'); }
  }));
  label('file').addEventListener('change', event => {
    const file = event.currentTarget.files[0];
    if (file) stageFile(file);
    event.currentTarget.value = '';
  });
  document.addEventListener('paste', event => {
    if (section.hidden) return;
    const file = [...event.clipboardData.items].find(item => item.kind === 'file' && item.type.startsWith('image/'))?.getAsFile();
    if (!file) return;
    event.preventDefault();
    stageFile(file);
  });
  label('import-form').addEventListener('submit', event => {
    event.preventDefault();
    work(async () => {
      if (!pendingFile) return;
      const file = pendingFile;
      const saved = await request('import', { title: label('title').value, category: label('category').value }, {
        method: 'POST', headers: { 'Content-Type': file.type }, body: file
      });
      if (pendingFile === file) {
        pendingFile = undefined;
        label('save').disabled = true;
        label('pending').textContent = '';
        label('title').value = '';
      }
      await loadShots();
      await selectShot(items.find(item => item.id === saved.id));
      status('Saved in ' + saved.category + '.');
    });
  });
  label('organize').addEventListener('submit', event => {
    event.preventDefault();
    work(async () => {
      if (!selection) return;
      const item = await post('organize', { id: selection.id, title: label('edit-title').value, category: label('edit-category').value });
      await loadShots();
      if (selection?.id === item.id) await selectShot(items.find(entry => entry.id === item.id));
      status('Saved in ' + item.category + '.');
    });
  });
  label('copy-link').addEventListener('click', () => work(async () => {
    if (!selection) return;
    const { url } = await request('link', { id: selection.id });
    try { await navigator.clipboard.writeText(url); status('Local file link copied.'); }
    catch {
      label('link-fallback').hidden = false;
      label('link').value = url;
      label('link').select();
    }
  }));
  function readText(suggestName) { return work(async () => {
    if (!selection) return;
    const item = selection;
    status('Reading text with Windows OCR…');
    const { text } = await post('ocr', { id: item.id });
    if (selection !== item) { status(''); return; }
    label('ocr-output').hidden = false;
    label('text').value = text;
    if (suggestName && text) {
      const line = text.split(/\r?\n/).map(line => line.trim()).find(line => /\p{L}/u.test(line));
      if (line) {
        label('edit-title').value = [...line].slice(0, 70).join('');
        label('edit-title').focus();
        status('Review the suggested name, then save your changes.');
        return;
      }
    }
    status(text ? 'Text is ready to copy.' : 'No readable text found.');
  }); }
  label('ocr').addEventListener('click', () => readText(false));
  label('suggest-title').addEventListener('click', () => readText(true));
})();

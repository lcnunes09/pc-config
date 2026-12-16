const fs = require('node:fs/promises');
const path = require('node:path');
const { randomUUID } = require('node:crypto');
const { pathToFileURL } = require('node:url');

const categories = new Set(['Inbox', 'Gaming', 'Work', 'Reference']);
const maxBytes = 15 * 1024 * 1024;
const maxItems = 500;
const maxLibraryBytes = 512 * 1024 * 1024;
const imageType = {
  png: { mime: 'image/png' },
  jpg: { mime: 'image/jpeg' }
};
const pngSignature = Buffer.from('89504e470d0a1a0a', 'hex');
const jpegFrames = new Set([0xc0, 0xc1, 0xc2]);

function allowedDimensions(image, extension) {
  const fits = (width, height) => width > 0 && height > 0 &&
    width <= 12000 && height <= 12000 && width * height <= 40000000;
  if (extension === 'png') {
    return image.length >= 33 && image.subarray(0, 8).equals(pngSignature) &&
      image.readUInt32BE(8) === 13 && image.toString('ascii', 12, 16) === 'IHDR' &&
      fits(image.readUInt32BE(16), image.readUInt32BE(20));
  }
  if (image.length < 4 || image.readUInt16BE(0) !== 0xffd8) return false;
  const limit = Math.min(image.length, 256 * 1024);
  for (let offset = 2; offset + 3 < limit;) {
    if (image[offset++] !== 0xff) return false;
    while (offset < limit && image[offset] === 0xff) offset++;
    const marker = image[offset++];
    if (offset + 2 > limit || marker === 0xda || marker === 0xd9) return false;
    const size = image.readUInt16BE(offset);
    if (size < 2 || offset + size > limit) return false;
    if (jpegFrames.has(marker)) {
      return size >= 8 && fits(image.readUInt16BE(offset + 5), image.readUInt16BE(offset + 3));
    }
    offset += size;
  }
  return false;
}
const validId = /^[a-f0-9-]{36}$/;
const validFilename = /^[\p{L}\p{N} _-]+--[a-f0-9-]{36}\.(png|jpg)$/u;

function nameFor(title, category) {
  if (typeof title !== 'string') return category === 'Inbox' ? 'Screenshot' : category;
  return title.normalize('NFC').replace(/[^\p{L}\p{N} _-]/gu, ' ').replace(/\s+/g, ' ').trim().slice(0, 70) ||
    (category === 'Inbox' ? 'Screenshot' : category);
}

async function readImage(request) {
  const chunks = [];
  let size = 0;
  for await (const chunk of request.iterator({ destroyOnReturn: false })) {
    size += chunk.length;
    if (size > maxBytes) {
      // Drain the remainder so the local browser can receive a useful response.
      request.resume();
      return null;
    }
    chunks.push(chunk);
  }
  return Buffer.concat(chunks);
}

function createScreenshots({ root, profile, json, launch, ocr }) {
  const directory = path.isAbsolute(profile.screenshotDirectory || '') ? path.resolve(profile.screenshotDirectory) :
    path.join(root, 'Screenshots');
  const index = path.join(root, 'screenshot-index');
  const entryPath = id => path.join(index, id + '.json');
  const imagePath = item => path.join(directory, item.category, item.filename);
  const busy = new Set();
  let importing = false;

  async function checkedPath(item) {
    const target = imagePath(item);
    const base = await fs.realpath(directory);
    const resolved = await fs.realpath(target);
    const expected = path.join(base, item.category, item.filename);
    const equal = process.platform === 'win32'
      ? resolved.toLowerCase() === expected.toLowerCase() : resolved === expected;
    if (!equal) throw new Error('Screenshot is outside its library folder.');
    return resolved;
  }

  async function checkedImage(item) {
    const target = await checkedPath(item);
    const handle = await fs.open(target, 'r');
    try {
      const info = await handle.stat();
      if (!info.isFile() || info.size > maxBytes) return null;
      const bytes = Buffer.alloc(info.size);
      const { bytesRead } = await handle.read(bytes, 0, bytes.length, 0);
      return bytesRead === bytes.length && allowedDimensions(bytes, item.extension) ? bytes : null;
    } finally { await handle.close(); }
  }

  async function getEntry(id) {
    if (!validId.test(id || '')) return null;
    try {
      const item = JSON.parse(await fs.readFile(entryPath(id), 'utf8'));
      return item.id === id && categories.has(item.category) && validFilename.test(item.filename) &&
        Object.hasOwn(imageType, item.extension) && item.filename.endsWith('--' + id + '.' + item.extension) ? item : null;
    } catch (error) { if (error.code === 'ENOENT') return null; throw error; }
  }

  async function allEntries() {
    let files;
    try { files = await fs.readdir(index); }
    catch (error) { if (error.code === 'ENOENT') return []; throw error; }
    const items = [];
    for (const file of files.filter(file => file.endsWith('.json'))) {
      const item = await getEntry(file.slice(0, -5));
      if (item) items.push(item);
    }
    return items.sort((a, b) => b.createdAt.localeCompare(a.createdAt));
  }

  async function writeEntry(item) {
    const temporary = entryPath(item.id) + '.tmp';
    await fs.writeFile(temporary, JSON.stringify(item));
    await fs.rename(temporary, entryPath(item.id));
  }

  return async function screenshots(request, response, url) {
    if (request.method === 'GET' && url.pathname === '/api/screenshots') {
      return json(response, { items: (await allEntries()).slice(0, maxItems), categories: [...categories] });
    }
    if (request.method === 'POST' && url.pathname === '/api/screenshots/import') {
      const category = url.searchParams.get('category');
      const extension = Object.keys(imageType).find(key => imageType[key].mime === request.headers['content-type']);
      if (!categories.has(category) || !extension) return json(response, { error: 'Choose a PNG or JPEG and a folder.' }, 400);
      if (Number(request.headers['content-length']) > maxBytes) return json(response, { error: 'Images must be 15 MB or smaller.' }, 413);
      if (importing) return json(response, { error: 'Another screenshot is being imported. Try again shortly.' }, 409);
      importing = true;
      try {
        const bytes = await readImage(request);
        if (!bytes) return json(response, { error: 'Images must be 15 MB or smaller.' }, 413);
        if (!allowedDimensions(bytes, extension)) return json(response, { error: 'Use a valid PNG or JPEG up to 12,000 pixels per side and 40 megapixels.' }, 400);
        const entries = await allEntries();
        let used = bytes.length;
        for (const entry of entries) {
          try { used += (await fs.stat(await checkedPath(entry))).size; }
          catch (error) { if (error.code !== 'ENOENT') throw error; }
        }
        if (entries.length >= maxItems || used > maxLibraryBytes) {
          return json(response, { error: 'The screenshot library has reached its 500-image or 512 MB limit.' }, 413);
        }
        const id = randomUUID();
        const title = nameFor(url.searchParams.get('title'), category);
        const createdAt = new Date().toISOString();
        const filename = createdAt.slice(0, 10) + ' ' + title + '--' + id + '.' + extension;
        const item = { id, title, category, createdAt, extension, filename };
        await fs.mkdir(path.join(directory, category), { recursive: true });
        await fs.mkdir(index, { recursive: true });
        await fs.writeFile(imagePath(item), bytes, { flag: 'wx' });
        try { await writeEntry(item); }
        catch (error) { await fs.unlink(imagePath(item)); throw error; }
        return json(response, item, 201);
      } finally { importing = false; }
    }
    if (request.method === 'POST' && url.pathname === '/api/screenshots/capture') {
      await launch('ms-screenclip:');
      return json(response, { ok: true });
    }
    if (request.method === 'POST' && url.pathname === '/api/screenshots/folder') {
      await fs.mkdir(directory, { recursive: true });
      await launch(directory);
      return json(response, { ok: true });
    }
    const id = url.searchParams.get('id');
    const item = await getEntry(id);
    if (!item) return json(response, { error: 'Screenshot not found.' }, 404);
    if (request.method === 'GET' && url.pathname === '/api/screenshots/image') {
      const bytes = await checkedImage(item);
      if (!bytes) return json(response, { error: 'This screenshot exceeds the image limits or has an invalid header.' }, 400);
      response.writeHead(200, { 'Content-Type': imageType[item.extension].mime, 'Content-Length': bytes.length });
      return response.end(bytes);
    }
    if (request.method === 'GET' && url.pathname === '/api/screenshots/link') {
      await checkedPath(item);
      return json(response, { url: pathToFileURL(imagePath(item)).href });
    }
    if (request.method !== 'POST') return json(response, {}, 404);
    if (busy.has(id)) return json(response, { error: 'This screenshot is already being processed.' }, 409);
    busy.add(id);
    try {
      if (url.pathname === '/api/screenshots/ocr') {
        if (!await checkedImage(item)) return json(response, { error: 'This screenshot exceeds the image limits or has an invalid header.' }, 400);
        return json(response, { text: await ocr(await checkedPath(item)) });
      }
      if (url.pathname === '/api/screenshots/organize') {
        const category = url.searchParams.get('category');
        if (!categories.has(category)) return json(response, { error: 'Choose a screenshot folder.' }, 400);
        const title = nameFor(url.searchParams.get('title'), category);
        const next = { ...item, title, category, filename: item.createdAt.slice(0, 10) + ' ' + title + '--' + id + '.' + item.extension };
        const oldPath = imagePath(item);
        const newPath = imagePath(next);
        if (oldPath === newPath) return json(response, item);
        await fs.mkdir(path.dirname(newPath), { recursive: true });
        if (oldPath.toLowerCase() !== newPath.toLowerCase()) {
          await fs.rename(oldPath, newPath);
          try { await writeEntry(next); }
          catch (error) { await fs.rename(newPath, oldPath); throw error; }
        } else {
          // On Windows a case-only rename needs a separate intermediate name.
          const temporary = oldPath + '.rename';
          await fs.rename(oldPath, temporary);
          try { await fs.rename(temporary, newPath); }
          catch (error) { await fs.rename(temporary, oldPath); throw error; }
          try { await writeEntry(next); }
          catch (error) { await fs.rename(newPath, oldPath); throw error; }
        }
        return json(response, next);
      }
      return json(response, {}, 404);
    } finally {
      busy.delete(id);
    }
  };
}

module.exports = { createScreenshots };

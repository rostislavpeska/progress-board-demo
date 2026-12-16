// The only server input is the enrolled queue. Replies, notes and files stay in IndexedDB.
const get = id => document.getElementById(id);
const page = get('question-page');
const board = location.pathname.replace(/\/review\/[^/]+\/(?:index\.html)?$/, '/').replace(/index\.html$/, '');
const statusLine = get(page ? 'draft-status' : 'copy-status');
let database;
try { database = indexedDB.open('review-drafts-' + board, 1); } catch { unavailable(); }
if (database) {
  database.onupgradeneeded = () => database.result.createObjectStore('replies');
  database.onerror = unavailable;
  database.onblocked = unavailable;
  database.onsuccess = () => {
    const db = database.result;
    if (page) question(db, queue.find(entry => entry.id === page.dataset.question));
    else list(db);
  };
}
function unavailable() {
  statusLine.textContent = page ? 'Unable to save here. Keep this page open and copy your notes before leaving.'
    : 'This browser blocked saved answers. Allow site storage to use the review list.';
  statusLine.classList.add('error');
}

function question(db, entry) {
  const buttons = [...document.querySelectorAll('.choice')];
  for (const zoom of document.querySelectorAll('.pictures button')) {
    zoom.onclick = () => zoom.setAttribute('aria-expanded', String(zoom.getAttribute('aria-expanded') !== 'true'));
  }
  const note = get('note'), file = get('file'), preview = get('attachment');
  let draft = {}, version = 0, pending, reading = false;
  function paint() {
    buttons.forEach(b => b.setAttribute('aria-pressed', String(b.textContent === draft.answer)));
    if (preview.src) URL.revokeObjectURL(preview.src);
    if (draft.image) preview.src = URL.createObjectURL(draft.image);
    else preview.removeAttribute('src');
    preview.hidden = get('remove').hidden = !draft.image;
    get('pick').textContent = draft.image ? 'Replace image' : '+ Add image';
    get('image-hint').textContent = draft.image ? 'Attached on this device' : 'Choose or paste an image · up to 10 MB';
  }
  function message() {
    statusLine.classList.remove('error');
    statusLine.textContent = draft.answer ? 'Saved · ' + draft.answer + '. Copy all answers from the list.'
      : (draft.note || draft.image) ? 'Comment saved here. No decision yet.' : 'Your answer saves automatically in this browser.';
  }
  function load() {
    if (pending || reading) return;
    reading = true;
    const at = version;
    const read = db.transaction('replies').objectStore('replies').get(entry.key);
    read.onerror = unavailable;
    read.onsuccess = () => {
      reading = false;
      if (at !== version) return;
      draft = read.result || {};
      note.value = draft.note || '';
      for (const control of [...buttons, note, get('pick')]) control.disabled = false;
      paint(); message();
    };
  }
  function save() {
    const at = ++version;
    statusLine.textContent = 'Saving…';
    try {
      const tx = db.transaction('replies', 'readwrite');
      pending = tx;
      const store = tx.objectStore('replies');
      if (draft.answer || draft.note || draft.image) store.put(draft, entry.key);
      else store.delete(entry.key);
      tx.oncomplete = () => { if (at === version) { pending = null; message(); } };
      tx.onabort = () => { if (at === version) { pending = null; unavailable(); } };
    } catch { pending = null; unavailable(); }
  }
  buttons.forEach(button => button.onclick = () => {
    draft.answer = draft.answer === button.textContent ? '' : button.textContent;
    paint(); save();
  });
  note.oninput = () => { draft.note = note.value; save(); };
  function attach(image) {
    get('file-status').textContent = '';
    if (image && (!['image/jpeg','image/png','image/webp'].includes(image.type) || image.size > 10000000 || !image.size)) {
      get('file-status').textContent = 'Choose a PNG, JPEG or WebP up to 10 MB.';
      return;
    }
    draft.image = image; paint(); save();
  }
  preview.onerror = () => { attach(null); get('file-status').textContent = 'This image could not be opened.'; };
  get('pick').onclick = () => file.click();
  file.onchange = () => { if (file.files.length) attach(file.files[0]); file.value = ''; };
  get('remove').onclick = () => attach(null);
  document.addEventListener('paste', event => {
    const image = event.clipboardData?.files?.[0];
    if (image && !note.disabled) { event.preventDefault(); attach(image); }
  });
  addEventListener('pageshow', event => { if (event.persisted) load(); });
  load();
}

function list(db) {
  const copy = get('copy-all'), manual = get('manual'), attachments = get('attachments');
  let text = '', reading = 0;
  function refresh() {
    const at = ++reading;
    const tx = db.transaction('replies'), store = tx.objectStore('replies');
    const requests = queue.map(entry => store.get(entry.key));
    tx.onabort = unavailable;
    tx.oncomplete = () => {
      if (reading !== at) return;
      const lines = [], pictures = [];
      let count = 0;
      for (const link of attachments.querySelectorAll('a')) URL.revokeObjectURL(link.href);
      attachments.replaceChildren();
      queue.forEach(({id,subject},i) => {
        const draft = requests[i].result || {};
        const row = get(id), button = row.querySelector('a');
        const started = Boolean(draft.answer || draft.note?.trim() || draft.image);
        row.classList.add('review-item');
        row.classList.toggle('answered', Boolean(draft.answer));
        row.classList.toggle('refused', Boolean(draft.answer?.startsWith('Refuse')));
        row.querySelector('span').textContent = draft.answer ? 'Saved · ' + draft.answer : (started ? 'Comment only' : 'To review');
        button.textContent = started ? 'Edit →' : 'Review →';
        button.setAttribute('aria-label', button.textContent + ' ' + id + ' · ' + subject);
        if (!started) return;
        if (draft.answer) count++;
        let line = id + ' · ' + subject + ' — ' + (draft.answer || 'Comment only');
        if (draft.note?.trim()) line += '\n' + draft.note.trim();
        if (draft.image) {
          const link = document.createElement('a');
          link.download = id + '.' + (draft.image.type === 'image/jpeg' ? 'jpg' : draft.image.type.split('/')[1]);
          link.href = URL.createObjectURL(draft.image);
          link.textContent = 'Save ' + link.download;
          pictures.push(link);
          line += '\nImage attached separately · ' + link.download;
        }
        lines.push(line);
      });
      if (pictures.length) attachments.append('Attach separately in chat ', ...pictures);
      attachments.hidden = !pictures.length;
      get('answer-count').textContent = count + ' of ' + queue.length + ' answered';
      const heading = get(queue[0].id).closest('section')?.querySelector('h2');
      if (heading) heading.textContent = count === queue.length ? 'All questions answered' : 'Review items · ' + (queue.length - count) + ' left';
      get('fill').style.width = (100 * count / queue.length) + '%';
      const next = 'Model previews and downloads · Review\n\n' + lines.join('\n\n');
      if (next !== text) {
        text = next;
        manual.hidden = true;
        statusLine.textContent = lines.length ? 'Saved in this browser. Copy your replies, then paste them in chat.'
          : 'Open an item, choose your answer, then return here to copy your replies.';
      }
      copy.disabled = !lines.length;
    };
  }
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(text);
      statusLine.textContent = '✓ Copied. Paste in the build chat.' + (attachments.hidden ? '' : ' Attach the images below too.');
    } catch {
      manual.hidden = false; manual.value = text; manual.select();
      statusLine.textContent = 'Clipboard unavailable. Copy the selected answers and paste them in chat.';
    }
  };
  addEventListener('pageshow', refresh);
  addEventListener('focus', refresh);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
  refresh();
}

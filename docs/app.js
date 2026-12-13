/* Find duplicate files in the browser: same idea as dupes.py, no upload, no delete. */
(function () {
  'use strict';

  var dropzone = document.getElementById('dropzone');
  var folderInput = document.getElementById('folder-input');
  var filesInput = document.getElementById('files-input');
  var statusEl = document.getElementById('status');
  var resultsEl = document.getElementById('results');
  var summaryEl = document.getElementById('summary');
  var summaryDetailEl = document.getElementById('summary-detail');
  var groupsEl = document.getElementById('groups');
  var moreEl = document.getElementById('more');
  var minSizeChips = document.getElementById('min-size');

  var MIN_SIZES = [0, 1024, 102400, 1048576];
  var MAX_GROUPS_SHOWN = 60;

  var minSize = 1024;
  var picked = [];      /* {file, path} */
  var runToken = 0;
  var busy = false;

  function humanSize(bytes) {
    var units = ['B', 'KB', 'MB', 'GB', 'TB'];
    var value = bytes;
    var unit = 0;
    while (value >= 1024 && unit < units.length - 1) {
      value = value / 1024;
      unit += 1;
    }
    if (unit === 0) return value + ' B';
    return value.toFixed(1) + ' ' + units[unit];
  }

  function formatDate(timestamp) {
    var date = new Date(timestamp);
    var months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    return date.getDate() + ' ' + months[date.getMonth()] + ' ' + date.getFullYear();
  }

  function escapeHtml(text) {
    return String(text)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function setStatus(text, isError) {
    statusEl.textContent = text;
    statusEl.className = 'status' + (isError ? ' error' : '');
  }

  /* ---------- gathering files ---------- */

  function addFiles(list, useRelativePath) {
    var added = [];
    for (var i = 0; i < list.length; i++) {
      var file = list[i];
      var path = (useRelativePath && file.webkitRelativePath) ? file.webkitRelativePath : file.name;
      if (path.split('/').some(function (part) { return part.charAt(0) === '.'; })) continue;
      added.push({ file: file, path: path });
    }
    picked = picked.concat(added);
    run();
  }

  function walkEntry(entry, prefix, out) {
    return new Promise(function (resolve) {
      if (!entry) return resolve();
      if (entry.name && entry.name.charAt(0) === '.') return resolve();
      if (entry.isFile) {
        entry.file(function (file) {
          out.push({ file: file, path: prefix + entry.name });
          resolve();
        }, function () { resolve(); });
        return;
      }
      if (entry.isDirectory) {
        var reader = entry.createReader();
        var readBatch = function () {
          reader.readEntries(function (batch) {
            if (!batch.length) return resolve();
            var chain = Promise.resolve();
            batch.forEach(function (child) {
              chain = chain.then(function () { return walkEntry(child, prefix + entry.name + '/', out); });
            });
            chain.then(readBatch, readBatch);
          }, function () { resolve(); });
        };
        readBatch();
        return;
      }
      resolve();
    });
  }

  function handleDrop(event) {
    event.preventDefault();
    dropzone.classList.remove('over');
    var transfer = event.dataTransfer;
    if (!transfer) return;
    var items = transfer.items;
    var entries = [];
    if (items && items.length) {
      for (var i = 0; i < items.length; i++) {
        var item = items[i];
        if (item.kind !== 'file') continue;
        var entry = item.webkitGetAsEntry ? item.webkitGetAsEntry() : null;
        if (entry) entries.push(entry);
      }
    }
    if (entries.length) {
      setStatus('Reading the folder…');
      var collected = [];
      var chain = Promise.resolve();
      entries.forEach(function (entry) {
        chain = chain.then(function () { return walkEntry(entry, '', collected); });
      });
      chain.then(function () {
        if (!collected.length) {
          setStatus('That drop had no files in it.', true);
          return;
        }
        picked = picked.concat(collected);
        run();
      });
    } else if (transfer.files && transfer.files.length) {
      addFiles(transfer.files, false);
    }
  }

  /* ---------- the work ---------- */

  function digest(file) {
    return file.arrayBuffer().then(function (buffer) {
      return crypto.subtle.digest('SHA-256', buffer);
    }).then(function (hash) {
      var bytes = new Uint8Array(hash);
      var out = '';
      for (var i = 0; i < bytes.length; i++) out += bytes[i].toString(16).padStart(2, '0');
      return out;
    });
  }

  function run() {
    if (busy) return;
    if (!picked.length) {
      setStatus('No files yet.');
      resultsEl.hidden = true;
      return;
    }

    var token = ++runToken;
    busy = true;
    resultsEl.hidden = true;

    var files = picked.filter(function (item) { return item.file.size >= minSize; });
    var totalBytes = files.reduce(function (sum, item) { return sum + item.file.size; }, 0);

    if (!files.length) {
      busy = false;
      setStatus('Nothing here is bigger than ' + humanSize(minSize) + '. Lower the size filter or add more files.');
      return;
    }

    /* Only files that share a size with another file can be duplicates. */
    var bySize = {};
    files.forEach(function (item) {
      var key = String(item.file.size);
      (bySize[key] = bySize[key] || []).push(item);
    });

    var candidates = [];
    Object.keys(bySize).forEach(function (key) {
      if (bySize[key].length > 1) candidates = candidates.concat(bySize[key]);
    });

    if (!candidates.length) {
      busy = false;
      setStatus('Checked ' + files.length + ' files (' + humanSize(totalBytes) + '). No two files are the same size, so none of them can be duplicates.');
      resultsEl.hidden = true;
      return;
    }

    setStatus('Reading ' + candidates.length + ' files that share a size…');

    var bySizeThenHash = {};
    var index = 0;

    function next() {
      if (token !== runToken) return;
      if (index >= candidates.length) return finish();
      var item = candidates[index];
      var sizeKey = String(item.file.size);
      setStatus('Reading ' + (index + 1) + ' of ' + candidates.length + ' files that share a size…');
      digest(item.file).then(function (hash) {
        if (token !== runToken) return;
        var key = sizeKey + ':' + hash;
        (bySizeThenHash[key] = bySizeThenHash[key] || []).push(item);
        index += 1;
        next();
      }).catch(function () {
        index += 1;
        next();
      });
    }

    function finish() {
      busy = false;
      if (token !== runToken) return;

      var groups = [];
      Object.keys(bySizeThenHash).forEach(function (key) {
        var items = bySizeThenHash[key];
        if (items.length < 2) return;
        items.sort(function (a, b) {
          if (a.file.lastModified !== b.file.lastModified) return a.file.lastModified - b.file.lastModified;
          return a.path < b.path ? -1 : 1;
        });
        groups.push({
          size: items[0].file.size,
          items: items,
          wasted: items[0].file.size * (items.length - 1)
        });
      });

      groups.sort(function (a, b) { return b.wasted - a.wasted; });

      if (!groups.length) {
        setStatus('Checked ' + files.length + ' files (' + humanSize(totalBytes) + '). No duplicates: every file with a matching size had different contents.');
        resultsEl.hidden = true;
        return;
      }

      var wasted = groups.reduce(function (sum, group) { return sum + group.wasted; }, 0);
      var extra = groups.reduce(function (sum, group) { return sum + group.items.length - 1; }, 0);

      setStatus('Checked ' + files.length + ' files (' + humanSize(totalBytes) + ').');
      render(groups, wasted, extra, files.length, totalBytes);
    }

    next();
  }

  function render(groups, wasted, extra, fileCount, totalBytes) {
    resultsEl.hidden = false;
    summaryEl.textContent = groups.length + (groups.length === 1 ? ' duplicate group, ' : ' duplicate groups, ') +
      extra + (extra === 1 ? ' extra copy, ' : ' extra copies, ') + humanSize(wasted) + ' wasted';
    summaryDetailEl.textContent = 'From ' + fileCount + ' files, ' + humanSize(totalBytes) + ' in total. The oldest copy in each group is the one to keep.';

    var shown = groups.slice(0, MAX_GROUPS_SHOWN);
    groupsEl.innerHTML = shown.map(function (group) {
      var files = group.items.map(function (item, position) {
        var isKeep = position === 0;
        return '<div class="file' + (isKeep ? '' : ' extra') + '">' +
          '<span class="badge">' + (isKeep ? 'keep' : 'extra') + '</span>' +
          '<span class="path">' + escapeHtml(item.path) + '</span>' +
          '<span class="stamp">' + formatDate(item.file.lastModified) + '</span>' +
          '</div>';
      }).join('');

      return '<article class="group">' +
        '<div class="group-head">' +
        '<span class="group-size">' + humanSize(group.size) + ' each</span>' +
        '<span class="group-meta">' + group.items.length + ' copies</span>' +
        '<span class="group-waste">' + humanSize(group.wasted) + ' wasted</span>' +
        '</div>' + files + '</article>';
    }).join('');

    if (groups.length > MAX_GROUPS_SHOWN) {
      moreEl.hidden = false;
      moreEl.textContent = '... and ' + (groups.length - MAX_GROUPS_SHOWN) + ' more groups. Try a bigger size filter to see the ones that matter.';
    } else {
      moreEl.hidden = true;
    }
  }

  /* ---------- sample files, so anyone can try it in one tap ---------- */

  function sampleFile(path, bytes, seed, daysAgo) {
    var pattern = new Uint8Array(4096);
    for (var i = 0; i < pattern.length; i++) pattern[i] = (i * 31 + seed) % 256;
    var chunks = [];
    var written = 0;
    while (written < bytes) {
      var take = Math.min(pattern.length, bytes - written);
      chunks.push(pattern.subarray(0, take));
      written += take;
    }
    var name = path.split('/').pop();
    return {
      path: path,
      file: new File(chunks, name, { type: 'application/octet-stream', lastModified: Date.now() - daysAgo * 86400000 })
    };
  }

  function loadSample() {
    picked = [
      sampleFile('photos/beach-sunset.jpg', 1258291, 11, 40),
      sampleFile('photos/beach-sunset (1).jpg', 1258291, 11, 12),
      sampleFile('whatsapp/IMG-20261211-WA0003.jpg', 1258291, 11, 3),
      sampleFile('cv-final.pdf', 245760, 23, 60),
      sampleFile('Downloads/cv-final.pdf', 245760, 23, 9),
      sampleFile('lecture-recording.mp4', 2202009, 37, 30),
      sampleFile('whatsapp/lecture-recording.mp4', 2202009, 37, 2),
      sampleFile('notes.txt', 900, 51, 5)
    ];
    run();
  }

  /* ---------- wiring ---------- */

  document.getElementById('pick-folder').addEventListener('click', function () { folderInput.click(); });
  document.getElementById('pick-files').addEventListener('click', function () { filesInput.click(); });
  document.getElementById('reset').addEventListener('click', function () {
    picked = [];
    runToken += 1;
    busy = false;
    folderInput.value = '';
    filesInput.value = '';
    resultsEl.hidden = true;
    setStatus('No files yet.');
  });

  folderInput.addEventListener('change', function () { addFiles(folderInput.files, true); });
  filesInput.addEventListener('change', function () { addFiles(filesInput.files, false); });

  dropzone.addEventListener('dragover', function (event) {
    event.preventDefault();
    dropzone.classList.add('over');
  });
  dropzone.addEventListener('dragleave', function () { dropzone.classList.remove('over'); });
  dropzone.addEventListener('drop', handleDrop);
  window.addEventListener('dragover', function (event) { event.preventDefault(); });
  window.addEventListener('drop', function (event) { event.preventDefault(); });

  minSizeChips.addEventListener('click', function (event) {
    var chip = event.target.closest('.chip');
    if (!chip) return;
    var size = Number(chip.getAttribute('data-size'));
    if (MIN_SIZES.indexOf(size) === -1) return;
    minSize = size;
    Array.prototype.forEach.call(minSizeChips.querySelectorAll('.chip'), function (button) {
      button.classList.toggle('is-on', button === chip);
    });
    run();
  });

  /* The sample button is added here so the page still works if it is missing. */
  var sampleButton = document.createElement('button');
  sampleButton.type = 'button';
  sampleButton.className = 'ghost';
  sampleButton.textContent = 'Try it with sample files';
  sampleButton.addEventListener('click', loadSample);
  dropzone.querySelector('.buttons').appendChild(sampleButton);
})();

document.addEventListener("DOMContentLoaded", () => {
  const form = document.querySelector(".editor");
  const source = form.querySelector("#id_text");
  const pane = form.querySelector(".preview-pane");
  const output = form.querySelector("#preview-body");
  const status = form.querySelector("#preview-status");
  const gallery = form.querySelector("#gallery");
  const files = form.querySelector("#photos");
  // 保持选图控件为空，避免重复选同一文件时浏览器不触发 change。
  const uploads = document.createElement("input");
  uploads.type = "file";
  uploads.multiple = true;
  uploads.hidden = true;
  uploads.name = files.name;
  files.removeAttribute("name");
  form.append(uploads);
  const queued = new Map();
  const narrow = matchMedia("(max-width: 850px)");
  let timer, current, sequence = 0, dirty = false;

  function setMode(mode) {
    if (narrow.matches && mode === "split") mode = "write";
    form.dataset.mode = mode;
    pane.hidden = mode === "write";
    form.querySelector(".source").hidden = mode === "read";
    form.querySelectorAll("[data-mode]").forEach(button => {
      button.setAttribute("aria-pressed", button.dataset.mode === mode);
    });
    if (mode !== "write") schedule();
  }

  function schedule() {
    form.querySelector("#word-count").textContent = source.value.replace(/!\[[^\]]*\]\([^)]*\)/g, "").replace(/\s/g, "").length + " 字";
    clearTimeout(timer);
    current?.abort();
    const version = ++sequence;
    if (pane.hidden) return;
    timer = setTimeout(async () => {
      const data = new FormData();
      data.set("text", source.value);
      data.set("post", form.dataset.post);
      for (const key of queued.keys()) data.append("photo_key", key);
      form.querySelectorAll("input[name=remove_photo]:checked").forEach(el => data.append("remove_photo", el.value));
      if (form.querySelector("#illustration-clear_id:checked")) data.append("remove_photo", "attachment");
      current = new AbortController();
      status.textContent = "更新中…";
      try {
        const response = await fetch(form.dataset.preview, {
          method: "POST", body: data, signal: current.signal,
          headers: {"X-CSRFToken": form.elements.csrfmiddlewaretoken.value}
        });
        if (!response.ok || response.redirected) throw Error();
        const html = await response.text();
        if (version !== sequence) return;
        output.innerHTML = html || '<p class="quiet">写下正文后，这里会显示排版效果。</p>';
        output.querySelectorAll("img[data-pending]").forEach(img => {
          const photo = queued.get(img.dataset.pending);
          if (photo) img.src = photo.url;
        });
        enhanceArticle(output);
        status.textContent = "";
      } catch (error) {
        if (error.name !== "AbortError") status.textContent = "预览失败，请检查连接和登录状态";
      }
    }, 280);
  }

  function insert(before, placeholder, after = "", block = false) {
    setMode(narrow.matches ? "write" : form.dataset.mode === "read" ? "split" : form.dataset.mode);
    const start = source.selectionStart, end = source.selectionEnd;
    const text = source.value.slice(start, end) || placeholder;
    if (block && start && source.value[start - 1] !== "\n") before = "\n\n" + before;
    source.setRangeText(before + text + after, start, end, "end");
    source.focus();
    source.setSelectionRange(start + before.length, start + before.length + text.length);
    source.dispatchEvent(new Event("input", {bubbles:true}));
  }

  const tools = {
    heading: ["## ", "小标题", "\n\n", true], bold: ["**", "重点", "**"],
    quote: ["> ", "引用", "\n\n", true], list: ["- ", "列表项", "\n", true],
    math: ["$$\n", "x^2 + y^2", "\n$$\n\n", true],
    code: ["```python\n", "print(42)", "\n```\n\n", true],
    link: ["[", "链接文字", "](https://)"]
  };
  form.querySelectorAll("[data-tool]").forEach(button => button.onclick = () => {
    if (button.dataset.tool === "photo") files.click();
    else insert(...tools[button.dataset.tool]);
  });
  source.addEventListener("keydown", event => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "b") {
      event.preventDefault();
      insert(...tools.bold);
    }
  });

  function syncFiles() {
    const transfer = new DataTransfer();
    for (const photo of queued.values()) transfer.items.add(photo.file);
    uploads.files = transfer.files;
    schedule();
  }
  function place(key) {
    const marker = "![配图](" + key + ")";
    const offset = source.selectionEnd;
    source.setSelectionRange(offset, offset);
    insert("\n\n" + marker + "\n\n", "");
  }
  function matchImage(markdown, file) {
    const name = file.name.normalize("NFC");
    const links = [];
    const pattern = /!\[([^\]\n]*)\]\(\s*<?([^)\n]+?)>?\s*\)/g;
    for (const m of markdown.matchAll(pattern)) {
      const path = m[2].replace(/\s+["'][^"']*["']$/, "");
      if (/^(?:[a-z]+:|\/\/|photo-)/i.test(path)) continue;
      let base = path.split(/[\\/]/).pop();
      try { base = decodeURIComponent(base); } catch {}
      if (base.normalize("NFC") === name) links.push(m[0]);
    }
    return [...new Set(links)];
  }
  form.addEventListener("importphotos", event => addImages(event.detail, true));
  function addImages(images, archive = false) {
    let matched = 0;
    const error = form.querySelector("#upload-status");
    error.textContent = "";
    form.querySelector(".uploads").open = true;
    for (const file of images) {
      if (!file.type.startsWith("image/") || file.size > 5 * 1024 * 1024) {
        error.textContent = "请使用不超过 5 MB 的图片。";
        continue;
      }
      if (queued.size + gallery.querySelectorAll("input[type=checkbox]:not(:checked)").length >= 12) {
        error.textContent = "最多 12 张配图。";
        break;
      }
      const links = matchImage(source.value, file);
      if (archive && !links.length) continue;
      const key = "photo-" + Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, "0")).join("");
      const url = URL.createObjectURL(file);
      queued.set(key, {file, url});
      const originals = new Map();
      for (const link of links) {
        const marker = link.slice(0, link.indexOf("](")+2) + key + ")";
        originals.set(marker, link);
        source.value = source.value.replaceAll(link, () => marker);
      }
      const tile = document.createElement("div");
      tile.className = "photo";
      tile.dataset.key = key;
      tile.innerHTML = '<button class="place" type="button" title="插入正文"><img alt="新配图"></button><button type="button" class="discard">移除</button><input name="photo_key" type="hidden">';
      tile.querySelector("img").src = url;
      tile.querySelector("input").value = key;
      tile.querySelector(".discard").onclick = () => {
        URL.revokeObjectURL(url);
        queued.delete(key);
        tile.remove();
        for (const [marker, link] of originals) source.value = source.value.replaceAll(marker, () => link);
        source.value = source.value.replaceAll("![配图](" + key + ")", "");
        source.dispatchEvent(new Event("input", {bubbles:true}));
        syncFiles();
      };
      gallery.append(tile);
      if (links.length) matched++;
      else place(key);
    }
    if (matched) source.dispatchEvent(new Event("input", {bubbles:true}));
    if (archive || matched) {
      const msg = form.querySelector("#import-result");
      msg.textContent = "已按正文位置匹配 " + matched + " 张图片。" +
        (matched < images.length && archive ? "未引用的图片已跳过。" : "") + "请保存草稿或发布以保留图片。";
    }
    syncFiles();
  }
  gallery.onclick = event => {
    const button = event.target.closest(".place");
    if (button) {
      const photo = button.closest(".photo");
      const remove = photo.querySelector("input[type=checkbox]");
      if (remove) remove.checked = false;
      place(photo.dataset.key);
    }
  };
  files.onchange = () => {
    const selection = [...files.files];
    files.value = "";
    addImages(selection);
  };
  source.addEventListener("dragover", event => {
    if (event.dataTransfer.types.includes("Files")) event.preventDefault();
  });
  source.addEventListener("drop", event => {
    if (!event.dataTransfer.files.length) return;
    event.preventDefault();
    addImages([...event.dataTransfer.files]);
  });
  source.onpaste = event => {
    const images = [...event.clipboardData.files].filter(file => file.type.startsWith("image/"));
    if (images.length) {
      event.preventDefault();
      addImages(images);
    }
  };
  form.addEventListener("input", () => { dirty = true; });
  form.addEventListener("submit", () => { dirty = false; });
  addEventListener("beforeunload", event => {
    if (dirty) {event.preventDefault(); event.returnValue = "";}
  });
  form.querySelector(".uploads").addEventListener("change", schedule);
  source.oninvalid = () => setMode("write");
  source.oninput = schedule;
  source.addEventListener("scroll", () => {
    if (form.dataset.mode !== "split") return;
    const range = source.scrollHeight - source.clientHeight;
    if (range > 0) output.scrollTop = (output.scrollHeight - output.clientHeight) * source.scrollTop / range;
  });
  form.querySelectorAll("button[data-mode]").forEach(button => button.onclick = () => setMode(button.dataset.mode));
  function resetLayout() { setMode(narrow.matches ? "write" : "split"); }
  narrow.addEventListener("change", resetLayout);
  resetLayout();
  schedule();
});

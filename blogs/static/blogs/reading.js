document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("form[data-confirm]").forEach(form => {
    form.onsubmit = () => confirm(form.dataset.confirm);
  });
  const editor = document.querySelector(".editor");
  const paper = document.querySelector(".paper");
  const draftKey = (user, post) => "journal-draft:" + user + ":" + post;
  if (editor) {
    const key = draftKey(editor.dataset.user, editor.dataset.post || "new");
    const fields = ["title", "text", "category", "tags", "schedule"];
    const snapshot = () => Object.fromEntries(fields.map(name => [name, editor.elements[name].value]));
    const note = document.querySelector("#autosave");
    const recover = document.querySelector("#recover");
    const text = editor.elements.text;
    let old, timer, syncTimer, inFlight = null, conflict = false, submitting = false;
    const version = editor.elements.draft_version;
    const token = editor.elements.draft_token;
    function storeLocal(data) {
      localStorage.setItem(key, JSON.stringify({data, token: token.value, version: version.value}));
    }
    async function sync() {
      if (submitting || conflict) return;
      while (inFlight) {
        await inFlight;
        if (submitting || conflict) return;
      }
      const data = snapshot();
      if (!Object.values(data).some(Boolean) && version.value === "0") return;
      const payload = new URLSearchParams({...data, post: editor.dataset.post,
        draft_token: editor.elements.draft_token.value, draft_version: version.value});
      inFlight = (async () => {
        try {
          const response = await fetch(editor.dataset.sync, {
            method: "POST", body: payload,
            headers: {"X-CSRFToken":editor.elements.csrfmiddlewaretoken.value},
            signal: AbortSignal.timeout(10000)
          });
          if (response.status === 409) {
            conflict = true;
            note.textContent = "其他窗口已更新副本，请到我的文章核对";
            return;
          }
          if (!response.ok || response.redirected) throw Error();
          version.value = (await response.json()).version;
          if (JSON.stringify(snapshot()) === JSON.stringify(data)) {
            try { storeLocal(data); } catch {}
            note.textContent = "文字已同步到服务器";
          }
        } catch {
          note.textContent = "同步失败，请手动保存草稿";
        }
      })();
      await inFlight;
      inFlight = null;
    }
    function load(data) {
      for (const name of fields) editor.elements[name].value = data[name] || "";
      text.dispatchEvent(new Event("input", {bubbles:true}));
    }
    try {
      const local = JSON.parse(localStorage.getItem(key));
      old = local?.data || local;
      if (old && JSON.stringify(old) !== JSON.stringify(snapshot())) {
        recover.hidden = false;
        recover.onclick = () => {
          // On a fresh page, continue the same autosave instead of duplicating it.
          if (version.value === "0" && local.token && Number(local.version) > 0) {
            token.value = local.token;
            version.value = local.version;
          }
          load(old);
          recover.hidden = true;
        };
      }
    } catch {}
    function save() {
      try {
        storeLocal(snapshot());
        if (!conflict) note.textContent = "文字已暂存于本机";
      } catch { note.textContent = "本地保存失败，请手动保存草稿"; }
    }
    editor.addEventListener("input", () => {
      clearTimeout(timer);
      timer = setTimeout(save, 450);
      clearTimeout(syncTimer);
      syncTimer = setTimeout(sync, 1600);
    });
    editor.addEventListener("submit", async event => {
      clearTimeout(timer);
      clearTimeout(syncTimer);
      save();
      if (submitting) return;
      submitting = true;
      if (inFlight) {
        event.preventDefault();
        const button = event.submitter;
        await inFlight;
        if (editor.checkValidity()) editor.requestSubmit(button || undefined);
        else submitting = false;
      }
    });
    window.addEventListener("online", () => { if (syncTimer) sync(); });
    const versions = document.querySelector("#history");
    if (versions) versions.onchange = () => {
      if (versions.value && confirm("将旧版文字加载到编辑器？保存后才会更新文章。")) {
        load(JSON.parse(document.querySelector("#versions").textContent)[versions.value].data);
      }
      versions.value = "";
    };
    const picker = document.querySelector("#mdfile");
    document.querySelector("#import").onclick = () => picker.click();
    picker.onchange = async () => {
      const file = picker.files[0];
      if (!file) return;
      picker.value = "";
      if (/\.zip$/i.test(file.name)) {
        if (file.size > 32 * 1024**2) { note.textContent = "请选择 32 MB 以内的压缩包"; return; }
        if (text.value && !confirm("用压缩包里的文章替换当前正文？")) return;
        const body = new FormData();
        body.append("archive", file);
        const button = document.querySelector("#import");
        button.disabled = true;
        const before = text.value;
        note.textContent = "正在读取文档和图片…";
        try {
          const response = await fetch(picker.dataset.unpack, {method:"POST", body,
            headers:{"X-CSRFToken":editor.elements.csrfmiddlewaretoken.value}});
          if (response.redirected) throw Error("请重新登录。");
          const result = await response.json();
          if (!response.ok) throw Error(result.error);
          const photos = result.images.map(i => new File([Uint8Array.from(atob(i.data), c => c.charCodeAt(0))],
            i.name, {type:i.type}));
          if (text.value !== before || editor.querySelectorAll("#gallery .photo").length + photos.length > 12) {
            throw Error("正文已变动或图片超过 12 张，请在空白编辑器导入。");
          }
          load({...snapshot(), title:editor.elements.title.value || result.title, text:result.text});
          editor.dispatchEvent(new CustomEvent("importphotos",{detail:photos}));
        } catch (e) { note.textContent = e instanceof SyntaxError ? "导入失败，请检查服务器上传限制。" : e.message; }
        finally { button.disabled = false; }
        return;
      }
      if (file.size > 1500000) {note.textContent = "请选择 1.5 MB 以内的文件"; return;}
      if (text.value && !confirm("替换当前正文？")) return;
      load({...snapshot(), title: editor.elements.title.value || file.name.replace(/\.[^.]+$/, ""), text: await file.text()});
    };
    const focus = document.querySelector("#focus");
    const desk = editor.closest(".desk");
    focus.onclick = () => {
      focus.textContent = desk.classList.toggle("focus") ? "退出专注" : "专注写作";
      window.scrollTo(0,0);
    };
    editor.addEventListener("invalid", () => { if (desk.classList.contains("focus")) focus.click(); }, true);
    document.addEventListener("keydown", event => {
      if (event.key === "Escape" && desk.classList.contains("focus")) focus.click();
    });
  }
  if (paper) {
    const {id,user,clean} = paper.dataset;
    const key = "reading:" + user + ":" + id;
    try {
      if (clean) {
        const localKey = draftKey(user, clean);
        const local = JSON.parse(localStorage.getItem(localKey));
        if (!local?.token || local.token === paper.dataset.token) localStorage.removeItem(localKey);
      }
      const last = Number(localStorage.getItem(key));
      if (!location.hash && !clean && last > 450) {
        const jump = document.createElement("button");
        jump.className = "quiet";
        jump.textContent = "　继续上次阅读 ↓";
        jump.onclick = () => {scrollTo(0,last); jump.remove();};
        paper.querySelector(".back").after(jump);
      }
    } catch {}
    addEventListener("pagehide", () => {
      try {localStorage.setItem(key, String(scrollY));} catch {}
    });
    const links = [...paper.querySelectorAll(".toc a")];
    function active() {
      const target = links.filter(a => document.querySelector(a.hash).getBoundingClientRect().top < 155).pop() || links[0];
      for (const link of links) {
        if (link === target) link.setAttribute("aria-current","location");
        else link.removeAttribute("aria-current");
      }
    }
    active();
    addEventListener("scroll",active,{passive:true});
    const dialog = document.querySelector("#zoom");
    const image = dialog.querySelector("img");
    paper.querySelectorAll(".prose img,.banner").forEach(img => {
      img.onclick = event => {
        event.preventDefault();
        image.src=img.src;
        image.alt=img.alt;
        dialog.classList.remove("expanded");
        dialog.showModal();
      };
    });
    dialog.onclick = event => {
      if (event.target===image) dialog.classList.toggle("expanded");
      else dialog.close();
    };
  }
  const term = document.querySelector("#search")?.value;
  if (term) {
    const regex = new RegExp(term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "ig");
    document.querySelectorAll(".entry h2 a,.entry .excerpt,.entry .tag").forEach(el => {
      const value=el.textContent;
      let end=0;
      el.replaceChildren();
      for (const m of value.matchAll(regex)) {
        const mark=document.createElement("mark");
        mark.textContent=m[0];
        el.append(value.slice(end,m.index),mark);
        end=m.index+m[0].length;
      }
      el.append(value.slice(end));
    });
  }
});

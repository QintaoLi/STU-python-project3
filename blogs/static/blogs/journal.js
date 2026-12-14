const diagramScript = new URL(document.currentScript.dataset.mermaid, location.href).href;
const root = document.documentElement;
const theme = document.querySelector(".theme");
function showTheme() {
  const dark = root.dataset.theme === "dark";
  theme.setAttribute("aria-pressed", String(dark));
  theme.title = dark ? "切换浅色模式" : "切换深色模式";
}
showTheme();
theme.addEventListener("click", () => {
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
  try { localStorage.setItem("theme", root.dataset.theme); } catch {}
  showTheme();
});

const search = document.querySelector(".archive .search");
if (search) {
  search.querySelector("select").addEventListener("change", () => search.requestSubmit());
  if (location.hash === "#search") search.querySelector("#search").focus();
}

const backTop = document.querySelector(".back-top");
function checkScroll() {
  backTop.hidden = scrollY < 400;
  document.querySelector("header").classList.toggle("scrolled", scrollY > 8);
}
addEventListener("scroll", checkScroll, {passive: true});
checkScroll();

const prose = document.querySelector(".paper .prose");
if (prose) {
  const headings = prose.querySelectorAll("h1,h2,h3,h4");
  const toc = document.querySelector(".toc");
  if (headings.length > 1) {
    toc.hidden = false;
    headings.forEach((heading, i) => {
      heading.id = "section-" + (i + 1);
      const item = document.createElement("li");
      const link = document.createElement("a");
      link.textContent = heading.textContent;
      link.href = "#" + heading.id;
      item.append(link);
      toc.querySelector("ol").append(item);
    });
  }
  enhanceArticle(prose);
  const bar = document.querySelector(".progress");
  function updateProgress() {
    const distance = prose.getBoundingClientRect().bottom + scrollY - innerHeight;
    bar.style.transform = "scaleX(" + (distance > 0 ? Math.min(1, scrollY / distance) : 1) + ")";
  }
  addEventListener("scroll", updateProgress, {passive:true});
  addEventListener("resize", updateProgress);
  new ResizeObserver(updateProgress).observe(document.body);
  updateProgress();
}

function enhanceArticle(prose) {
  if (window.katex) {
    prose.querySelectorAll(".math").forEach(el => {
      katex.render(el.textContent, el, {
        displayMode: el.tagName === "DIV", throwOnError: false, trust: false,
        maxSize: 20, maxExpand: 500
      });
    });
  }
  prose.querySelectorAll("pre code").forEach(code => {
    const lines = code.innerHTML.replace(/\n$/, "").split("\n");
    code.classList.add("numbered");
    code.innerHTML = lines.map(line => '<span class="code-line">' + line + '</span>').join("\n");
  });
  prose.querySelectorAll(".draw").forEach(button => button.onclick = () => {
    const snippet = button.closest(".snippet");
    const frame = document.createElement("iframe");
    frame.title = "Mermaid 图表";
    frame.setAttribute("sandbox","allow-scripts");
    frame.referrerPolicy = "no-referrer";
    frame.style.cssText = "border:0;width:100%;height:360px;background:white";
    const data = JSON.stringify(snippet.querySelector("code").textContent).replaceAll("<","\\u003c");
    const nonce = crypto.getRandomValues(new Uint32Array(4)).join("");
    frame.srcdoc = `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'nonce-${nonce}'; style-src 'unsafe-inline'; img-src data:">
      <div id="graph">正在绘制图表…</div>
      <script nonce="${nonce}" src="${diagramScript}"></script>
      <script nonce="${nonce}">
        const graph=document.getElementById("graph");
        async function draw(){
          try {
            mermaid.initialize({startOnLoad:false,securityLevel:"strict",maxEdges:300});
            graph.innerHTML=(await mermaid.render("diagram",${data})).svg;
          } catch {
            graph.textContent="未能绘制图表，请检查 Mermaid 语法。";
          }
        }
        draw();
      </script>`;
    snippet.after(frame);
    button.textContent = "收起图表";
    button.onclick = () => {
      frame.hidden = !frame.hidden;
      button.textContent = frame.hidden ? "查看图表" : "收起图表";
    };
  });
  prose.querySelectorAll(".copy").forEach(button => {
    button.addEventListener("click", async () => {
      const code = button.closest(".snippet").querySelector("code");
      try {
        await navigator.clipboard.writeText(code.textContent);
        button.textContent = "已复制";
      } catch {
        const range = document.createRange();
        range.selectNodeContents(code);
        window.getSelection().removeAllRanges();
        window.getSelection().addRange(range);
        button.textContent = "已选中，请手动复制";
      }
      setTimeout(() => {button.textContent = "复制代码";}, 2200);
    });
  });

}

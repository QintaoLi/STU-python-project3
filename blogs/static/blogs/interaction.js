const discussion = document.querySelector(".discussion");
const composer = discussion?.querySelector(".comment-form");
if (composer) {
  const target = composer.querySelector(".reply-target");
  const submit = composer.querySelector(".button");
  function choose(button) {
    composer.elements.parent.value = button?.dataset.parent || "";
    target.hidden = !button;
    target.querySelector("span").textContent = button ? "回复 " + button.dataset.name : "";
    submit.textContent = button ? "发送回复" : "发表评论";
    composer.querySelector("textarea").focus({preventScroll:true});
    composer.scrollIntoView({block:"center"});
  }
  discussion.querySelectorAll(".reply").forEach(button => button.onclick = () => choose(button));
  target.querySelector("button").onclick = () => choose(null);
  if (location.search.includes("reply=1") && /^#comment-\d+$/.test(location.hash)) {
    const button = document.querySelector(location.hash + " .reply");
    if (button) choose(button);
  }
}

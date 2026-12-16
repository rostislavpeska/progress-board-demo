"use strict";
const byId = id => document.getElementById(id);
const choiceButtons = [byId("accept"), byId("refuse"), byId("neither")].filter(Boolean);
const note = byId("note"), input = byId("file"), preview = byId("preview");
const copy = byId("copy"), save = byId("save"), share = byId("share");
const say = message => { byId("status").textContent = message; };
const item = byId("review-item").textContent;
const scope = item + " · " + byId("scope").textContent;
const decision = choiceButtons.length >= 2;
const filename = item === "F02" && scope.includes("Cube scale test v1") ? "F02-scale-reply.json" : item + "-reply.json";
let choice = decision ? "" : "Comment", photo = null;
const answer = () => scope + "\n" + choice + (note.value.trim() ? "\n" + note.value.trim() : "");
function refresh() {
  copy.disabled = save.disabled = share.disabled = decision ? !choice : !(note.value.trim() || photo);
  share.hidden = !navigator.share || Boolean(photo && !navigator.canShare?.({files:[photo]}));
  copy.textContent = photo ? "Copy text only" : "Copy answer";
  byId("remove").hidden = !photo;
  byId("pick").textContent = photo ? "Replace picture" : "Add a picture";
  if (!decision) {
    say(save.disabled ? "Add a note or picture to prepare feedback." : "Your comment is on this device only.");
    return;
  }
  say(choice ? choice + " selected. Your reply is on this device only." : "Choose an answer above.");
}
for (const button of choiceButtons) button.onclick = () => {
  choice = button.textContent;
  for (const other of choiceButtons) other.setAttribute("aria-pressed", String(button === other));
  refresh();
};
note.oninput = refresh;
function setPhoto(file) {
  input.value = "";
  if (file && (!["image/png","image/jpeg","image/webp"].includes(file.type) || !file.size || file.size > 10000000)) {
    say("Choose a PNG, JPEG or WebP up to 10 MB." + (photo ? " The previous picture is still selected." : ""));
    return;
  }
  if (photo) URL.revokeObjectURL(preview.src);
  photo = file;
  if (photo) preview.src = URL.createObjectURL(photo);
  else preview.removeAttribute("src");
  preview.hidden = !photo;
  refresh();
}
input.onchange = () => { if (input.files.length) setPhoto(input.files[0]); };
byId("pick").onclick = () => input.click();
byId("remove").onclick = () => setPhoto(null);
preview.onerror = () => { setPhoto(null); say("This picture could not be opened. Try another."); };
note.onpaste = event => {
  const file = event.clipboardData?.files?.[0];
  if (file) { event.preventDefault(); setPhoto(file); }
};
copy.onclick = async () => {
  try {
    await navigator.clipboard.writeText(answer());
    say(photo ? "Text copied. Attach the picture separately in chat or use Save reply." : "Copied. Paste your answer in the build chat.");
  } catch { say("Copy is unavailable. Use Save reply and attach the file in chat."); }
};
share.onclick = async () => {
  try {
    await navigator.share({text:answer(), ...(photo ? {files:[photo]} : {})});
    say("Check that the reply reached the build chat.");
  } catch (error) { say(error.name === "AbortError" ? "Sharing cancelled." : "Use Save reply and attach the file in chat."); }
};
function readImage(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}
save.onclick = async () => {
  try {
    const record = {item, scope, decision:choice, note:note.value.trim(),
      picture: photo ? await readImage(photo) : null};
    const url = URL.createObjectURL(new Blob([JSON.stringify(record)], {type:"application/json"}));
    const a = document.createElement("a");
    a.href = url; a.download = filename;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
    say("Attach " + filename + " in the build chat. Nothing was sent by this page.");
  } catch { say("Could not save. Copy the text and attach the picture separately."); }
};
refresh();

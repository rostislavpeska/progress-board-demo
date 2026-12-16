// Exercise decisions and local reply export without a browser or a network.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const { test } = require("node:test");
const source = fs.readFileSync(__dirname + "/review/controls.js", "utf8");

function page(item="F02", canDecide=true, third=false) {
  const ui = {};
  const data = {};
  const document = {
    getElementById(id) {
      if (id === "neither") return third ? ui.neither ??= {textContent:"Neither", setAttribute(k,v){ this[k]=v; }} : null;
      if (!canDecide && (id === "accept" || id === "refuse")) return null;
      if (id === "review-item") return {textContent:item};
      if (id === "scope") return {textContent:item === "F02" ? "Cube scale test v1 only · Complex scene still open" : "Image v1"};
      return ui[id] ??= {value:"", textContent:id === "accept" ? "Accept" : "Refuse",
        setAttribute(name, val) { this[name] = val; },
        removeAttribute(name) { delete this[name]; }};
    },
    body: {appendChild() {}},
    createElement() { return {click(){data.filename = this.download;}, remove(){}}; }
  };
  const navigator = {
    clipboard:{writeText(v) { data.copied = v; }},
    share(v) { data.shared = v; },
    canShare() { return true; }
  };
  const URL = {createObjectURL(v) { data.blob = v; return "blob:local"; }, revokeObjectURL() {}};
  class FileReader {
    readAsDataURL(f) { this.result = f.data; this.onload(); }
  }
  vm.runInNewContext(source, {document, navigator, URL, FileReader, Blob, setTimeout(){}});
  return {ui, data, navigator};
}

test("the lighting options can be declined without accepting either", async () => {
  const {ui,data}=page("F06",true,true);
  ui.accept.onclick();
  ui.neither.onclick();
  await ui.copy.onclick();
  assert.equal(ui.accept["aria-pressed"], "false");
  assert.match(data.copied, /^F06 .*\nNeither$/);
});

test("decisions are exclusive and refer only to this comparison", async () => {
  const {ui, data} = page();
  assert.ok(ui.copy.disabled && ui.save.disabled && ui.share.disabled);
  ui.accept.onclick();
  await ui.copy.onclick();
  assert.match(data.copied, /F02.*v1.*Complex scene still open\nAccept/);
  ui.refuse.onclick();
  ui.note.value = "More room, please";
  ui.note.oninput();
  assert.equal(ui.accept["aria-pressed"], "false");
  assert.equal(ui.refuse["aria-pressed"], "true");
  await ui.save.onclick();
  assert.equal(data.filename, "F02-scale-reply.json");
  const reply = JSON.parse(await data.blob.text());
  assert.equal(reply.decision, "Refuse");
  assert.equal(reply.note, ui.note.value);
  assert.equal(reply.picture, null);
  assert.equal(data.shared, undefined);
});

test("photo stays local, supports removal and exports with the selected decision", async () => {
  const {ui, data, navigator} = page();
  ui.accept.onclick();
  const pic = {type:"image/png", size:96, data:"data:image/png;base64,AA=="};
  ui.file.files = [pic];
  ui.file.onchange();
  assert.equal(ui.preview.hidden, false);
  assert.equal(data.shared, undefined);
  await ui.save.onclick();
  assert.equal(JSON.parse(await data.blob.text()).picture, pic.data);
  await ui.share.onclick();
  assert.equal(data.shared.files[0], pic);
  ui.remove.onclick();
  assert.equal(ui.preview.hidden, true);
  await ui.save.onclick();
  assert.equal(JSON.parse(await data.blob.text()).picture, null);
  navigator.share = undefined;
  ui.note.onpaste({preventDefault(){}, clipboardData:{files:[pic]}});
  assert.equal(ui.share.hidden, true);
  await ui.copy.onclick();
  assert.ok(ui.status.textContent.includes("separately"));
  ui.remove.onclick();
  for (const f of [{type:"text/html",size:5},{type:"image/png",size:10000001}]) {
    ui.file.files = [f];
    ui.file.onchange();
    assert.equal(ui.preview.hidden, true);
  }
});

test("each real preview identifies its own reply", async () => {
  for (const id of ["F03", "F04"]) {
    const {ui,data} = page(id);
    ui.refuse.onclick();
    await ui.copy.onclick();
    assert.equal(data.copied, id + " · Image v1\nRefuse");
    await ui.save.onclick();
    const reply = JSON.parse(await data.blob.text());
    assert.equal(reply.item, id);
    assert.equal(data.filename, id + "-reply.json");
  }
});

test("an evidence-free detail takes a note or picture without a verdict", async () => {
  const {ui,data} = page("F25", false);
  assert.ok(ui.copy.disabled && ui.share.disabled && ui.save.disabled);
  ui.note.value = "   ";
  ui.note.oninput();
  assert.ok(ui.copy.disabled);
  ui.note.value = "Please compare versions";
  ui.note.oninput();
  assert.equal(ui.copy.disabled, false);
  await ui.copy.onclick();
  assert.match(data.copied, /^F25 .*\nComment\nPlease compare versions/);
  ui.note.value = "";
  ui.file.files = [{type:"image/png", size:96, data:"data:image/png;base64,AA=="}];
  ui.file.onchange();
  assert.equal(ui.save.disabled, false);
  await ui.save.onclick();
  const reply = JSON.parse(await data.blob.text());
  assert.equal(reply.item, "F25");
  assert.equal(reply.decision, "Comment");
  assert.ok(reply.picture);
  ui.remove.onclick();
  assert.ok(ui.save.disabled);
});

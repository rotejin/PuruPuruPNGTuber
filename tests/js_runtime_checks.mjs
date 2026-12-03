// SPDX-License-Identifier: Apache-2.0
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const source = readFileSync(new URL("../app.js", import.meta.url), "utf8");
const standaloneSource = readFileSync(
  new URL("../standalone_drawing_avatar_export/standalone-drawing-avatar.js", import.meta.url),
  "utf8"
);

// openIndex の括弧に対応する閉じ括弧を探す（文字列・コメントの中は飛ばす）。
function findBlockEnd(text, openIndex, openChar = "{", closeChar = "}") {
  let depth = 0;
  let quote = null;
  let escaped = false;
  let lineComment = false;
  let blockComment = false;
  for (let index = openIndex; index < text.length; index += 1) {
    const char = text[index];
    const next = text[index + 1] || "";

    if (lineComment) {
      if (char === "\n") lineComment = false;
      continue;
    }
    if (blockComment) {
      if (char === "*" && next === "/") {
        blockComment = false;
        index += 1;
      }
      continue;
    }
    if (quote) {
      if (escaped) escaped = false;
      else if (char === "\\") escaped = true;
      else if (char === quote) quote = null;
      continue;
    }

    if (char === "/" && next === "/") {
      lineComment = true;
      index += 1;
      continue;
    }
    if (char === "/" && next === "*") {
      blockComment = true;
      index += 1;
      continue;
    }
    if (char === '"' || char === "'" || char === "`") {
      quote = char;
      continue;
    }
    if (char === openChar) depth += 1;
    if (char === closeChar) {
      depth -= 1;
      if (depth === 0) return index;
    }
  }
  throw new Error("Could not find block end");
}

function findStatementEnd(text, startIndex) {
  let paren = 0;
  let square = 0;
  let brace = 0;
  let quote = null;
  let escaped = false;
  let lineComment = false;
  let blockComment = false;
  for (let index = startIndex; index < text.length; index += 1) {
    const char = text[index];
    const next = text[index + 1] || "";

    if (lineComment) {
      if (char === "\n") lineComment = false;
      continue;
    }
    if (blockComment) {
      if (char === "*" && next === "/") {
        blockComment = false;
        index += 1;
      }
      continue;
    }
    if (quote) {
      if (escaped) escaped = false;
      else if (char === "\\") escaped = true;
      else if (char === quote) quote = null;
      continue;
    }

    if (char === "/" && next === "/") {
      lineComment = true;
      index += 1;
      continue;
    }
    if (char === "/" && next === "*") {
      blockComment = true;
      index += 1;
      continue;
    }
    if (char === '"' || char === "'" || char === "`") {
      quote = char;
      continue;
    }
    if (char === "(") paren += 1;
    else if (char === ")") paren -= 1;
    else if (char === "[") square += 1;
    else if (char === "]") square -= 1;
    else if (char === "{") brace += 1;
    else if (char === "}") brace -= 1;
    else if (char === ";" && paren === 0 && square === 0 && brace === 0) return index;
  }
  throw new Error("Could not find statement end");
}

function extractFunction(signature, text = source) {
  const start = text.indexOf(signature);
  if (start < 0) throw new Error(`Missing function: ${signature}`);
  // 引数の分割代入（({ reason = "" } = {})）の { を本体と取り違えないよう、引数の ) の後から本体を探す。
  const paramsOpen = text.indexOf("(", start);
  const firstBrace = text.indexOf("{", start);
  const bodySearchFrom = paramsOpen >= 0 && paramsOpen < firstBrace ? findBlockEnd(text, paramsOpen, "(", ")") : start;
  const open = text.indexOf("{", bodySearchFrom);
  const end = findBlockEnd(text, open);
  return text.slice(start, end + 1);
}

function extractConst(name, text = source) {
  const marker = `const ${name} =`;
  const start = text.indexOf(marker);
  if (start < 0) throw new Error(`Missing const: ${name}`);
  const end = findStatementEnd(text, start);
  return text.slice(start, end + 1);
}

const definitions = [
  extractConst("MAX_JSON_SANITIZE_DEPTH"),
  extractConst("MAX_JSON_KEYS_PER_OBJECT"),
  extractConst("MAX_JSON_ARRAY_LENGTH"),
  extractConst("MAX_JSON_STRING_LENGTH"),
  extractConst("MAX_JSON_DATA_URL_STRING_LENGTH"),
  extractConst("MAX_JSON_NODE_COUNT"),
  extractConst("FORBIDDEN_JSON_KEYS"),
  extractConst("MAX_AVATAR_IMAGE_EDGE"),
  extractConst("MAX_AVATAR_IMAGE_PIXELS"),
  extractConst("MAX_ITEM_IMAGE_FILE_SIZE"),
  extractConst("MAX_PACKAGE_ITEM_IMAGE_FILE_SIZE"),
  extractConst("MAX_OBS_SNAPSHOT_AVATAR_IMAGE_DATA_URL_SIZE"),
  extractConst("MAX_ITEM_IMAGE_EDGE"),
  extractConst("MAX_ITEM_IMAGE_PIXELS"),
  extractConst("MAX_ITEM_LAYER_COUNT"),
  extractConst("PNG_DATA_URL_PREFIX"),
  extractConst("PNG_BASE64_SIGNATURE"),
  extractConst("MAX_OBS_SNAPSHOT_ITEM_IMAGE_DATA_URL_SIZE"),
  extractConst("MAX_OBS_SNAPSHOT_DATA_URL_SIZE"),
  extractConst("MAX_PURUPURU_PACKAGE_SIZE"),
  extractConst("MAX_PURUPURU_UNZIPPED_SIZE"),
  extractConst("MAX_PURUPURU_ENTRY_COUNT"),
  extractConst("MAX_PURUPURU_MANIFEST_JSON_BYTES"),
  extractConst("MAX_PURUPURU_SETTINGS_JSON_BYTES"),
  extractConst("MAX_THUMBNAIL_BYTES"),
  extractConst("MAX_THUMBNAIL_EDGE"),
  extractConst("ZIP_LOCAL_FILE_HEADER_SIG"),
  extractConst("ZIP_CENTRAL_DIRECTORY_SIG"),
  extractConst("ZIP_END_OF_CENTRAL_DIRECTORY_SIG"),
  extractConst("ZIP_UTF8_FLAG"),
  extractConst("ZIP_STORE_METHOD"),
  extractConst("AVATAR_PACKAGE_ASSETS"),
  extractFunction("function sanitizeImportedJsonValue("),
  extractFunction("function jsonByteSize("),
  extractFunction("function parseSettingsJson("),
  extractFunction("function parseSettingsJsonBytes("),
  extractFunction("function textToU8("),
  extractFunction("function u8ToText("),
  "let crc32Table = null;",
  extractFunction("function getCrc32Table("),
  extractFunction("function crc32("),
  extractFunction("function zipDateParts("),
  extractFunction("function concatU8("),
  extractFunction("function assertSafePackagePath("),
  extractFunction("function buildStoredZip("),
  extractFunction("function findZipEndOfCentralDirectory("),
  extractFunction("async function unzipPuruPuruPackage("),
  extractFunction("function normalizePngDataUrl("),
  extractFunction("function validatePngDataUrl("),
  extractFunction("function u8ToPngDataUrl("),
  extractFunction("function dataUrlToU8("),
  extractFunction("function pngDataUrlByteLength("),
  extractFunction("function trimmedItemFitsImportLimit("),
  extractFunction("function assertObsSnapshotLoadable("),
  extractFunction("function cloneJsonValue("),
  extractFunction("function pngU8ToBlob("),
  extractFunction("function assertPngU8("),
  extractFunction("function pngU8Dimensions("),
  extractFunction("function validateAvatarImageSize("),
  extractFunction("function validateItemImageU8("),
  extractFunction("function validateThumbnailU8("),
  extractFunction("function avatarImageDimensions("),
  extractFunction("function validateAvatarImageDimensions("),
  `async function loadPngImageFromU8(u8, name = "PNG") {
  const size = validateAvatarImageSize(pngU8Dimensions(u8, name), name);
  return { naturalWidth: size.w, naturalHeight: size.h, width: size.w, height: size.h };
}` ,
  extractFunction("async function parsePuruPuruPackageBlob("),
].join("\n\n");

const testProgram = `
${definitions}

(async () => {

function expectThrow(fn, pattern) {
  let thrown = null;
  try {
    fn();
  } catch (error) {
    thrown = error;
  }
  assert.ok(thrown, "Expected function to throw");
  if (pattern) assert.match(String(thrown.message), pattern);
}

async function expectReject(fn, pattern) {
  let thrown = null;
  try {
    await fn();
  } catch (error) {
    thrown = error;
  }
  assert.ok(thrown, "Expected promise to reject");
  if (pattern) assert.match(String(thrown.message), pattern);
}

function indexOfBytes(haystack, needle) {
  outer: for (let i = 0; i <= haystack.length - needle.length; i += 1) {
    for (let j = 0; j < needle.length; j += 1) {
      if (haystack[i + j] !== needle[j]) continue outer;
    }
    return i;
  }
  return -1;
}

function replaceAllBytes(buffer, from, to) {
  assert.equal(from.length, to.length, "replacement must keep ZIP header lengths stable");
  let index = 0;
  let count = 0;
  while (index <= buffer.length - from.length) {
    const found = indexOfBytes(buffer.subarray(index), from);
    if (found < 0) break;
    const absolute = index + found;
    buffer.set(to, absolute);
    index = absolute + to.length;
    count += 1;
  }
  assert.ok(count >= 2, "expected local and central filenames to be replaced");
}

function jsonBytes(value) {
  return textToU8(JSON.stringify(value));
}

function tinyPngBytes(width = 900, height = 900) {
  const u8 = new Uint8Array(24);
  u8.set([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a], 0);
  const view = new DataView(u8.buffer);
  view.setUint32(8, 13, false);
  u8.set([0x49, 0x48, 0x44, 0x52], 12);
  view.setUint32(16, width, false);
  view.setUint32(20, height, false);
  return u8;
}

function minimalPackageBlob({ manifestPatch = {}, settingsPatch = {}, extraFiles = {}, omitManifest = false, omitSettings = false } = {}) {
  const manifest = {
    format: "purupuru-avatar-package",
    settings: "settings.json",
    thumbnail: "thumbnail.png",
    avatar: { ...AVATAR_PACKAGE_ASSETS },
    ...manifestPatch,
  };
  const files = Object.create(null);
  if (!omitManifest) files["manifest.json"] = jsonBytes(manifest);
  if (!omitSettings) files["settings.json"] = jsonBytes({ state: {}, itemLayers: [], ...settingsPatch });
  for (const path of Object.values(AVATAR_PACKAGE_ASSETS)) files[path] = tinyPngBytes();
  files["thumbnail.png"] = tinyPngBytes();
  for (const [path, data] of Object.entries(extraFiles)) files[path] = data;
  return new Blob([buildStoredZip(files)], { type: "application/vnd.purupuru.avatar+zip" });
}

assert.equal(assertSafePackagePath("settings.json"), "settings.json");
assert.equal(assertSafePackagePath("avatar/body.png"), "avatar/body.png");
for (const unsafe of ["../settings.json", "/absolute.png", "C:/temp/a.png", "avatar\\\\body.png", "avatar//body.png", "avatar/./body.png", ""]) {
  expectThrow(() => assertSafePackagePath(unsafe), /不正/);
}

const polluted = sanitizeImportedJsonValue(JSON.parse('{"safe":1,"__proto__":{"polluted":true},"nested":{"constructor":1},"arr":[{"prototype":2,"ok":3}]}'));
assert.equal(polluted.safe, 1);
assert.equal(Object.prototype.polluted, undefined);
assert.equal(Object.prototype.hasOwnProperty.call(polluted, "__proto__"), false);
assert.equal(Object.prototype.hasOwnProperty.call(polluted.nested, "constructor"), false);
assert.equal(Object.prototype.hasOwnProperty.call(polluted.arr[0], "prototype"), false);
assert.equal(polluted.arr[0].ok, 3);
let deep = {};
let cursor = deep;
for (let i = 0; i < 40; i += 1) {
  cursor.next = {};
  cursor = cursor.next;
}
expectThrow(() => sanitizeImportedJsonValue(deep), /階層/);
expectThrow(() => sanitizeImportedJsonValue(Array(MAX_JSON_ARRAY_LENGTH + 1).fill(0)), /配列/);
const wide = {};
for (let i = 0; i <= MAX_JSON_KEYS_PER_OBJECT; i += 1) {
  wide["k" + i] = i;
}
expectThrow(() => sanitizeImportedJsonValue(wide), /項目数/);
expectThrow(() => sanitizeImportedJsonValue("x".repeat(MAX_JSON_STRING_LENGTH + 1)), /文字列/);
assert.equal(
  sanitizeImportedJsonValue(PNG_DATA_URL_PREFIX + "A".repeat(MAX_JSON_STRING_LENGTH + 1)).length,
  PNG_DATA_URL_PREFIX.length + MAX_JSON_STRING_LENGTH + 1
);
expectThrow(() => sanitizeImportedJsonValue(PNG_DATA_URL_PREFIX + "A".repeat(MAX_JSON_DATA_URL_STRING_LENGTH + 1)), /文字列/);
const manyNodes = Array.from({ length: MAX_JSON_ARRAY_LENGTH }, () => Array.from({ length: 26 }, () => 0));
expectThrow(() => sanitizeImportedJsonValue(manyNodes), /要素数/);
expectThrow(() => parseSettingsJson('{"x":1}'.padEnd(MAX_PURUPURU_SETTINGS_JSON_BYTES + 1, " ")), /大きすぎ/);
expectThrow(() => parseSettingsJsonBytes(textToU8("{}".padEnd(MAX_PURUPURU_MANIFEST_JSON_BYTES + 1, " ")), "manifest.json", MAX_PURUPURU_MANIFEST_JSON_BYTES), /大きすぎ/);

const pngUrl = PNG_DATA_URL_PREFIX + PNG_BASE64_SIGNATURE + "AAAA";
assert.equal(validatePngDataUrl(pngUrl, "PNG"), pngUrl);
expectThrow(() => validatePngDataUrl("data:text/plain;base64,AAAA", "PNG"), /PNG/);
expectThrow(() => validatePngDataUrl(PNG_DATA_URL_PREFIX + "AAAA", "PNG"), /PNG/);
expectThrow(() => validatePngDataUrl(pngUrl, "PNG", 12), /大きすぎ/);
assert.deepEqual(pngU8Dimensions(tinyPngBytes(320, 240), "PNG"), { w: 320, h: 240 });
validateThumbnailU8(tinyPngBytes(320, 240), "thumbnail.png");
expectThrow(() => validateThumbnailU8(tinyPngBytes(MAX_THUMBNAIL_EDGE + 1, 1), "thumbnail.png"), /寸法/);
expectThrow(() => validateAvatarImageSize({ w: MAX_AVATAR_IMAGE_EDGE + 1, h: 1 }, "PNG"), /大きすぎ/);
expectThrow(() => validateAvatarImageSize({ w: MAX_AVATAR_IMAGE_EDGE, h: MAX_AVATAR_IMAGE_EDGE + 1 }, "PNG"), /大きすぎ/);
expectThrow(() => pngU8Dimensions(new Uint8Array([0x89, 0x50, 0x4e, 0x47]), "PNG"), /PNG/);

assert.equal(crc32(textToU8("123456789")), 0xcbf43926);

const goodZip = buildStoredZip({ "settings.json": textToU8("{}") });
const unzipped = await unzipPuruPuruPackage(goodZip);
assert.equal(u8ToText(unzipped["settings.json"]), "{}");

const crcZip = new Uint8Array(buildStoredZip({ "settings.json": textToU8('{"ok":true}') }));
const dataPos = indexOfBytes(crcZip, textToU8('{"ok":true}'));
assert.ok(dataPos >= 0);
crcZip[dataPos] ^= 1;
await expectReject(() => unzipPuruPuruPackage(crcZip), /CRC/);

const methodZip = new Uint8Array(buildStoredZip({ "settings.json": textToU8("{}") }));
const methodEocdOffset = findZipEndOfCentralDirectory(methodZip);
const methodCentralOffset = new DataView(methodZip.buffer, methodZip.byteOffset + methodEocdOffset, 22).getUint32(16, true);
new DataView(methodZip.buffer, methodZip.byteOffset + methodCentralOffset, 46).setUint16(10, 8, true);
await expectReject(() => unzipPuruPuruPackage(methodZip), /圧縮ZIP/);

const traversalZip = new Uint8Array(buildStoredZip({ "aa/settings.json": textToU8("{}") }));
replaceAllBytes(traversalZip, textToU8("aa/settings.json"), textToU8("../settings.json"));
await expectReject(() => unzipPuruPuruPackage(traversalZip), /不正/);

const manyFiles = Object.create(null);
for (let i = 0; i <= MAX_PURUPURU_ENTRY_COUNT; i += 1) {
  manyFiles["files/" + i + ".txt"] = textToU8(String(i));
}
await expectReject(() => unzipPuruPuruPackage(buildStoredZip(manyFiles)), /ファイル数/);

const parsed = await parsePuruPuruPackageBlob(minimalPackageBlob());
assert.equal(parsed.settingsPayload.avatarImageSize.width, 900);
assert.equal(parsed.settingsPayload.avatarImageSize.height, 900);
assert.equal(Object.keys(parsed.avatarImageBlobs).length, Object.keys(AVATAR_PACKAGE_ASSETS).length);

const tooManyItemLayers = Array.from({ length: MAX_ITEM_LAYER_COUNT + 5 }, (_, index) => ({
  id: index + 1,
  name: "item " + (index + 1),
  file: "items/shared.png",
}));
const cappedItems = await parsePuruPuruPackageBlob(minimalPackageBlob({
  settingsPatch: { itemLayers: tooManyItemLayers },
  extraFiles: { "items/shared.png": tinyPngBytes(32, 32) },
}));
assert.equal(cappedItems.settingsPayload.itemLayers.length, MAX_ITEM_LAYER_COUNT);
assert.equal(cappedItems.hydratedSettingsPayload.itemLayers.length, MAX_ITEM_LAYER_COUNT);
assert.equal(Object.keys(cappedItems.itemImageBlobs).length, MAX_ITEM_LAYER_COUNT);

// 以前の版が書き出した、3MB を越えるアイテム（透明な余白を切って描き直した物）も読める。12MB を越える物は断る。
function pngOfSize(byteLength) {
  const u8 = new Uint8Array(byteLength);
  u8.set(tinyPngBytes(32, 32), 0);
  return u8;
}
expectThrow(() => validateItemImageU8(pngOfSize(MAX_ITEM_IMAGE_FILE_SIZE + 1), "item.png"), /3MB以下/);
validateItemImageU8(pngOfSize(MAX_ITEM_IMAGE_FILE_SIZE + 1), "item.png", MAX_PACKAGE_ITEM_IMAGE_FILE_SIZE);
const largeItem = await parsePuruPuruPackageBlob(minimalPackageBlob({
  settingsPatch: { itemLayers: [{ id: 1, name: "large.png", file: "items/large.png" }] },
  extraFiles: { "items/large.png": pngOfSize(MAX_ITEM_IMAGE_FILE_SIZE * 2) },
}));
assert.equal(Object.keys(largeItem.itemImageBlobs).length, 1);
await expectReject(() => parsePuruPuruPackageBlob(minimalPackageBlob({
  settingsPatch: { itemLayers: [{ id: 1, name: "huge.png", file: "items/huge.png" }] },
  extraFiles: { "items/huge.png": pngOfSize(MAX_PACKAGE_ITEM_IMAGE_FILE_SIZE + 1) },
})), /12MB以下/);

// 透明な余白を切って描き直した PNG が 3MB を越える時は、元の PNG を使う。
// 大きさは、Data URL を戻さずに base64 の長さから出す（余りの = の数が違っても、ちょうどのバイト数になること）。
for (const byteLength of [24, 25, 26, 27, 1000, MAX_ITEM_IMAGE_FILE_SIZE - 1, MAX_ITEM_IMAGE_FILE_SIZE]) {
  assert.equal(pngDataUrlByteLength(u8ToPngDataUrl(pngOfSize(byteLength))), byteLength);
}
assert.equal(trimmedItemFitsImportLimit(u8ToPngDataUrl(pngOfSize(MAX_ITEM_IMAGE_FILE_SIZE))), true);
assert.equal(trimmedItemFitsImportLimit(u8ToPngDataUrl(pngOfSize(MAX_ITEM_IMAGE_FILE_SIZE + 1))), false);

// OBS のスナップショット: アバター画像は 1 枚 12MB（Data URL）まで、アイテムはパッケージから読める大きさ（12MB の PNG）まで
// 受け付け、編集画面は送る前に同じ決まりで確かめる。
const largeAvatarUrl = PNG_DATA_URL_PREFIX + PNG_BASE64_SIGNATURE + "A".repeat(MAX_JSON_DATA_URL_STRING_LENGTH);
expectThrow(() => sanitizeImportedJsonValue({ avatarImages: { a: largeAvatarUrl } }), /文字列が大きすぎ/);
sanitizeImportedJsonValue({ avatarImages: { a: largeAvatarUrl } }, 0, null, MAX_OBS_SNAPSHOT_DATA_URL_SIZE);
assertObsSnapshotLoadable({ type: "purupuru-obs-snapshot", avatarImages: { a: largeAvatarUrl } });
const tooLargeAvatarUrl = PNG_DATA_URL_PREFIX + PNG_BASE64_SIGNATURE + "A".repeat(MAX_OBS_SNAPSHOT_AVATAR_IMAGE_DATA_URL_SIZE);
expectThrow(() => assertObsSnapshotLoadable({ avatarImages: { a: tooLargeAvatarUrl } }), /アバター画像 a が大きすぎます/);
// 9MB を越えるアイテム（Data URL で 12MB 超）も、アイテムの上限までは送れる。
assert.equal(MAX_OBS_SNAPSHOT_ITEM_IMAGE_DATA_URL_SIZE, PNG_DATA_URL_PREFIX.length + Math.ceil(MAX_PACKAGE_ITEM_IMAGE_FILE_SIZE / 3) * 4);
assertObsSnapshotLoadable({ settings: { itemLayers: [{ name: "big.png", src: tooLargeAvatarUrl }] } });
sanitizeImportedJsonValue({ settings: { itemLayers: [{ src: tooLargeAvatarUrl }] } }, 0, null, MAX_OBS_SNAPSHOT_DATA_URL_SIZE);
const tooLargeItemUrl = PNG_DATA_URL_PREFIX + PNG_BASE64_SIGNATURE + "A".repeat(MAX_OBS_SNAPSHOT_ITEM_IMAGE_DATA_URL_SIZE);
expectThrow(() => assertObsSnapshotLoadable({ settings: { itemLayers: [{ name: "huge.png", src: tooLargeItemUrl }] } }), /OBS側で読み込めないため/);

await expectReject(() => parsePuruPuruPackageBlob(minimalPackageBlob({ omitManifest: true })), /manifest/);
await expectReject(() => parsePuruPuruPackageBlob(minimalPackageBlob({ omitSettings: true })), /settings/);
await expectReject(() => parsePuruPuruPackageBlob(minimalPackageBlob({ manifestPatch: { settings: "../settings.json" } })), /不正/);
})();
`;

await vm.runInNewContext(testProgram, {
  assert,
  Blob,
  TextDecoder,
  TextEncoder,
  Uint8Array,
  DataView,
  btoa: (value) => Buffer.from(value, "binary").toString("base64"),
  atob: (value) => Buffer.from(value, "base64").toString("binary"),
});

// キャラを取り違えて上書きしないこと（同梱キャラ2の自動登録・お絵描きの書き直し）。
// IndexedDB と画面の処理は、ここで差し替えた小さな物で代用する。
const characterSafetyDefinitions = [
  extractConst("DEMO_AVATAR02_SOURCE_KIND"),
  extractConst("DEMO_AVATAR02_SETTINGS_URL"),
  extractConst("DRAWN_AVATAR_SOURCE_KIND"),
  extractFunction("async function ensureDemoAvatar02CharacterProfile("),
  extractFunction("function drawingAvatarEditTargetIsOtherCharacter("),
  extractFunction("function drawingAvatarEditTargetName("),
  extractFunction("async function updateDrawnAvatarCharacterProfileFromSession("),
  extractFunction("async function finishDrawingAvatarCreation("),
].join("\n\n");

const characterSafetyProgram = `
${characterSafetyDefinitions}

// IndexedDB が返すのと同じく、保存した物の写しを返す（この中の JSON で写すので、比べる時に型が合う）。
function copyRecord(record) { return JSON.parse(JSON.stringify(record)); }

const DEMO_AVATAR02_ASSETS = {};
let deletedAutoSourceKinds = new Set();
let profilesById = new Map();
let characterProfilesCache = [];
let activeCharacterId = null;
// 画面の種別（applyCharacterProfileRecord が記録の由来から設定する）。
let activeCharacterSourceKind = "";
let characterSwitchFailureMessage = "";
let liveSettingsOwner = null;
let events = [];
let builtSeedOptions = [];
let switchShouldFail = false;
let nextSeedId = 0;
let newDrawnRecord = null;
let wizardStarted = 0;

function resetCharacters(records, activeId) {
  profilesById = new Map(records.map((record) => [record.id, copyRecord(record)]));
  characterProfilesCache = records.map((record) => ({ id: record.id, name: record.name }));
  activeCharacterId = activeId;
  activeCharacterSourceKind = records.find((record) => record.id === activeId)?.source?.kind || "";
  characterSwitchFailureMessage = "";
  liveSettingsOwner = activeId;
  events = [];
  builtSeedOptions = [];
  switchShouldFail = false;
  newDrawnRecord = null;
  wizardStarted = 0;
}

function autoCharacterSourceWasDeleted(kind) { return deletedAutoSourceKinds.has(kind); }
async function listCharacterProfiles() { return [...profilesById.values()].map((record) => copyRecord(record)); }
function managedDemoAvatarSourceKindForProfile(record) {
  return record?.source?.kind === DEMO_AVATAR02_SOURCE_KIND ? DEMO_AVATAR02_SOURCE_KIND : "";
}
async function buildCharacterProfileRecordFromAssetMap(options) {
  builtSeedOptions.push(options);
  nextSeedId += 1;
  return { id: options.replaceId || "seed-" + nextSeedId, name: options.name, source: { kind: options.sourceKind } };
}
async function getCharacterProfile(id) { return profilesById.has(id) ? copyRecord(profilesById.get(id)) : null; }
async function putCharacterProfile(record) { events.push("put:" + record.id); profilesById.set(record.id, copyRecord(record)); }

// 画面の状態（今のキャラの設定）を、liveSettingsOwner で表す。
async function switchCharacterProfile(nextId) {
  events.push("switch:" + nextId);
  if (switchShouldFail || !profilesById.has(nextId)) {
    characterSwitchFailureMessage = "今のキャラの変更を保存できなかったため、切り替えを中止しました。";
    return false;
  }
  events.push("flush:" + activeCharacterId);
  activeCharacterId = nextId;
  activeCharacterSourceKind = profilesById.get(nextId).source?.kind || "";
  liveSettingsOwner = nextId;
  return true;
}
async function applyCharacterProfileRecord(record) {
  liveSettingsOwner = record.id;
  activeCharacterSourceKind = record.source?.kind || "";
}
function buildDrawnAvatarSettingsPayloadForUpdate() { return { from: liveSettingsOwner }; }
function validateAvatarImageSetDimensions() { return { w: 1024, h: 1536 }; }
function collectItemImageBlobsFromSettingsPayload() { return {}; }
async function avatarImageBlobsFromLoadedImages() { return {}; }
async function buildAvatarCompositeThumbnailDataUrl() { return ""; }
function rememberActiveCharacterId() {}
let characterDirty = {};
function updateCharacterSaveStatus() {}
async function updateCharacterSwitcherUi() {}

let drawingAvatarSession = null;
let drawingAvatarStroke = null;
let drawingAvatarFinishing = false;
let characterLibraryReady = true;
let drawingAvatarStatus = "";
const ui = { drawingAvatarPanel: { hidden: false } };
function prepareDrawingAvatarFinishInteractionState() {}
function canSwitchCharacterNow() { return true; }
function updateDrawingAvatarUi() {}
function setDrawingAvatarStatus(text) { drawingAvatarStatus = text; }
async function buildDrawnAvatarImages() { return {}; }
async function buildDrawnAvatarItemLayerDrafts() { return []; }
async function serializeDrawingAvatarSession() { return { layers: "drawn" }; }
async function buildDrawnAvatarCharacterProfileRecord() {
  if (!newDrawnRecord) throw new Error("新規作成の経路は使わない");
  return copyRecord(newDrawnRecord);
}
function restoreDrawingAvatarFocus() {}
function setEditStatus() {}
function startCharacterWizard() { wizardStarted += 1; }

const drawnA = { id: "A", name: "お絵描きA", source: { kind: DRAWN_AVATAR_SOURCE_KIND }, settingsPayload: { from: "A" } };
const otherB = { id: "B", name: "キャラB", source: { kind: "purupuru" }, settingsPayload: { from: "B" } };

(async () => {
// 同梱キャラ2の自動登録は、利用者のキャラ（コピー・読み込んだキャラ）を置き換えず、新しく足す。
const seededBase = [
  { id: "main", name: "キャラ1", source: { kind: "default" } },
  { id: "copy", name: "キャラ1のコピー", source: { kind: "duplicate" } },
  { id: "mine", name: "マイキャラ", source: { kind: "purupuru" } },
];
resetCharacters(seededBase, "mine");
assert.equal(await ensureDemoAvatar02CharacterProfile(), true);
assert.equal(profilesById.size, 4);
for (const record of seededBase) assert.deepEqual(profilesById.get(record.id), record);
assert.equal(builtSeedOptions.length, 1);
assert.ok(!builtSeedOptions[0].replaceId, "キャラ2の登録で既存のキャラを置き換えない");
assert.equal(activeCharacterId, "mine");

// すでにある時・消した記録がある時は、何もしない。
resetCharacters([...seededBase, { id: "seed", name: "キャラ2", source: { kind: DEMO_AVATAR02_SOURCE_KIND } }], "main");
assert.equal(await ensureDemoAvatar02CharacterProfile(), false);
assert.equal(builtSeedOptions.length, 0);
resetCharacters(seededBase, "main");
deletedAutoSourceKinds = new Set([DEMO_AVATAR02_SOURCE_KIND]);
assert.equal(await ensureDemoAvatar02CharacterProfile(), false);
assert.equal(profilesById.size, 3);
deletedAutoSourceKinds = new Set();

// 書き直しの相手が今のキャラと違う時は、先に相手へ切り替えてから、相手の設定で更新する。
resetCharacters([drawnA, otherB], "B");
drawingAvatarSession = { mode: "edit", targetCharacterId: "A" };
assert.equal(drawingAvatarEditTargetIsOtherCharacter(drawingAvatarSession), true);
assert.equal(drawingAvatarEditTargetName(drawingAvatarSession), "お絵描きA");
assert.equal(await finishDrawingAvatarCreation(), true);
assert.deepEqual(events, ["switch:A", "flush:B", "put:A"]);
assert.deepEqual(profilesById.get("A").settingsPayload, { from: "A" });
assert.deepEqual(profilesById.get("A").source.drawingAvatarDraft, { layers: "drawn" });
assert.deepEqual(profilesById.get("B"), otherB);
assert.equal(activeCharacterId, "A");
assert.equal(drawingAvatarSession, null);

// 切り替えられない時は、どちらのキャラも書き換えず、描いた内容も残す。
resetCharacters([drawnA, otherB], "B");
switchShouldFail = true;
const keptSession = { mode: "edit", targetCharacterId: "A" };
drawingAvatarSession = keptSession;
assert.equal(await finishDrawingAvatarCreation(), false);
assert.deepEqual(events, ["switch:A"]);
assert.deepEqual(profilesById.get("A"), drawnA);
assert.deepEqual(profilesById.get("B"), otherB);
assert.equal(drawingAvatarSession, keptSession);
assert.match(drawingAvatarStatus, /反映していません/);

// 相手が今のキャラなら、切り替えずにそのまま更新する。
resetCharacters([drawnA, otherB], "A");
drawingAvatarSession = { mode: "edit", targetCharacterId: "A" };
assert.equal(drawingAvatarEditTargetIsOtherCharacter(drawingAvatarSession), false);
assert.equal(await finishDrawingAvatarCreation(), true);
assert.deepEqual(events, ["put:A"]);
assert.deepEqual(profilesById.get("A").settingsPayload, { from: "A" });

// 更新する関数は、相手が今のキャラでなければ書き込まない。
resetCharacters([drawnA, otherB], "B");
await expectReject(
  () => updateDrawnAvatarCharacterProfileFromSession({ mode: "edit", targetCharacterId: "A" }, {}, [], null),
  /切り替えてから/
);
assert.deepEqual(events, []);
assert.deepEqual(profilesById.get("A"), drawnA);

// 書き直しの相手を .purupuru で置き換えた直後（保存が終わる前で、記録の由来はまだお絵描き）は、
// 古い下絵で上書きしない（画面の種別はもう「読み込んだキャラ」）。
resetCharacters([drawnA, otherB], "A");
activeCharacterSourceKind = "purupuru";
drawingAvatarSession = { mode: "edit", targetCharacterId: "A" };
assert.equal(await finishDrawingAvatarCreation(), false);
assert.deepEqual(events, []);
assert.deepEqual(profilesById.get("A"), drawnA);
assert.match(drawingAvatarStatus, /お絵描きキャラではない/);

// 新しく作ったキャラへ切り替えられなかった時は、キャラは 1 つだけ追加し、もう一度押すとそのキャラへ切り替えて反映する
// （同じ絵のキャラを 2 つ作らない）。反映の後は、新しく作った時と同じく設定の案内を始める。
resetCharacters([otherB], "B");
newDrawnRecord = { id: "N", name: "お絵描きN", source: { kind: DRAWN_AVATAR_SOURCE_KIND }, settingsPayload: { from: "N" } };
switchShouldFail = true;
const createSession = { mode: "create", targetCharacterId: null };
drawingAvatarSession = createSession;
assert.equal(await finishDrawingAvatarCreation(), false);
assert.deepEqual(events, ["put:N", "switch:N"]);
assert.equal(profilesById.size, 2);
assert.equal(drawingAvatarSession, createSession);
assert.equal(createSession.mode, "edit");
assert.equal(createSession.targetCharacterId, "N");
assert.match(drawingAvatarStatus, /追加しましたが、切り替えられませんでした/);
assert.match(drawingAvatarStatus, /保存できなかった/);
assert.equal(wizardStarted, 0);
switchShouldFail = false;
newDrawnRecord = { id: "N2", name: "作り直してはいけない", source: { kind: DRAWN_AVATAR_SOURCE_KIND } };
events = [];
assert.equal(await finishDrawingAvatarCreation(), true);
assert.deepEqual(events, ["switch:N", "flush:B", "put:N"]);
assert.equal(profilesById.size, 2, "2 回目に押してもキャラを増やさない");
assert.equal(activeCharacterId, "N");
assert.equal(drawingAvatarSession, null);
assert.equal(wizardStarted, 1);
})();

async function expectReject(fn, pattern) {
  let thrown = null;
  try {
    await fn();
  } catch (error) {
    thrown = error;
  }
  assert.ok(thrown, "Expected promise to reject");
  if (pattern) assert.match(String(thrown.message), pattern);
}
`;

await vm.runInNewContext(characterSafetyProgram, {
  assert,
  console: { warn() {}, error() {}, log() {} },
});

// 単体お絵描き版: 保存できた物は、必ず読み込める（保存と読み込みで同じ決まりを使う）。
const standaloneDefinitions = [
  "MAX_ITEMS",
  "MAX_IMPORTED_IMAGES_PER_LAYER",
  "MAX_PROJECT_FILE_SIZE",
  "MAX_PROJECT_DATA_URL_SIZE",
  "PNG_DATA_URL_PREFIX",
  "FORBIDDEN_JSON_KEYS",
  "MAX_PROJECT_JSON_DEPTH",
  "MAX_PROJECT_KEYS_PER_OBJECT",
  "MAX_PROJECT_ARRAY_LENGTH",
  "MAX_PROJECT_STRING_LENGTH",
  "MAX_PROJECT_NODE_COUNT",
  "FIXED",
  "MAX_PROJECT_LAYERS",
  "MAX_LOADABLE_IMAGES_PER_LAYER",
  "MAX_LOADABLE_IMAGES_TOTAL",
].map((name) => extractConst(name, standaloneSource)).concat([
  "function sanitizeProjectJson(",
  "function rawImportedImages(",
  "function projectImageLimitError(",
  "function importedImageLimitMessage(",
  "function formatMegabytes(",
  "function projectSaveError(",
].map((signature) => extractFunction(signature, standaloneSource))).join("\n\n");

const standaloneProgram = `
${standaloneDefinitions}

function layer(imageCount, extra = {}) {
  return {
    id: 1,
    kind: "fixed",
    canvas: PNG_DATA_URL_PREFIX + "iVBORw0KGgo",
    importedImages: Array.from({ length: imageCount }, (_, i) => ({ id: i + 1, src: PNG_DATA_URL_PREFIX + "iVBORw0KGgo", name: "a.png" })),
    ...extra,
  };
}
function project(layers) {
  return { format: "standalone-drawing-avatar-project", version: 2, layers };
}
function loadable(p, byteSize) {
  // 読み込み（loadProject → sanitizeProjectJson → restore）と同じ順で確かめる。
  if (byteSize > MAX_PROJECT_FILE_SIZE) return false;
  try { sanitizeProjectJson(JSON.parse(JSON.stringify(p))); } catch { return false; }
  return projectImageLimitError(p) === "";
}

// 3,145,711〜3,145,728 バイトの PNG は Data URL で 4,194,304 文字を超える。PNG の Data URL は別の上限で受け付ける。
const nearLimitPngUrl = PNG_DATA_URL_PREFIX + "A".repeat(4 * Math.ceil(3_145_728 / 3));
assert.ok(nearLimitPngUrl.length > MAX_PROJECT_STRING_LENGTH);
sanitizeProjectJson({ canvas: nearLimitPngUrl });
assert.throws(() => sanitizeProjectJson({ name: "x".repeat(MAX_PROJECT_STRING_LENGTH + 1) }), /文字列が大きすぎ/);
assert.throws(() => sanitizeProjectJson({ src: PNG_DATA_URL_PREFIX + "A".repeat(MAX_PROJECT_DATA_URL_SIZE) }), /文字列が大きすぎ/);

// 取り込みは 1 レイヤー 16 枚まで（選んだ全部を足すと超える時は、何も足さずに知らせる）。
assert.equal(importedImageLimitMessage(0, MAX_IMPORTED_IMAGES_PER_LAYER), "");
assert.match(importedImageLimitMessage(0, MAX_IMPORTED_IMAGES_PER_LAYER + 1), /16枚まで/);
assert.match(importedImageLimitMessage(10, 7), /このレイヤーは10枚、選んだのは7枚/);

// 以前のバージョンで保存した、1 レイヤーに 17 枚以上あるファイルも読める（1 レイヤー 64 枚・全体 256 枚まで）。
assert.equal(projectImageLimitError(project([layer(17)])), "");
assert.equal(projectImageLimitError(project([layer(MAX_LOADABLE_IMAGES_PER_LAYER)])), "");
assert.match(projectImageLimitError(project([layer(MAX_LOADABLE_IMAGES_PER_LAYER + 1)])), /64枚まで/);
assert.match(projectImageLimitError(project(Array.from({ length: 5 }, () => layer(60)))), /全体で最大256枚/);
assert.match(projectImageLimitError(project(Array.from({ length: MAX_PROJECT_LAYERS + 1 }, () => layer(0)))), /レイヤー数/);
assert.equal(projectImageLimitError(project([{ imported: { src: PNG_DATA_URL_PREFIX } }])), "");

// 保存の前の確認: 通る物は読み込みでも通り、通らない物は保存しない。
const ok = project([layer(17), layer(3, { canvas: nearLimitPngUrl })]);
assert.equal(projectSaveError(ok, 1024), "");
assert.ok(loadable(ok, 1024));
assert.match(projectSaveError(ok, MAX_PROJECT_FILE_SIZE + 1), /大きすぎます（64\\.0MB。上限は64\\.0MB）/);
assert.ok(!loadable(ok, MAX_PROJECT_FILE_SIZE + 1));
const tooMany = project([layer(MAX_LOADABLE_IMAGES_PER_LAYER + 1)]);
assert.match(projectSaveError(tooMany, 1024), /64枚まで/);
assert.ok(!loadable(tooMany, 1024));
const longName = project([layer(1, { label: "x".repeat(MAX_PROJECT_STRING_LENGTH + 1) })]);
assert.match(projectSaveError(longName, 1024), /文字列が大きすぎ/);
assert.ok(!loadable(longName, 1024));
`;

vm.runInNewContext(standaloneProgram, { assert });

// 瞳の「自動でおまかせ」: 目を開けた画像と閉じた画像の違いから、左右の瞳の中心を推定する。
const eyeEstimateProgram = `
${extractConst("EYE_ESTIMATE_DOWN_SHIFT")}
${extractConst("EYE_ESTIMATE_INWARD_SHIFT")}
${extractFunction("function eyeCentersFromPixelDifference(")}

const W = 200, H = 100;
function canvasPixels(paint) {
  const px = new Uint8ClampedArray(W * H * 4).fill(255);
  paint((x0, y0, x1, y1, value) => {
    for (let y = y0; y < y1; y += 1) for (let x = x0; x < x1; x += 1) {
      const i = (y * W + x) * 4;
      px[i] = value; px[i + 1] = value; px[i + 2] = value; px[i + 3] = 255;
    }
  });
  return px;
}
// 開けた目: 黒い四角 2 つ。閉じた目: 四角の下の端に細い線だけ（その行は開けた目と同じ）。
const open = canvasPixels((fill) => { fill(40, 40, 60, 60, 0); fill(140, 40, 160, 60, 0); });
const closed = canvasPixels((fill) => { fill(40, 59, 60, 60, 0); fill(140, 59, 160, 60, 0); });
const centers = eyeCentersFromPixelDifference(open, closed, W, H);
assert.equal(centers.length, 2);
assert.ok(centers[0].x < centers[1].x, "左の目が先");
// 違いの中心（四角の 40〜59 行・40〜60 列の中心）から、目の間隔の 8% 下・4% 内側へ戻した位置。
const distance = 100;
assert.ok(Math.abs(centers[0].x - (50 + distance * EYE_ESTIMATE_INWARD_SHIFT)) < 0.01, JSON.stringify(centers));
assert.ok(Math.abs(centers[1].x - (150 - distance * EYE_ESTIMATE_INWARD_SHIFT)) < 0.01, JSON.stringify(centers));
assert.ok(Math.abs(centers[0].y - (49.5 + distance * EYE_ESTIMATE_DOWN_SHIFT)) < 0.01, JSON.stringify(centers));
assert.ok(Math.abs(centers[1].y - centers[0].y) < 0.01);

// 推定しない場面: 同じ画像・片目だけ・左右の高さが大きく違う・大きさが合わない。
assert.equal(eyeCentersFromPixelDifference(open, open, W, H), null);
const oneEye = canvasPixels((fill) => { fill(40, 40, 60, 60, 0); });
assert.equal(eyeCentersFromPixelDifference(oneEye, canvasPixels(() => {}), W, H), null);
const tilted = canvasPixels((fill) => { fill(40, 5, 60, 25, 0); fill(140, 70, 160, 90, 0); });
assert.equal(eyeCentersFromPixelDifference(tilted, canvasPixels(() => {}), W, H), null);
assert.equal(eyeCentersFromPixelDifference(open, closed.subarray(4), W, H), null);
`;

vm.runInNewContext(eyeEstimateProgram, { assert, Uint8ClampedArray, Float32Array, JSON, Math });



// OBS の画面: スナップショットとプリセット（config）を、届いた順に当てる（最後に残るのが最新になる）。
// サーバーの応答とスナップショットを当てる所は、小さな物に差し替える。
const obsQueueProgram = `
let OBS_MODE = true;
let obsAppliedSnapshotRevision = "";
const MAX_OBS_SNAPSHOT_DATA_URL_SIZE = 1e9;
let openGate = null;
let obsApplyChain = new Promise((resolve) => { openGate = resolve; }).then(() => false);
let serverSnapshot = null;
let preset = "light";
const applied = [];
async function fetch() { const body = serverSnapshot; return { ok: true, json: async () => body }; }
function sanitizeImportedJsonValue(value) { return value; }
async function applyObsSnapshot(snapshot) {
  await new Promise((resolve) => setTimeout(resolve, 5));
  applied.push(snapshot.obsRevision);
  preset = snapshot.preset;
  return true;
}
function applyObsPresetConfig(config) { preset = config.preset; }
function setObsStatus() {}
function snapshotEvent(revision) { return requestObsSnapshotLoad(revision); }
function configEvent(value) { return enqueueObsApply(() => applyObsPresetConfig({ preset: value })); }
${extractFunction("function enqueueObsApply(")}
${extractFunction("function requestObsSnapshotLoad(")}
${extractFunction("async function loadObsSnapshotIfAvailable(")}

(async () => {
  // 1. 起動中に「スナップショット A → 新しいプリセット c → さらに新しいスナップショット B」が届く。
  //    A の番でサーバーの最新（B）を先に当てると、その後の c が B のプリセットを上書きしていた。
  serverSnapshot = { type: "purupuru-obs-snapshot", obsRevision: "A", preset: "a" };
  snapshotEvent("A");
  configEvent("c");
  serverSnapshot = { type: "purupuru-obs-snapshot", obsRevision: "B", preset: "b" };
  snapshotEvent("B");
  openGate();
  await obsApplyChain;
  assert.equal(preset, "b");
  assert.deepEqual(applied, ["B"]);

  // 2. 再接続で「古いスナップショット → 新しいプリセット」が続けて届く（サーバーの番号の順）。プリセットが残る。
  snapshotEvent("B");
  configEvent("d");
  await obsApplyChain;
  assert.equal(preset, "d");
  assert.deepEqual(applied, ["B"], "同じ番号は読み直さない");

  // 3. 新しいスナップショットは当てる。
  serverSnapshot = { type: "purupuru-obs-snapshot", obsRevision: "E", preset: "e" };
  snapshotEvent("E");
  await obsApplyChain;
  assert.equal(preset, "e");
  assert.deepEqual(applied, ["B", "E"]);

  // 4. 起動時は別に取りに行かない。つながった直後に送り直されたイベントだけを、届いた順に当てる。
  obsAppliedSnapshotRevision = "";
  applied.length = 0;
  serverSnapshot = { type: "purupuru-obs-snapshot", obsRevision: "G", preset: "g" };
  configEvent("f");
  snapshotEvent("G");
  configEvent("h");
  await obsApplyChain;
  assert.equal(preset, "h");
  assert.deepEqual(applied, ["G"]);

  // 5. スナップショットを当てている間（画像の読み込み中）に「プリセット i → さらに新しいスナップショット J」が届いても、
  //    届いた順に当たり、最後は J になる。
  obsAppliedSnapshotRevision = "";
  applied.length = 0;
  serverSnapshot = { type: "purupuru-obs-snapshot", obsRevision: "K", preset: "k" };
  snapshotEvent("K");
  await new Promise((resolve) => setTimeout(resolve, 1));
  configEvent("i");
  serverSnapshot = { type: "purupuru-obs-snapshot", obsRevision: "J", preset: "j" };
  snapshotEvent("J");
  await new Promise((resolve) => setTimeout(resolve, 20));
  await obsApplyChain;
  assert.equal(preset, "j");
  assert.deepEqual(applied, ["K", "J"]);

  // 6. 同じミリ秒に作られた（createdAt が同じ）別々のスナップショットも、番号で見分けて両方当てる。
  applied.length = 0;
  serverSnapshot = { type: "purupuru-obs-snapshot", obsRevision: "L1", createdAt: "same-ms", preset: "l1" };
  snapshotEvent("L1");
  await obsApplyChain;
  serverSnapshot = { type: "purupuru-obs-snapshot", obsRevision: "L2", createdAt: "same-ms", preset: "l2" };
  snapshotEvent("L2");
  await obsApplyChain;
  assert.equal(preset, "l2");
  assert.deepEqual(applied, ["L1", "L2"]);
})();
`;

await vm.runInNewContext(obsQueueProgram, { assert, setTimeout, console: { warn() {} } });


// キャラの保存・置き換え・書き出し: 保存できない時に切り替えない・読み込みの間は相手を変えない・
// 待つ前に同じ時点の物を写し取る。app.js の本物の関数を使い、IndexedDB と画面の処理だけを小さな物で代用する。
const characterLibraryDefinitions = [
  extractConst("AVATAR_PACKAGE_ASSETS"),
  extractConst("PURUPURU_PACKAGE_VERSION"),
  extractConst("MAX_PURUPURU_PACKAGE_SIZE"),
  extractConst("DEMO_AVATAR02_SOURCE_KIND"),
  extractConst("DEMO_AVATAR03_SOURCE_KIND"),
  extractFunction("function characterSaveFailedMessage("),
  extractFunction("function characterRuntimeBusyReason("),
  extractFunction("function canSwitchCharacterNow("),
  extractFunction("function characterBlockedMessage("),
  extractFunction("function markActiveCharacterDirty("),
  extractFunction("function scheduleActiveCharacterAutosave("),
  extractFunction("function activeCharacterHasPendingSave("),
  extractFunction("async function flushActiveCharacterAutosave("),
  extractFunction("async function switchCharacterProfile("),
  extractFunction("async function addCharacterProfileFromFile("),
  extractFunction("async function duplicateActiveCharacterProfile("),
  extractFunction("function characterSourceForReplacedPackage("),
  extractFunction("async function loadPuruPuruPackageFromFile("),
  extractFunction("function snapshotAvatarImageSet("),
  extractFunction("async function collectAvatarImageBlobsFromRuntime("),
  extractFunction("async function buildPuruPuruPackagePayload("),
  extractFunction("async function savePuruPuruPackage("),
  extractFunction("async function buildObsSnapshotPayload("),
  extractFunction("async function pushObsSnapshot("),
].join("\n\n");

const characterLibraryProgram = `
${characterLibraryDefinitions}

function copyRecord(record) { return JSON.parse(JSON.stringify(record)); }
function deferred() {
  let resolve = null;
  const promise = new Promise((done) => { resolve = done; });
  return { promise, resolve };
}

// 自動保存のタイマーは勝手には動かさない。かけた物を覚えておき、検査の中で fireAutosaveTimer() で動かす。
let pendingTimers = new Map();
let nextTimerId = 1;
function setTimeout(callback) {
  const id = nextTimerId++;
  pendingTimers.set(id, callback);
  return id;
}
function clearTimeout(id) { pendingTimers.delete(id); }
// 自動保存のタイマーがかかっていれば動かし、動かしたかを返す（保存は characterAutosavePromise で待つ）。
function fireAutosaveTimer() {
  const callback = pendingTimers.get(characterAutosaveTimer);
  if (!callback) return false;
  pendingTimers.delete(characterAutosaveTimer);
  callback();
  return true;
}

const OBS_MODE = false;
const CROP = { w: 4, h: 6 };
let characterLibraryReady = true;
let characterLibraryInitPending = false;
let characterSwitching = false;
let characterPackageLoadActive = false;
let drawingAvatarFinishing = false;
let itemMutationActive = false;
let characterDrag = null, itemDrag = null, editDrag = null, eyeSetupDrag = null, highlightSetupDrag = null;
let faceDepthSetupDrag = null, neckPivotSetupDrag = null, hairBundleSetupDrag = null;
function interactionModeActive() { return false; }

let activeCharacterId = null;
let activeCharacterSourceKind = "";
let characterDirty = { settings: false, avatarImages: false, itemImages: false, thumbnail: false };
const characterDirtyRevision = { settings: 0, avatarImages: 0, itemImages: 0, thumbnail: 0 };
let suspendCharacterDirtyTracking = 0;
let characterAutosaveTimer = null;
let characterAutosavePromise = Promise.resolve();
let characterSaveFailureMessage = "";
let characterSwitchFailureMessage = "";
let pendingCharacterSourceUpdate = null;
let obsSnapshotPostPending = false;
let lastObsSnapshotPostAt = -1e9;
let imagesReady = true;
const performance = { now: () => 1e6 };

// 画面に出ているキャラ（画像・設定・アイテム・ステージ）を、持ち主の名前で表す。
let images = {};
let itemLayers = [];
let liveOwner = null;
function showOnScreen(owner, { width = CROP.w, height = CROP.h } = {}) {
  liveOwner = owner;
  images = {};
  for (const key of Object.keys(AVATAR_PACKAGE_ASSETS)) images[key] = { owner, width, height };
  itemLayers = [{ id: 1, name: "item.png", src: "data:item-" + owner }];
}

let profilesById = new Map();
let patches = [];
let saveShouldFail = false;
let parseGate = null;
let parsedFiles = [];
let deletedAutoKinds = [];
let statusHistory = [];
let editStatus = "";
let obsStatus = "";
let lastZipFiles = null;
let onFirstEncode = null;

function reset(records, activeId) {
  profilesById = new Map(records.map((record) => [record.id, copyRecord(record)]));
  activeCharacterId = activeId;
  activeCharacterSourceKind = records.find((record) => record.id === activeId)?.source?.kind || "";
  showOnScreen(activeId);
  characterDirty = { settings: false, avatarImages: false, itemImages: false, thumbnail: false };
  for (const key of Object.keys(characterDirtyRevision)) characterDirtyRevision[key] = 0;
  characterLibraryReady = true;
  characterLibraryInitPending = false;
  characterSwitching = false;
  characterPackageLoadActive = false;
  drawingAvatarFinishing = false;
  characterAutosavePromise = Promise.resolve();
  characterAutosaveTimer = null;
  pendingTimers = new Map();
  characterSaveFailureMessage = "";
  characterSwitchFailureMessage = "";
  pendingCharacterSourceUpdate = null;
  patches = [];
  saveShouldFail = false;
  parseGate = null;
  parsedFiles = [];
  deletedAutoKinds = [];
  statusHistory = [];
  editStatus = "";
  obsStatus = "";
  lastZipFiles = null;
  onFirstEncode = null;
}

async function getCharacterProfile(id) { return profilesById.has(id) ? copyRecord(profilesById.get(id)) : null; }
async function putCharacterProfile(record) { profilesById.set(record.id, copyRecord(record)); }
async function patchCharacterProfile(id, patch) {
  if (saveShouldFail && !("lastError" in patch && Object.keys(patch).length === 1)) throw new Error("ブラウザの保存容量が足りません。");
  patches.push(copyRecord(patch));
  profilesById.set(id, { ...profilesById.get(id), ...copyRecord(patch) });
}
async function applyCharacterProfileRecord(record) {
  showOnScreen(record.id);
  activeCharacterSourceKind = String(record.source?.kind || "");
  return true;
}
function rememberActiveCharacterId() {}
function updateCharacterSaveStatus(text) { statusHistory.push(text); }
function updateCharacterSwitcherDisabled() {}
async function updateCharacterSwitcherUi() {}
function closeCharacterSwitcherMenu() {}
function setEditStatus(text) { editStatus = text; }
function setObsStatus(text) { obsStatus = text; }
function createCharacterId() { return "copy-1"; }
async function buildCharacterProfileRecordFromPuruPuruFile(file) {
  return { id: "added", name: file.name.replace(".purupuru", ""), source: { kind: "purupuru", fileName: file.name } };
}
async function parsePuruPuruPackageBlob(file) {
  parsedFiles.push(file.name);
  if (parseGate) await parseGate.promise;
  if (file.broken) throw new Error(".purupuru の形式が正しくありません。");
  return { owner: file.owner };
}
async function applyParsedPuruPuruPackage(parsed) {
  showOnScreen(parsed.owner);
  return true;
}
function tryRememberAllSettingsPayload() {}
function rememberDeletedAutoCharacterSourceKind(kind) { if (kind === DEMO_AVATAR02_SOURCE_KIND || kind === DEMO_AVATAR03_SOURCE_KIND) deletedAutoKinds.push(kind); }
function managedDemoAvatarSourceKindForProfile(record) {
  const kind = record?.source?.kind;
  return kind === DEMO_AVATAR02_SOURCE_KIND || kind === DEMO_AVATAR03_SOURCE_KIND ? kind : "";
}

// 画面から読む物。待つ処理は、呼ばれた時の持ち主を先に読み、待ってから返す（本物と同じ順）。
function buildAllSettingsPayload() { return { owner: liveOwner }; }
function collectItemImageBlobsFromRuntime() { return { owner: liveOwner }; }
async function captureCharacterThumbnailDataUrl() {
  const owner = liveOwner;
  await Promise.resolve();
  return "thumb:" + owner;
}
function validateAvatarImageDimensions(image, key, expected) {
  if (image.width !== expected.w || image.height !== expected.h) {
    throw new Error(key + " のサイズが他のキャラ素材と一致しません。");
  }
  return { w: image.width, h: image.height };
}
async function encodeImage(image, prefix) {
  if (onFirstEncode) {
    const hook = onFirstEncode;
    onFirstEncode = null;
    await Promise.resolve();
    hook();
  }
  await Promise.resolve();
  return prefix + image.owner;
}
function imageToPngBlob(image) { return encodeImage(image, "png:"); }
function imageToPngU8(image) { return encodeImage(image, "png:"); }
function imageToPngDataUrl(image) { return encodeImage(image, "data:"); }
function serializeItemLayer(layer) { return { id: layer.id, name: layer.name }; }
function safePackagePathName(name) { return name; }
function dataUrlToU8(value) { return "u8:" + value; }
function textToU8(text) { return text; }
function buildStoredZip(files) { lastZipFiles = files; return { length: 1 }; }

const recordA = { id: "A", name: "キャラA", source: { kind: "default" } };
const recordB = { id: "B", name: "キャラB", source: { kind: "purupuru", fileName: "b.purupuru" } };
const recordDemo2 = { id: "D2", name: "キャラ2", source: { kind: DEMO_AVATAR02_SOURCE_KIND, assetMap: { base: "assets/demo-avatar02/base.png" } } };
const recordDrawn = { id: "W", name: "お絵描き", source: { kind: "drawn-avatar", drawingAvatarDraft: { layers: [] } } };
const replaceFile = { name: "mine.purupuru", owner: "P" };

(async () => {
// 1-1. 今のキャラを保存できない時は、切り替えない（画面の変更も、未保存の印も残す）。
reset([recordA, recordB], "A");
markActiveCharacterDirty("settings", "slider");
saveShouldFail = true;
assert.equal(await switchCharacterProfile("B"), false);
assert.equal(activeCharacterId, "A");
assert.equal(liveOwner, "A");
assert.equal(characterDirty.settings, true);
assert.equal(characterSwitching, false);
assert.equal(statusHistory.at(-1), "保存失敗");
assert.match(editStatus, /切り替えを中止しました/);
assert.match(editStatus, /保存容量が足りません/);
assert.deepEqual(profilesById.get("B"), recordB);
// 保存できるようになれば、保存してから切り替える。
saveShouldFail = false;
assert.equal(await switchCharacterProfile("B"), true);
assert.deepEqual(profilesById.get("A").settingsPayload, { owner: "A" });
assert.equal(activeCharacterId, "B");
assert.equal(liveOwner, "B");

// 1-2. 複製の前に保存できない時は、古い記録から複製しない。
reset([recordA, recordB], "A");
markActiveCharacterDirty("settings", "slider");
saveShouldFail = true;
assert.equal(await duplicateActiveCharacterProfile(), false);
assert.equal(profilesById.size, 2);
assert.equal(activeCharacterId, "A");
assert.equal(characterDirty.settings, true);
assert.match(editStatus, /複製を中止しました/);

// 1-3. 追加したキャラへ切り替えられない時は、「追加しました」だけを出さない。
reset([recordA, recordB], "A");
markActiveCharacterDirty("settings", "slider");
saveShouldFail = true;
assert.equal(await addCharacterProfileFromFile({ name: "new.purupuru" }), false);
assert.ok(profilesById.has("added"), "追加はできている");
assert.equal(activeCharacterId, "A");
assert.match(editStatus, /追加しましたが、切り替えられませんでした/);
assert.match(editStatus, /保存できなかった/);

// 1-4. 複製: 保存できれば、保存した記録から作って切り替える。
reset([recordA, recordB], "A");
markActiveCharacterDirty("settings", "slider");
assert.equal(await duplicateActiveCharacterProfile(), true);
assert.equal(profilesById.get("copy-1").source.kind, "duplicate");
assert.deepEqual(profilesById.get("copy-1").settingsPayload, { owner: "A" });
assert.equal(activeCharacterId, "copy-1");

// 2-1. 置き換えた画像と由来を、同じ書き込みで保存する。同梱のキャラ2は、次の起動で足し直さない。
reset([recordDemo2, recordB], "D2");
assert.equal(await loadPuruPuruPackageFromFile(replaceFile), true);
assert.equal(patches.length, 1);
assert.deepEqual(patches[0].source, { kind: "purupuru", fileName: "mine.purupuru" });
assert.equal(patches[0].avatarImageBlobs.backHair, "png:P");
assert.deepEqual(patches[0].settingsPayload, { owner: "P" });
assert.deepEqual(profilesById.get("D2").source, { kind: "purupuru", fileName: "mine.purupuru" });
assert.equal(activeCharacterSourceKind, "purupuru");
assert.deepEqual(deletedAutoKinds, [DEMO_AVATAR02_SOURCE_KIND]);
assert.equal(pendingCharacterSourceUpdate, null);
assert.ok(Object.values(characterDirty).every((value) => !value));
assert.equal(characterPackageLoadActive, false);

// 2-2. 保存に失敗しても由来は残り、次の保存で画像と一緒に書く。保存が済むまで、由来の古い記録はそのまま。
reset([recordDrawn, recordB], "W");
saveShouldFail = true;
assert.equal(await loadPuruPuruPackageFromFile(replaceFile), true);
assert.equal(profilesById.get("W").source.kind, "drawn-avatar");
assert.equal(activeCharacterSourceKind, "purupuru");
assert.equal(pendingCharacterSourceUpdate.characterId, "W");
assert.equal(statusHistory.at(-1), "保存失敗");
saveShouldFail = false;
assert.equal(await flushActiveCharacterAutosave({ reason: "retry" }), true);
assert.deepEqual(patches.at(-1).source, { kind: "purupuru", fileName: "mine.purupuru" });
assert.equal(patches.at(-1).avatarImageBlobs.frontHair, "png:P");
assert.equal(pendingCharacterSourceUpdate, null);

// 3-1. 読み込みの間は、切り替え・複製をしない。置き換える相手は、読み込みを始めた時のキャラのまま。
reset([recordA, recordB], "A");
parseGate = deferred();
const loading = loadPuruPuruPackageFromFile(replaceFile);
assert.equal(characterPackageLoadActive, true);
assert.equal(await switchCharacterProfile("B"), false);
assert.match(editStatus, /読み込み中/);
assert.equal(await duplicateActiveCharacterProfile(), false);
assert.equal(await flushActiveCharacterAutosave({ reason: "timer" }), false, "読み込みの途中の状態は保存しない");
assert.equal(await savePuruPuruPackage(), false);
assert.match(editStatus, /読み込み中/);
parseGate.resolve();
assert.equal(await loading, true);
assert.equal(activeCharacterId, "A");
assert.equal(profilesById.get("A").avatarImageBlobs.backHair, "png:P");
assert.deepEqual(profilesById.get("B"), recordB);
assert.equal(characterPackageLoadActive, false);

// 3-2. 読み込みの間に今のキャラが変わっていたら、置き換えない。
reset([recordA, recordB], "A");
parseGate = deferred();
const changedLoading = loadPuruPuruPackageFromFile(replaceFile);
activeCharacterId = "B";
parseGate.resolve();
assert.equal(await changedLoading, false);
assert.match(editStatus, /キャラが変わったため/);
assert.equal(liveOwner, "A");
assert.equal(patches.length, 0);

// 3-2b. 読み込みの間に来た自動保存は、保存せずに戻る。読み込みに失敗した時（画面は元のまま）は、
// 自動保存をかけ直して、読み込みの前の変更を保存する（かけ直さないと、次の操作まで保存されない）。
reset([recordA, recordB], "A");
markActiveCharacterDirty("settings", "slider");
parseGate = deferred();
const brokenLoading = loadPuruPuruPackageFromFile({ name: "broken.purupuru", owner: "X", broken: true });
assert.equal(fireAutosaveTimer(), true, "読み込みの前の変更で、自動保存がかかっている");
await characterAutosavePromise;
assert.equal(patches.length, 0, "読み込みの途中は保存しない");
parseGate.resolve();
assert.equal(await brokenLoading, false);
assert.match(editStatus, /形式が正しくありません/);
assert.equal(liveOwner, "A");
assert.equal(characterDirty.settings, true);
assert.equal(fireAutosaveTimer(), true, "読み込みが終わったら、自動保存をかけ直す");
assert.equal(await characterAutosavePromise, true);
assert.deepEqual(profilesById.get("A").settingsPayload, { owner: "A" });
assert.equal(characterDirty.settings, false);
assert.equal(statusHistory.at(-1), "保存済み");
// 変更が無ければ、かけ直さない。
reset([recordA], "A");
assert.equal(await loadPuruPuruPackageFromFile({ name: "broken.purupuru", owner: "X", broken: true }), false);
assert.equal(fireAutosaveTimer(), false);

// 3-3. キャラ管理の準備中は、置き換え・書き出し・OBS への反映をしない（準備の最後に、保存済みのキャラが当たるため）。
reset([recordA], "A");
characterLibraryReady = false;
characterLibraryInitPending = true;
assert.equal(await loadPuruPuruPackageFromFile(replaceFile), false);
assert.match(editStatus, /準備中/);
assert.deepEqual(parsedFiles, []);
assert.equal(await savePuruPuruPackage(), false);
assert.equal(await pushObsSnapshot(), false);
assert.match(obsStatus, /準備中/);
assert.equal(await switchCharacterProfile("B"), false);
assert.match(editStatus, /準備中/);
// 準備に失敗した時（IndexedDB を使えない等）は、キャラ管理なしで置き換えられる。
characterLibraryInitPending = false;
assert.equal(await loadPuruPuruPackageFromFile(replaceFile), true);
assert.equal(liveOwner, "P");
assert.equal(patches.length, 0);
assert.equal(pendingCharacterSourceUpdate, null);

// 3-4. 切り替え・お絵描きの反映の途中も、書き出し・OBS への反映はしない。
reset([recordA], "A");
characterSwitching = true;
assert.equal(await pushObsSnapshot(), false);
assert.match(obsStatus, /切り替え中/);
characterSwitching = false;
drawingAvatarFinishing = true;
assert.equal(await savePuruPuruPackage(), false);
assert.match(editStatus, /お絵描きキャラの反映中/);

// 4-1. .purupuru の書き出し: 途中で画面のキャラが変わっても、写し取った時点のキャラだけを書き出す。
reset([recordA, recordB], "A");
onFirstEncode = () => showOnScreen("B");
await buildPuruPuruPackagePayload();
for (const path of Object.values(AVATAR_PACKAGE_ASSETS)) assert.equal(lastZipFiles[path], "png:A", path);
assert.equal(JSON.parse(lastZipFiles["settings.json"]).owner, "A");
assert.equal(lastZipFiles["items/item-1-item.png"], "u8:data:item-A");
assert.equal(lastZipFiles["thumbnail.png"], "u8:thumb:A");
assert.equal(liveOwner, "B");

// 4-2. OBS へのスナップショットも同じ。寸法の揃わない組は、送る前に止める。
reset([recordA, recordB], "A");
onFirstEncode = () => showOnScreen("B");
const snapshot = await buildObsSnapshotPayload();
assert.ok(Object.values(snapshot.avatarImages).every((value) => value === "data:A"), JSON.stringify(snapshot.avatarImages));
assert.deepEqual(snapshot.settings, { owner: "A" });
reset([recordA], "A");
images.eyesOpenMouthOpen = { owner: "A", width: CROP.w + 2, height: CROP.h };
await assert.rejects(buildObsSnapshotPayload(), /サイズが他のキャラ素材と一致しません/);
await assert.rejects(buildPuruPuruPackagePayload(), /サイズが他のキャラ素材と一致しません/);

// 4-3. 自動保存も、画像・設定・アイテム・サムネイルを同じ時点で写し取る。
reset([recordA, recordB], "A");
markActiveCharacterDirty("avatarImages", "replace");
onFirstEncode = () => showOnScreen("B");
assert.equal(await flushActiveCharacterAutosave({ reason: "autosave" }), true);
const saved = patches.at(-1);
assert.ok(Object.values(saved.avatarImageBlobs).every((value) => value === "png:A"), JSON.stringify(saved.avatarImageBlobs));
assert.deepEqual(saved.settingsPayload, { owner: "A" });
assert.deepEqual(saved.itemImageBlobs, { owner: "A" });
assert.equal(saved.thumbnailDataUrl, "thumb:A");
})();
`;

await vm.runInNewContext(characterLibraryProgram, {
  assert,
  console: { warn() {}, error() {}, log() {} },
});

// 通常画面が非表示の間も、OBS 連携が ON なら入力を送り続ける（rAF が止まるため、Worker のタイマーを合図にする）。
const hiddenInputDefinitions = [
  extractConst("HIDDEN_INPUT_PUMP_INTERVAL_MS"),
  extractConst("HIDDEN_INPUT_PUMP_MAX_DELTA_SECONDS"),
  extractConst("HIDDEN_INPUT_PUMP_WORKER_SOURCE"),
  extractFunction("function clamp("),
  extractFunction("function frameIndependentLerpFactor("),
  extractFunction("function advanceInputFrame("),
  extractFunction("function hiddenInputPumpShouldRun("),
  extractFunction("function createHiddenInputPumpTimer("),
  extractFunction("function startHiddenInputPump("),
  extractFunction("function stopHiddenInputPump("),
  extractFunction("function syncHiddenInputPump("),
  extractFunction("function hiddenInputPumpTick("),
  extractFunction("function resetFrameTimingOnResume("),
].join("\n\n");

const hiddenInputProgram = `
${hiddenInputDefinitions}

const OBS_MODE = false;
let obsPublishEnabled = true;
let hiddenInputPump = null;
let hiddenInputPumpLastTimestamp = 0;
let lastTickErrorLogAt = 0;
const TICK_ERROR_LOG_INTERVAL_MS = 2000;
let animationSeconds = 0;
let setupActive = false;
const state = { editMode: false, followSpeed: 30, targetX: 0.8, targetY: 0, angleX: 0, angleY: 0, rangePreviewDirection: null };
const document = { visibilityState: "visible" };
let now = 0;
const performance = { now: () => now };
let published = [];
let voiceUpdates = 0;
let detectCount = 0;
let loopEvents = [];
const faceTracker = { detectOnce() { detectCount += 1; } };
function setupModeActive() { return setupActive; }
function applyObsExternalTarget() {}
function updateIdleMotionTarget() {}
function setEditPreviewFromKey() {}
function maybeTriggerPoseSettleBlink() {}
function updateVoice() { voiceUpdates += 1; }
function publishObsInput(timestamp) { published.push(timestamp); }
function pauseMainAnimationLoop() { loopEvents.push("pause"); }
function resumeMainAnimationLoop() { loopEvents.push("resume"); }

const workers = [];
let workerShouldThrow = false;
class Worker {
  constructor(url) {
    if (workerShouldThrow) throw new Error("CSP で止められた");
    this.url = url;
    this.messages = [];
    this.terminated = false;
    this.onmessage = null;
    this.onerror = null;
    workers.push(this);
  }
  postMessage(message) { this.messages.push(message); }
  terminate() { this.terminated = true; }
}
const URL = { createObjectURL: () => "blob:pump", revokeObjectURL() {} };
const intervals = new Map();
let nextIntervalId = 1;
function setInterval(callback, ms) { const id = nextIntervalId++; intervals.set(id, { callback, ms }); return id; }
function clearInterval(id) { intervals.delete(id); }

// 表示中は動かさない（描画のループが送る）。
syncHiddenInputPump();
assert.equal(workers.length, 0);

// 非表示になったら、描画を止めて、Worker のタイマーで入力を進めて送る。
document.visibilityState = "hidden";
resetFrameTimingOnResume();
assert.deepEqual(loopEvents, ["pause"]);
assert.equal(workers.length, 1);
const worker = workers[0];
assert.deepEqual(worker.messages, [{ interval: HIDDEN_INPUT_PUMP_INTERVAL_MS }]);
now = 1000;
worker.onmessage();
now = 1033;
worker.onmessage();
assert.deepEqual(published, [1000, 1033]);
assert.equal(voiceUpdates, 2);
assert.equal(detectCount, 2, "顔の検出も 1 回分ずつ進める");
assert.ok(state.angleX > 0 && state.angleX < 0.8, "向きの追従も進む: " + state.angleX);

// 設定モードの間は、表示中と同じく送らない。
setupActive = true;
now = 1066;
worker.onmessage();
assert.equal(published.length, 2);
setupActive = false;

// 1 秒空いても、追従は大きく飛ばさない（1 回で進めるのは 0.25 秒分まで）。
const before = state.angleX;
now = 2066;
worker.onmessage();
assert.equal(published.length, 3);
assert.ok(state.angleX - before < 0.8 - before, "0.25 秒分だけ進める");

// 表示に戻ったら、Worker を止めて描画のループに戻す。
document.visibilityState = "visible";
resetFrameTimingOnResume();
assert.deepEqual(loopEvents, ["pause", "resume"]);
assert.equal(worker.terminated, true);
assert.equal(hiddenInputPump, null);

// OBS 連携が OFF の時は動かさない。非表示の間に OFF にしたら、次の合図で止まる。
obsPublishEnabled = false;
document.visibilityState = "hidden";
resetFrameTimingOnResume();
assert.equal(workers.length, 1);
obsPublishEnabled = true;
syncHiddenInputPump();
assert.equal(workers.length, 2);
obsPublishEnabled = false;
workers[1].onmessage();
assert.equal(workers[1].terminated, true);
assert.equal(hiddenInputPump, null);
assert.equal(published.length, 3);

// Worker を作れない時・Worker が動かなかった時は、ページのタイマーで続ける。
obsPublishEnabled = true;
workerShouldThrow = true;
syncHiddenInputPump();
assert.equal(intervals.size, 1);
const [fallback] = intervals.values();
assert.equal(fallback.ms, HIDDEN_INPUT_PUMP_INTERVAL_MS);
now = 3000;
fallback.callback();
assert.equal(published.at(-1), 3000);
stopHiddenInputPump();
assert.equal(intervals.size, 0);
workerShouldThrow = false;
syncHiddenInputPump();
const failing = workers.at(-1);
failing.onerror({ preventDefault() {} });
assert.equal(failing.terminated, true);
assert.equal(intervals.size, 1);
assert.equal(hiddenInputPump.worker, null);
stopHiddenInputPump();
assert.equal(intervals.size, 0);
`;

vm.runInNewContext(hiddenInputProgram, { assert, Blob, console: { warn() {}, error() {}, log() {} } });

// Worker の中で動かす小さなスクリプト: 受け取った間隔でタイマーを始め（前のタイマーは止める）、0 で止める。
{
  const workerSource = vm.runInNewContext(`${extractConst("HIDDEN_INPUT_PUMP_WORKER_SOURCE")}\nHIDDEN_INPUT_PUMP_WORKER_SOURCE;`);
  const posted = [];
  const timers = new Map();
  let nextTimerId = 1;
  const workerSelf = { postMessage: (value) => posted.push(value), onmessage: null };
  vm.runInNewContext(workerSource, {
    self: workerSelf,
    setInterval: (callback, ms) => {
      const id = nextTimerId;
      nextTimerId += 1;
      timers.set(id, { callback, ms });
      return id;
    },
    clearInterval: (id) => timers.delete(id),
  });
  workerSelf.onmessage({ data: { interval: 33 } });
  assert.equal(timers.size, 1);
  const [timer] = timers.values();
  assert.equal(timer.ms, 33);
  timer.callback();
  assert.deepEqual(posted, [0]);
  workerSelf.onmessage({ data: { interval: 50 } });
  assert.equal(timers.size, 1, "前のタイマーを止めてから始める");
  assert.equal([...timers.values()][0].ms, 50);
  workerSelf.onmessage({ data: { interval: 0 } });
  assert.equal(timers.size, 0);
}

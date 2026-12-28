import fs from "node:fs";

const html = fs.readFileSync("web_demo/index.html", "utf8");
const scripts = [...html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)]
    .map(match => match[1])
    .filter(Boolean);

if (!scripts.length) {
    throw new Error("index.html 中没有找到内联 JavaScript");
}

new Function(scripts.at(-1));

const ids = [...html.matchAll(/\sid="([^"]+)"/g)].map(match => match[1]);
const duplicates = ids.filter((id, index) => ids.indexOf(id) !== index);
if (duplicates.length) {
    throw new Error(`发现重复 DOM id: ${[...new Set(duplicates)].join(", ")}`);
}

if (html.includes(".replaceAll(")) {
    throw new Error("仍包含旧版 QtWebEngine 不支持的 String.replaceAll");
}

for (const marker of [
    'assets/meomeo-mascots.png',
    'id="meomeo-compact-layout"',
    'id="action-chips"',
    'id="manage-actions"',
    'id="action-library-dialog"',
    'id="action-editor-form"',
    'api/action-library',
    'id="volcengine-key-guide"',
    'id="minimax-key-guide"',
    'id="endpoint-value"',
]) {
    if (!html.includes(marker)) throw new Error(`新版界面缺少关键标记: ${marker}`);
}

if (!html.includes("available.slice(0, 6)")) {
    throw new Error("紧凑版快捷动作数量不是 6 个");
}

if (!html.includes("generatedVideoId || document.getElementById(\"result-section\").classList.contains(\"show\")")) {
    throw new Error("生成结果页缺少重复生成保护");
}

console.log(`Frontend syntax OK; ${ids.length} unique DOM ids.`);

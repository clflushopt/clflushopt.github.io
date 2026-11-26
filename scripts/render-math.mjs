// Pre-renders display math so pages ship no math JavaScript.
//
// Scans content/ for blocks written as
//
//   <div class="math">
//   $$ ...TeX... $$
//   </div>
//
// renders each with KaTeX, and writes data/math.json as a list of
// ["$$...TeX...$$", "<rendered HTML>"] pairs. templates/page.html swaps each
// source string for its HTML on pages that set `[extra] math = true`.
//
// It also copies KaTeX's stylesheet and its woff2 fonts into static/katex/
// (git-ignored) so math pages load nothing from third parties. The woff and
// ttf fallbacks are dropped: every current browser uses woff2.
//
// Run `npm run math` after adding or editing a formula; CI runs it on deploy.
import { copyFileSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import katex from "katex";

const walk = (dir) =>
  readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return walk(path);
    return path.endsWith(".md") ? [path] : [];
  });

const block = /<div class="math">\s*(\$\$[\s\S]*?\$\$)\s*<\/div>/g;
const rendered = new Map();

for (const file of walk("content")) {
  for (const [, source] of readFileSync(file, "utf8").matchAll(block)) {
    if (rendered.has(source)) continue;
    try {
      rendered.set(
        source,
        katex.renderToString(source.slice(2, -2), { displayMode: true, throwOnError: true }),
      );
    } catch (err) {
      console.error(`${file}: ${err.message}`);
      process.exit(1);
    }
  }
}

const pairs = [...rendered].sort(([a], [b]) => a.localeCompare(b));
writeFileSync("data/math.json", JSON.stringify(pairs, null, 1) + "\n");
console.log(`rendered ${pairs.length} formula(s) into data/math.json`);

const dist = "node_modules/katex/dist";
const out = "static/katex";
rmSync(out, { recursive: true, force: true });
mkdirSync(join(out, "fonts"), { recursive: true });
const css = readFileSync(join(dist, "katex.min.css"), "utf8").replace(
  /,url\(fonts\/[^)]+\.(?:woff|ttf)\) format\("(?:woff|truetype)"\)/g,
  "",
);
if (/\.(?:woff|ttf)\)/.test(css)) {
  console.error("katex.min.css: unexpected font reference left after stripping woff/ttf");
  process.exit(1);
}
writeFileSync(join(out, "katex.min.css"), css);
const fonts = readdirSync(join(dist, "fonts")).filter((f) => f.endsWith(".woff2"));
for (const f of fonts) copyFileSync(join(dist, "fonts", f), join(out, "fonts", f));
console.log(`copied katex.min.css and ${fonts.length} woff2 font(s) into ${out}/`);

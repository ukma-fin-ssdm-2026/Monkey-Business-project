// Export measurements and screenshots, excluding session tokens and traces.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const input = path.resolve(process.argv[2] ?? path.join(root, "tmp/nfr-results/results.json"));
const output = path.resolve(process.argv[3] ?? path.join(root, "docs/validation/evidence/nfr"));
const report = JSON.parse(fs.readFileSync(input, "utf8"));
fs.mkdirSync(output, { recursive: true });
const summary = [];
function walk(suite) {
  for (const spec of suite.specs ?? []) {
    for (const test of spec.tests) {
      for (const result of test.results) {
        summary.push({ title: spec.title, status: result.status, durationMs: result.duration });
        for (const attachment of result.attachments ?? []) {
          if (!["performance.json", "first-card-time.json"].includes(attachment.name)) continue;
          const data = attachment.body
            ? Buffer.from(attachment.body, "base64") : fs.readFileSync(attachment.path);
          fs.writeFileSync(path.join(output, attachment.name), data);
        }
      }
    }
  }
  for (const child of suite.suites ?? []) walk(child);
}
walk(report);
fs.writeFileSync(path.join(output, "summary.json"), JSON.stringify({
  startedAt: report.stats.startTime, summary,
}, null, 2) + "\n");
for (const file of fs.readdirSync(path.dirname(input), { recursive: true })) {
  if (["board-360.png", "card-360.png"].includes(path.basename(file))) {
    fs.copyFileSync(path.join(path.dirname(input), file), path.join(output, path.basename(file)));
  }
}
console.log(`Exported ${summary.length} results to ${output}`);

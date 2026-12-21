import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const defaultPkg = path.resolve(
  path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1")),
  "../../dealbench/node_modules/@openuidev/lang-core/dist/index.mjs",
);
const pkgPath = process.env.OPENUI_LANG_CORE_PATH || defaultPkg;
const { createStreamingParser, createParser } = await import(pathToFileURL(pkgPath).href);

const raw = fs.readFileSync(0, "utf8");
const payload = JSON.parse(raw);

function summarize(res) {
  return {
    rootType: res?.root?.typeName ?? null,
    rootIsNull: res?.root == null,
    statementCount: res?.meta?.statementCount ?? 0,
    incomplete: Boolean(res?.meta?.incomplete),
    unresolved: res?.meta?.unresolved ?? [],
    orphaned: res?.meta?.orphaned ?? [],
    stateKeys: Object.keys(res?.stateDeclarations ?? {}).sort(),
    errorCodes: (res?.meta?.errors ?? []).map((e) => `${e.code}:${e.statementId ?? ""}`).sort(),
  };
}

const out = [];
for (const c of payload.cases) {
  const sp = createStreamingParser(c.schema, c.rootName);
  const steps = [];
  for (let i = 0; i < c.text.length; i++) {
    const res = sp.push(c.text[i]);
    steps.push(summarize(res));
  }
  const finalStreamed = sp.getResult(true);
  const singleShot = createParser(c.schema, c.rootName).parse(c.text);
  out.push({
    id: c.id,
    chars: c.text.length,
    steps,
    finalStreamed: summarize(finalStreamed),
    singleShot: summarize(singleShot),
    finalRoot: finalStreamed?.root ?? null,
    singleRoot: singleShot?.root ?? null,
  });
}

process.stdout.write(JSON.stringify({ pkgPath, cases: out }));

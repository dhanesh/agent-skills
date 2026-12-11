// node:test id reporter for workflow.py (spec R3): one JSON line per finished test or
// suite, with the file node itself reports. workflow.py adds it to the rail straight after
// `--test` as --test-reporter=<this> --test-reporter-destination=<file>.
export default async function* (source) {
  for await (const ev of source) {
    if (ev.type === 'test:pass' || ev.type === 'test:fail') {
      const d = ev.data;
      // node does not fail a run on a todo test, and a todo test does not run: skip
      yield JSON.stringify({outcome: d.skip || d.todo ? 'skip' : (ev.type === 'test:pass' ? 'pass' : 'fail'),
        name: d.name, file: d.file ?? null, nesting: d.nesting, kind: d.details?.type ?? null}) + '\n';
    }
  }
}

// node:test id reporter (design prototype): one JSON line per finished test or suite,
// with the file node itself reports. Added to the rail as
// --test-reporter=<this> --test-reporter-destination=<file>.
export default async function* (source) {
  for await (const ev of source) {
    if (ev.type === 'test:pass' || ev.type === 'test:fail') {
      const d = ev.data;
      yield JSON.stringify({outcome: ev.type === 'test:pass' ? (d.skip || d.todo ? 'skip' : 'pass') : 'fail',
        name: d.name, file: d.file ?? null, nesting: d.nesting, kind: d.details?.type ?? null}) + '\n';
    }
  }
}

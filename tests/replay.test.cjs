const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const html = fs.readFileSync(path.join(root, 'docs/index.html'), 'utf8');
const scripts = Array.from(html.matchAll(/<script>([\s\S]*?)<\/script>/g), m => m[1]);
const context = vm.createContext({});
vm.runInContext(scripts[0], context);
vm.runInContext(scripts[1], context);
const [incident, resolution] = vm.runInContext('caseData', context);
const diagnose = context.diagnose;

test('published case contains the canonical incident and separate resolution', () => {
  for (const [name, fixture] of [['incident', incident], ['resolution', resolution]]) {
    const file = path.join(root, 'cases', 'esp32-bme280', name + '.json');
    assert.deepEqual(JSON.parse(JSON.stringify(fixture)), JSON.parse(fs.readFileSync(file,'utf8')));
    assert.equal(fixture.provenance, 'synthetic');
  }
  assert.doesNotMatch(JSON.stringify(incident), /0x60|24\.18/);
});
test('only a failed configured address and an ACK at the alternate address suggest a mismatch', () => {
  const report = diagnose(incident.source, incident.runs.mismatch);
  assert.equal(report.state, 'candidate');
  assert.equal(report.configured, 0x76);
  assert.equal(report.sourceLine, 0);
  assert.equal(report.probes[1].line, 2);
  assert.equal(diagnose(incident.source, ['probe 0x76 -> ESP_ERR_NOT_FOUND','probe 0x20 -> ESP_OK']).state,'incomplete');
  assert.equal(diagnose([],incident.runs.mismatch).state,'incomplete');
});
test('timeout and missing data are distinct from a confirmed responder', () => {
  assert.equal(diagnose(incident.source, incident.runs.timeout).state, 'timeout');
  assert.equal(diagnose(incident.source, incident.runs.partial).state, 'incomplete');
  assert.equal(diagnose(resolution.fixedSource, resolution.after).state, 'responding');
});
test('reveal fixtures identify the sensor and record the changed address and two samples', () => {
  assert.match(resolution.verification.join('\n'), /read 0x77 reg 0xD0 -> 0x60/);
  assert.equal(resolution.fixedSource.filter((s,i) => s !== incident.source[i]).length,1);
  assert.equal(resolution.after.filter(s => s.includes('sample')).length,2);
});

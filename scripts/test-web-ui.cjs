// Exercise the real UI module without browser or network dependencies.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

class Element {
  constructor() { this.children = []; this.hidden = false; this.disabled = false; this.value = ''; }
  replaceChildren(...nodes) { this.children = nodes; }
  append(...nodes) { this.children.push(...nodes); }
}

const ids = Object.fromEntries(['question', 'act', 'submit', 'claims', 'exceptions', 'evidence',
  'rejected', 'evidence-box', 'rejected-box', 'status'].map(id => [id, new Element()]));
const context = vm.createContext({
  document: { getElementById: id => ids[id], createElement: () => new Element(), addEventListener() {} },
  fetch: async () => { throw new Error('Network failure'); },
});
vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/regrag/static/app.js'), 'utf8'), context);

for (const url of [
  'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32024R1689',
  'https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.600-1.pdf#page=10',
  'https://ec.europa.eu/newsroom/dae/redirection/document/118120#page=4',
]) {
  context.testUrl = url;
  const node = vm.runInContext('link(testUrl, "Source")', context);
  assert.equal(node.href, url);
  assert.equal(node.rel, 'noopener noreferrer');
}
for (const url of ['javascript:alert(1)', 'https://ec.europa.eu.attacker.test/newsroom/dae/redirection/document/1',
  'https://ec.europa.eu/unreviewed-path', 'https://nvlpubs.nist.gov.attacker.test/x']) {
  context.testUrl = url;
  assert.equal(vm.runInContext('link(testUrl, "Source")', context).href, undefined);
}

function texts(node) {
  return [node.textContent || '', ...(node.children || []).flatMap(child => typeof child === 'string' ? [child] : texts(child))];
}

// An answer that cites Article 53(1)(a) but not the open-source exception in 53(2).
context.testResult = {
  status: 'answered', abstention_reason: '', rejected_claims: [],
  claims: [{ statement: 'Providers must draw up technical documentation.', url: '', citation: 'AI Act Article 53(1), point (a)',
             support: 'supported', quote: '(a) draw up the technical documentation' }],
  exception_check: { status: 'incomplete', linked: 1, covered: [], missing: [{
    citation: 'AI Act Article 53(2)', unit_ids: ['AI_ACT-art-53-par-2'],
    url: 'https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32024R1689#art_53',
    text: '2. The obligations set out in paragraph 1, points (a) and (b), shall not apply to ...',
    exception_to: ['AI Act Article 53(1), point (a)'], in_evidence: true, claim_rejected: true }] },
  evidence: [{ id: 'AI_ACT-art-53-par-2', url: '', citation: 'AI Act Article 53(2)', text: '2. ...',
               retrieval: 'linked_exception', score: null, reranker_score: null }],
};
vm.runInContext('render(testResult)', context);
const summary = () => texts(ids.status).join(' ');
assert.match(summary(), /Check citation coverage/);
assert.doesNotMatch(summary(), /Uncited exception/);
const notice = texts(ids.exceptions).join(' | ');
assert.match(notice, /Linked exceptions to review/);
assert.match(notice, /AI Act Article 53\(2\)/);
assert.match(notice, /exception to AI Act Article 53\(1\), point \(a\)/);
assert.match(notice, /claim rejected by verification/);
assert.match(notice, /shall not apply/);
assert.equal(ids.exceptions.children[0].children[2].children[0].children[0].href,
  'https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32024R1689#art_53');
assert.match(texts(ids.evidence).join(' '), /linked exception/);
context.testResult.exception_check = { status: 'complete', linked: 1, covered: ['AI Act Article 53(2)'], missing: [] };
vm.runInContext('render(testResult)', context);
assert.match(texts(ids.exceptions).join(' '), /All linked exception excerpts have citations: AI Act Article 53\(2\)/);
assert.match(texts(ids.exceptions).join(' '), /Review the claims and source text for completeness and applicability/);
assert.doesNotMatch(texts(ids.exceptions).join(' '), /are stated in the answer/);
const points = Array.from('abcdefgh', p => 'DORA-art-16-par-1-pt-' + p);
context.testResult.exception_check = { status: 'incomplete', linked: 1, covered: [], missing: [{
  citation: 'DORA Article 16(1)', unit_ids: points, uncited_unit_ids: points.slice(1),
  text: 'Entity types (a) and (b).', exception_to: ['DORA Article 6(1)'] }] };
vm.runInContext('render(testResult)', context);
assert.match(summary(), /DORA Article 16\(1\).*Partial citation coverage.*1 of 8/);
assert.doesNotMatch(summary(), /Entity types/);
assert.match(texts(ids.exceptions).join(' '), /1 of 8 points cited/);
assert.match(texts(ids.exceptions).join(' '), /Citation coverage by provision/);
assert.doesNotMatch(texts(ids.exceptions).join(' '), /missing|no citation|Linked exceptions to review/);
assert.match(texts(ids.exceptions).join(' '), /Entity types/);
context.testResult.exception_check.missing[0].uncited_unit_ids = points;
vm.runInContext('render(testResult)', context);
assert.match(texts(ids.exceptions).join(' '), /0 of 8 points cited/);
assert.match(texts(ids.exceptions).join(' '), /Linked exceptions to review/);
assert.match(summary(), /Uncited exception.*0 of 8/);
assert.doesNotMatch(texts(ids.exceptions).join(' '), /who is exempt/);
context.testResult.exception_check.missing[0].scope_stated = true;
vm.runInContext('render(testResult)', context);
assert.match(summary(), /Exemption stated, check separate duties/);
assert.doesNotMatch(summary(), /Uncited exception/);
assert.match(texts(ids.exceptions).join(' '), /The answer states who is exempt/);
assert.match(texts(ids.exceptions).join(' '), /0 of 8 points cited/);
assert.match(texts(ids.exceptions).join(' '), /Entity types/);
context.testResult.exception_check.missing[0].uncited_unit_ids = points.slice(1);
context.testResult.exception_check.missing[0].text = null;
vm.runInContext('render(testResult)', context);
assert.match(summary(), /Source text unavailable/);
assert.match(texts(ids.exceptions).join(' '), /Source text could not be loaded/);
assert.match(texts(ids.exceptions).join(' '), /Linked exceptions to review/);
context.testResult.exception_check = {status: 'complete', linked: 1, covered: ['DORA Article 16(1)'],
  covered_details: [{citation: 'DORA Article 16(1)', unit_ids: points, uncited_unit_ids: []}], missing: []};
vm.runInContext('render(testResult)', context);
assert.doesNotMatch(summary(), /Review before/);
assert.match(texts(ids.exceptions).join(' '), /8 of 8 points cited/);
// A shortened passage is shown first and the complete source text stays available.
const claim = context.testResult.claims[0];
const card = () => { vm.runInContext('render(testResult)', context); return texts(ids.claims).join(' '); };
claim.quote = 'Full page. An exception applies.';
claim.passage = 'An exception applies.';
assert.equal(card().split('An exception applies.').length - 1, 2);
assert.match(card(), /Show the full source text; other conditions may apply \(32 characters\)/);
claim.passage = '';
assert.equal(card().split('An exception applies.').length - 1, 1);
assert.match(card(), /Statement quoted from the source/);
claim.passage = null;
assert.doesNotMatch(card(), /Show the full/);
delete claim.passage;  // answers saved before passages existed
assert.match(card(), /Full page\. An exception applies\./);
const provision = {citation: 'DORA Article 16(1)', unit_ids: points, uncited_unit_ids: points,
  text: 'Exempt entities. Duty text.', passage: 'Exempt entities.', exception_to: []};
context.testResult.exception_check = {status: 'incomplete', linked: 1, covered: [], missing: [provision]};
vm.runInContext('render(testResult)', context);
assert.equal(texts(ids.exceptions).join(' ').split('Exempt entities.').length - 1, 2);
assert.match(texts(ids.exceptions).join(' '), /full provision with its 8 separate duties/);
provision.scope_stated = true;
vm.runInContext('render(testResult)', context);
assert.equal(texts(ids.exceptions).join(' ').split('Exempt entities.').length - 1, 1);
context.testResult.exception_check = null;
vm.runInContext('render(testResult)', context);
assert.equal(ids.exceptions.children.length, 0);

const savedEvidence = context.testResult.evidence;
context.testResult.evidence = [8, 1].map(n => ({
  id: 'AI_ACT-annex-III-' + n, text: 'Entry ' + n, citation: 'Annex III, point ' + n, retrieval: 'linked_annex'
}));
vm.runInContext('render(testResult)', context);
assert.match(summary(), /2 of 8 entries.*Entry 1.*Entry 8/);
context.testResult.evidence = savedEvidence;
vm.runInContext('render(testResult)', context);
assert.doesNotMatch(summary(), /Annex III/);

// An independent review may withhold a supported-looking draft. Never display it.
context.testResult.exception_check = {status: 'incomplete', covered: [], missing: [
  provision, {...provision, citation: 'Another provision', scope_stated: false}
]};
vm.runInContext('render(testResult)', context);
const rows = ids.status.children[1].children[2].children;
assert.equal(rows.length, 2);
for (const [i, row] of rows.entries()) {
  const target = ids.exceptions.children[0].children[i + 2];
  assert.equal(row.children[0].href, '#' + target.id);
  assert.equal(target.tabIndex, -1);
}
assert.notEqual(rows[0].children[0].href, rows[1].children[0].href);
context.testResult.status = 'review_required';
context.testResult.claims = [];
context.testResult.withheld_claims = [{statement: 'Withheld draft text'}];
context.testResult.exception_audit = {status: 'omission_found', findings: [{
  citation: 'DORA Article 99', url: 'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32022R2554',
  note: 'An exception was omitted.', quote: 'An alternative regime applies.'}]};
vm.runInContext('render(testResult)', context);
assert.match(texts(ids.status).join(' '), /Answer withheld for review/);
assert.doesNotMatch(summary(), /Review before/);
context.testResult.exception_check = null;
assert.equal(ids.claims.children.length, 0);
assert.match(texts(ids.exceptions).join(' '), /An alternative regime applies/);
assert.doesNotMatch(texts(ids.exceptions).join(' '), /Withheld draft text/);
context.testResult.exception_audit = {status: 'unavailable', findings: []};
vm.runInContext('render(testResult)', context);
assert.match(texts(ids.exceptions).join(' '), /review could not be completed/);
context.testResult.exception_audit = {status: 'no_omission_found', findings: []};
vm.runInContext('render(testResult)', context);
assert.match(texts(ids.exceptions).join(' '), /Other exceptions may exist/);
context.testResult.exception_audit = {status: 'disabled'};
vm.runInContext('render(testResult)', context);
assert.equal(ids.exceptions.children.length, 0);

(async () => {
  context.testResult.status = 'answered';
  context.testResult.exception_check = {status: 'incomplete', covered: [], missing: [provision]};
  vm.runInContext('render(testResult)', context);
  assert.match(summary(), /Review before/);
  ids.question.value = 'What does DORA say?';
  for (const id of ['claims', 'exceptions', 'evidence', 'rejected']) ids[id].append('previous response');
  await vm.runInContext('ask({preventDefault(){}})', context);
  for (const id of ['claims', 'exceptions', 'evidence', 'rejected']) assert.equal(ids[id].children.length, 0);
  assert.equal(ids['evidence-box'].hidden, true);
  assert.equal(ids['rejected-box'].hidden, true);
  assert.doesNotMatch(summary(), /Review before/);
  assert.equal(ids.submit.disabled, false);
  assert.match(ids.status.children[0].textContent, /Network failure/);
  console.log('PASS: official citation links, hostile URL rejection, exception notice and stale-evidence cleanup');
})();

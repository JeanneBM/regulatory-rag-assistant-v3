"use strict";

const $ = (id) => document.getElementById(id);

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function link(url, text) {
  const a = el("a", "source", text);
  if (url && (url.startsWith("https://eur-lex.europa.eu/") ||
              url.startsWith("https://nvlpubs.nist.gov/") ||
              url.startsWith("https://ec.europa.eu/newsroom/dae/redirection/document/"))) {
    a.href = url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
  }
  return a;
}

// `passage` shortens what is shown first. The complete source text always stays on the page.
function sourceText(full, passage, label) {
  if (passage === undefined || passage === null) return [el("blockquote", "quote", full)];
  const more = el("details", "full-text");
  more.append(el("summary", null, `${label} (${full.length} characters)`));
  more.append(el("blockquote", "quote", full));
  return passage ? [el("blockquote", "quote", passage), more] : [more];
}

function claimCard(claim, rejected) {
  const card = el("article", rejected ? "claim rejected" : "claim");
  card.append(el("p", "statement", claim.statement));
  const meta = el("p", "meta");
  meta.append(link(claim.url, claim.citation));
  meta.append(el("span", `badge ${claim.support}`, claim.support));
  card.append(meta);
  if (claim.support_note) card.append(el("p", "note", claim.support_note));
  card.append(...sourceText(claim.quote, claim.passage, claim.passage
    ? "Show the full source text; other conditions may apply" : "Statement quoted from the source. Show the full text"));
  return card;
}

function citationCount(item) {
  const ids = item.unit_ids;
  if (!ids?.length || !item.uncited_unit_ids) return "";
  const cited = ids.length - item.uncited_unit_ids.length;
  const points = ids.every(id => id.includes("-pt-"));
  const unit = points ? "point" : "excerpt";
  return `${cited} of ${ids.length} ${unit}${ids.length === 1 ? "" : "s"} cited`;
}

function needsAttention(item) {
  return !item.text || !item.uncited_unit_ids ||
    (item.uncited_unit_ids.length === item.unit_ids.length && !item.scope_stated);
}

function reviewSummary(check) {
  const box = el("section", check.missing.some(needsAttention) ? "exceptions" : "exceptions coverage");
  box.append(el("h3", null, "Review before relying on this answer"));
  box.append(el("p", "note", "Check whether these linked provisions apply to your question."));
  const list = el("ul");
  for (const [index, item] of check.missing.entries()) {
    const row = el("li");
    const jump = el("a", "source", item.citation);
    jump.href = `#linked-provision-${index}`;
    const count = citationCount(item);
    const labels = [];
    if (!item.text) labels.push("Source text unavailable");
    if (!count) labels.push("Check citation coverage");
    else if (item.uncited_unit_ids.length === item.unit_ids.length) {
      labels.push(item.scope_stated ? "Exemption stated, check separate duties" : "Uncited exception");
    } else labels.push("Partial citation coverage");
    if (count) labels.push(count);
    row.append(jump, " — " + labels.join(" · "));
    list.append(row);
  }
  box.append(list);
  return box;
}

function exceptionNotice(check) {
  if (!check || check.status === "none") return [];
  // Older saved answers only have the list of covered labels.
  const covered = check.covered_details
    ? check.covered_details.map(item => `${item.citation} (${citationCount(item)})`)
    : check.covered || [];
  if (check.status === "complete") {
    return [el("p", "exceptions-ok", `All linked exception excerpts have citations: ${covered.join("; ")}. ` +
      "Review the claims and source text for completeness and applicability.")];
  }
  const warning = check.missing.some(needsAttention);
  const box = el("section", warning ? "exceptions" : "exceptions coverage");
  box.append(el("h3", null, warning ? "Linked exceptions to review" : "Citation coverage by provision"));
  box.append(el("p", "note", "Check the full source text for conditions and exceptions that apply to your question."));
  if (covered.length) box.append(el("p", "note", covered.join("; ")));
  for (const [index, item] of check.missing.entries()) {
    const card = el("article", "exception");
    card.id = `linked-provision-${index}`;
    card.tabIndex = -1;
    const meta = el("p", "meta");
    meta.append(link(item.url, item.citation));
    if (item.exception_to.length) meta.append(el("span", "score", `exception to ${item.exception_to.join("; ")}`));
    if (item.claim_rejected) meta.append(el("span", "badge partial", "claim rejected by verification"));
    const count = citationCount(item);
    const uncited = item.uncited_unit_ids?.length === item.unit_ids?.length;
    meta.append(el("span", uncited ? "badge partial" : "badge", count || "Review citation coverage"));
    card.append(meta);
    if (item.scope_stated) card.append(el("p", "note", "The answer states who is exempt and from which provisions. " +
      "The points below set separate duties for those entities; check the ones the answer does not cite."));
    if (item.text) card.append(...sourceText(item.text, item.scope_stated && item.passage ? "" : item.passage,
      `Show the full provision with its ${item.unit_ids.length} separate duties`));
    else card.append(el("p", "note", "Source text could not be loaded. Open the citation to review it."));
    box.append(card);
  }
  return [box];
}

function auditNotice(audit) {
  if (!audit || ["disabled", "not_run"].includes(audit.status)) return [];
  const box = el("section", "exceptions");
  box.append(el("h3", null, "Additional exception review"));
  box.append(el("p", "note", audit.status === "no_omission_found"
    ? "No omission was identified in the searched evidence. Other exceptions may exist."
    : "The answer has been withheld: an exception may be missing, or the review could not be completed."));
  for (const finding of audit.findings || []) {
    const item = el("article", "exception");
    item.append(link(finding.url, finding.citation));
    item.append(el("p", "note", finding.note));
    item.append(el("blockquote", "quote", finding.quote));
    box.append(item);
  }
  return [box];
}

function render(result) {
  const labels = {
    answered: "Answer",
    review_required: "Answer withheld for review",
    insufficient_evidence: "Not enough evidence to answer",
    retrieval_only: "Evidence only (generation is not configured)",
  };
  $("status").replaceChildren(el("h2", `status ${result.status}`, labels[result.status] || result.status));
  if (result.abstention_reason) $("status").append(el("p", "reason", result.abstention_reason));

  const check = result.exception_check;
  if (result.status === "answered" && check?.status === "incomplete" && check.missing.length) {
    $("status").append(reviewSummary(check));
  }

  const annex = result.evidence.filter(e => /^AI_ACT-annex-III-[1-8]$/.test(e.id))
    .sort((a, b) => a.id.localeCompare(b.id));
  if (annex.length && ["answered", "retrieval_only"].includes(result.status)) {
    const list = el("details", "full-text");
    list.append(el("summary", null, `Annex III · source text for ${annex.length} of 8 entries`));
    for (const entry of annex) {
      list.append(link(entry.url, entry.citation), el("blockquote", "quote", entry.text));
    }
    $("status").append(list);
  }

  $("claims").replaceChildren(...result.claims.map((c) => claimCard(c, false)));
  $("exceptions").replaceChildren(...exceptionNotice(result.exception_check), ...auditNotice(result.exception_audit));

  $("rejected-box").hidden = result.rejected_claims.length === 0;
  $("rejected").replaceChildren(...result.rejected_claims.map((c) => claimCard(c, true)));

  $("evidence-box").hidden = result.evidence.length === 0;
  $("evidence-box").open = result.status === "retrieval_only";
  $("evidence").replaceChildren(...result.evidence.map((e) => {
    const item = el("article", "evidence");
    const head = el("p", "meta");
    head.append(link(e.url, e.citation));
    const score = e.reranker_score ?? e.score;
    if (typeof score === "number") head.append(el("span", "score", `score ${score.toFixed(3)}`));
    if (e.retrieval === "linked_annex") head.append(el("span", "badge linked", "linked annex"));
    if (e.retrieval === "linked_exception") head.append(el("span", "badge linked", "linked exception"));
    item.append(head);
    if (e.article_title) item.append(el("p", "title", e.article_title));
    item.append(el("blockquote", "quote", e.text));
    return item;
  }));
}

async function ask(event) {
  event.preventDefault();
  const question = $("question").value.trim();
  if (question.length < 3) return;
  $("submit").disabled = true;
  $("claims").replaceChildren();
  $("exceptions").replaceChildren();
  $("evidence").replaceChildren();
  $("rejected").replaceChildren();
  $("evidence-box").hidden = true;
  $("rejected-box").hidden = true;
  $("status").replaceChildren(el("p", "pending", "Searching the sources..."));
  try {
    const response = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, act: $("act").value || null }),
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.detail || `HTTP ${response.status}`);
    render(body);
  } catch (error) {
    $("status").replaceChildren(el("p", "error", `Request failed: ${error.message}`));
  } finally {
    $("submit").disabled = false;
  }
}

async function loadInfo() {
  try {
    const info = await (await fetch("/api/info")).json();
    const corpus = info.corpus || {};
    const parts = [`Backend: ${info.backend}`, `verification: ${info.verification}`];
    if (corpus.fetched_at) parts.push(`sources fetched ${corpus.fetched_at.slice(0, 10)}`);
    if (corpus.corpus_sha256) parts.push(`corpus ${corpus.corpus_sha256.slice(0, 12)}`);
    $("corpus").textContent = parts.join(" · ");
  } catch (_) {
    $("corpus").textContent = "";
  }
}

document.addEventListener("DOMContentLoaded", () => {
  $("ask-form").addEventListener("submit", ask);
  loadInfo();
});

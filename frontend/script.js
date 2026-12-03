'use strict';

const API_BASE = 'http://127.0.0.1:8000';
const MAX_QUESTION_CHARS = 4000;

const $ = (id) => document.getElementById(id);
const state = {
  data: null,
  filter: 'all',
  loadingTimer: null,
  stageIndex: 0,
  toastTimer: null,
};

/* ============================================================
   DOM HELPERS (safe — no innerHTML with external data)
   ============================================================ */
function el(tag, cls = '', content = '') {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (content !== '') node.textContent = content;
  return node;
}

const number = (value, fallback = 0) => {
  const n = Number(value);
  return Number.isFinite(n) ? n : fallback;
};

const percent = (value, fallback = 0) => Math.round(number(value, fallback));

const scorePercent = (value) => {
  if (value === null || value === undefined || value === '') return '—';
  return `${Math.max(0, Math.min(100, Math.round(number(value))))}%`;
};

const coveragePercent = (value) => {
  // Backend evidence_coverage is a 0..1 ratio.
  return scorePercent(number(value, 0) * 100);
};

const available = (model) => model && model.status === 'verified';

const verdictLabel = (value) => {
  const map = { TRUE: '✓ VERIFIED', FALSE: '✗ FALSE', UNCERTAIN: '? UNCERTAIN' };
  return map[value] || '? UNCERTAIN';
};

const verdictClass = (value) => String(value || 'UNCERTAIN').toLowerCase();

function credibilityLabel(model) {
  const score = number(model.overall_score, -1);
  if (score < 0) return 'Unavailable';
  if (score >= 75) return 'Highly reliable';
  if (score >= 45) return 'Mixed evidence';
  if (score > 0) return 'Limited evidence';
  return 'Not rated';
}

function providerMessage(model) {
  const raw = String(model.error_category || 'PROVIDER_REQUEST_FAILED').toLowerCase();
  const map = {
    insufficient_credits: 'Insufficient credits',
    insufficient_credits_or_license: 'Insufficient credits or license',
    authentication_failed: 'Authentication failed',
    model_unavailable: 'Configured model unavailable',
    connection_failed: 'Provider connection failed',
    provider_rate_limited: 'Rate limit reached — please wait a while before retrying, or add credits to the provider to raise the limit.',
    provider_temporarily_unavailable: 'Model temporarily unavailable — the provider is experiencing high demand. Please try again shortly.',
    provider_request_failed: 'Provider request unavailable',
  };
  return map[raw] || 'Provider request unavailable';
}

function evidenceLabel(label) {
  const map = {
    SUPPORTS: 'Supports',
    CONTRADICTS: 'Contradicts',
    CONTEXT: 'Relevant',
    IRRELEVANT: 'Irrelevant',
  };
  return map[label] || 'Relevant';
}

function toast(message) {
  $('toast').textContent = message;
  $('toast').classList.add('show');
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => $('toast').classList.remove('show'), 2400);
}

function metric(label, amount, tone = '') {
  const box = el('div', `metric ${tone}`.trim());
  box.append(el('span', '', label), el('strong', '', String(amount)));
  return box;
}

/* ============================================================
   SAFE LIGHT MARKDOWN RENDERING
   ============================================================ */
function appendInline(parent, text) {
  const tokens = String(text).split(/(\*\*[^*]+\*\*|\*[^*\n]+\*|`[^`\n]+`)/g);
  for (const token of tokens) {
    if (!token) continue;
    let node;
    if (token.length > 4 && token.startsWith('**') && token.endsWith('**')) {
      node = el('strong', '', token.slice(2, -2));
    } else if (token.length > 2 && token.startsWith('`') && token.endsWith('`')) {
      node = el('code', '', token.slice(1, -1));
    } else if (token.length > 2 && token.startsWith('*') && token.endsWith('*')) {
      node = el('em', '', token.slice(1, -1));
    } else {
      node = document.createTextNode(token);
    }
    parent.append(node);
  }
}

function renderRichText(text) {
  const root = el('div', 'rich-text');
  const lines = String(text ?? '').split(/\r?\n/);
  let listTag = null;
  let list = null;

  const closeList = () => {
    list = null;
    listTag = null;
  };
  const startList = (tag) => {
    if (listTag !== tag) {
      closeList();
      list = el(tag);
      listTag = tag;
      root.append(list);
    }
  };

  for (const raw of lines) {
    const line = raw.trim();
    if (!line) {
      closeList();
      continue;
    }

    const heading = line.match(/^(#{1,3})\s+(.*)$/);
    if (heading) {
      closeList();
      const h = el('h' + heading[1].length);
      appendInline(h, heading[2]);
      root.append(h);
      continue;
    }

    const quote = line.match(/^>\s?(.*)$/);
    if (quote) {
      closeList();
      const q = el('blockquote');
      appendInline(q, quote[1]);
      root.append(q);
      continue;
    }

    const bullet = line.match(/^([-*+])\s+(.*)$/);
    if (bullet) {
      startList('ul');
      const li = el('li');
      appendInline(li, bullet[2]);
      list.append(li);
      continue;
    }

    const ordered = line.match(/^\d+[.)]\s+(.*)$/);
    if (ordered) {
      startList('ol');
      const li = el('li');
      appendInline(li, ordered[1]);
      list.append(li);
      continue;
    }

    closeList();
    const p = el('p');
    appendInline(p, line);
    root.append(p);
  }

  if (!root.childElementCount) root.textContent = lines.join(' ').trim();
  return root;
}

/* ============================================================
   LOADING PIPELINE
   ============================================================ */
const LOADING_STAGES = [
  { title: 'Sending question to the models', copy: 'The exact same prompt is delivered to every configured provider.' },
  { title: 'Collecting independent answers', copy: 'Each model responds without seeing the other answers.' },
  { title: 'Extracting factual claims', copy: 'Discrete claims are identified so each one can be checked.' },
  { title: 'Searching for web evidence', copy: 'Targeted queries retrieve sources for every claim.' },
  { title: 'Verifying each claim', copy: 'Evidence is classified as supporting or contradicting.' },
  { title: 'Computing reliability and ranking', copy: 'Scores are calculated and the models are ranked.' },
];

function setLoading(active) {
  $('compare').disabled = active;
  $('clear-question').disabled = active;
  $('question').disabled = active;
  $('loading').classList.toggle('hidden', !active);
  $('loading').setAttribute('aria-busy', String(active));

  const steps = [...$('loading-steps').querySelectorAll('li')];

  const renderStage = (index, doneCount) => {
    steps.forEach((step, i) => {
      step.classList.remove('active', 'done', 'failed');
      if (i < doneCount) step.classList.add('done');
      else if (i === index) step.classList.add('active');
    });
  };

  if (!active) {
    clearInterval(state.loadingTimer);
    state.loadingTimer = null;
    return;
  }

  state.stageIndex = 0;
  const update = () => {
    $('loading-title').textContent = LOADING_STAGES[state.stageIndex].title;
    $('loading-copy').textContent = LOADING_STAGES[state.stageIndex].copy;
    renderStage(state.stageIndex, state.stageIndex);
    state.stageIndex = Math.min(state.stageIndex + 1, LOADING_STAGES.length - 1);
  };
  update();
  state.loadingTimer = setInterval(update, 2100);
}

function finishLoading(ok) {
  setLoading(false);
  const steps = [...$('loading-steps').querySelectorAll('li')];
  steps.forEach((step) => {
    step.classList.remove('active', 'failed');
    step.classList.toggle('done', ok);
    step.classList.toggle('failed', !ok);
  });
}

/* ============================================================
   RECOMMENDED ANSWER
   ============================================================ */
function scoreRing(pValue) {
  const ring = el('div', 'score-ring');
  const clamped = Math.max(0, Math.min(100, Math.round(number(pValue))));
  ring.style.setProperty('--p', String(clamped));
  const inner = el('div');
  inner.append(el('strong', '', scorePercent(clamped)), el('span', '', 'reliability score'));
  ring.append(inner);
  return ring;
}

function renderRecommendation(best) {
  const root = $('recommendation');
  root.replaceChildren();

  if (!best) {
    root.classList.add('no-recommendation');
    root.append(
      el('p', 'eyebrow', 'NO RECOMMENDATION YET'),
      el('h2', '', 'No model answer could be verified.'),
      el('p', '', 'Every configured provider was unavailable. Provider status is shown below — this is a temporary operational condition, not a factual evaluation.'),
    );
    return;
  }

  root.classList.remove('no-recommendation');

  const intro = el('div', 'recommendation-intro');
  intro.append(
    el('p', 'eyebrow', 'RECOMMENDED ANSWER'),
    el('h2', '', best.model),
    el('p', 'recommendation-meta', `${credibilityLabel(best)} · ${best.true_claims || 0} verified claims · ${best.source_count || 0} sources analyzed`),
  );

  const scoreBox = el('div', 'recommendation-score');
  scoreBox.append(scoreRing(best.overall_score), el('span', '', credibilityLabel(best)));

  const answer = el('div', 'recommended-answer');
  answer.append(el('p', 'answer-label', 'GENERATED ANSWER'));
  answer.append(renderRichText(best.answer || 'No generated answer was returned.'));

  const metrics = el('div', 'recommendation-metrics');
  metrics.append(
    metric('Evidence coverage', coveragePercent(best.evidence_coverage)),
    metric('Verified', best.true_claims || 0, 'positive'),
    metric('False', best.false_claims || 0, 'negative'),
    metric('Uncertain', best.uncertain_claims || 0, 'caution'),
    metric('Sources', best.source_count || 0),
  );

  const foot = el('div', 'recommendation-foot');
  foot.append(el('p', 'scoring-note', best.scoring_explanation || ''));

  root.append(intro, scoreBox, answer, metrics, foot);
}

/* ============================================================
   MODEL OVERVIEW CARDS
   ============================================================ */
function overviewCard(model) {
  const card = el('article', `overview-card ${available(model) ? '' : 'unavailable'}`);
  if (available(model) && model.isBest) card.classList.add('best');

  const head = el('div', 'overview-head');
  head.append(el('h3', '', model.model || 'Unknown model'));
  if (available(model)) {
    head.append(el('span', 'rank-tag', model.rank ? `Rank #${model.rank}` : 'Verified'));
  }
  card.append(head);

  if (!available(model)) {
    const badge = el('span', 'unavailable-badge');
    badge.append(el('span', '', '◎'), document.createTextNode('UNAVAILABLE'));
    card.append(
      badge,
      el('strong', 'unavailable-title', 'Not available'),
      el('p', 'provider-status', `Provider status: ${providerMessage(model)}.`),
      el('p', 'provider-status', 'Not included in ranking.'),
    );
    return card;
  }

  const main = el('div', 'overview-score');
  main.append(el('strong', '', scorePercent(model.overall_score)), el('span', '', credibilityLabel(model)));
  card.append(main);

  const stats = el('div', 'mini-stat-grid');
  stats.append(
    metric('Verified', model.true_claims || 0, 'positive'),
    metric('False', model.false_claims || 0, 'negative'),
    metric('Uncertain', model.uncertain_claims || 0, 'caution'),
    metric('Coverage', coveragePercent(model.evidence_coverage)),
  );
  card.append(stats);
  card.append(el('p', 'source-note', `${model.source_count || 0} evidence sources analyzed`));

  if (model.verification_status === 'PROVIDER_BLOCKED') {
    card.append(el('p', 'claim-note warning', 'Answer generated, but web evidence retrieval was blocked. Claims remain UNCERTAIN — not false.'));
  }

  return card;
}

function renderOverview(models) {
  const root = $('model-overview');
  root.replaceChildren();
  (models || []).forEach((model) => root.append(overviewCard(model)));
  if (!models || !models.length) root.append(el('p', 'rank-empty', 'No model data was returned.'));
}

/* ============================================================
   RANKING
   ============================================================ */
const MEDAL_CLASS = ['gold', 'silver', 'bronze'];

function renderReliability(models) {
  const root = $('ranking-list');
  root.replaceChildren();

  const all = models || [];
  const ranked = all
    .filter(available)
    .sort((a, b) => number(a.rank, 99999) - number(b.rank, 99999));
  const unavailable = all.filter((m) => !available(m));

  if (!ranked.length) {
    root.append(el('p', 'rank-empty', 'No provider produced a verified answer for this comparison.'));
  }

  ranked.forEach((model, index) => {
    const row = el('div', 'ranking-row');
    const medal = el('span', `medal ${MEDAL_CLASS[index] || ''}`.trim(), String(index + 1).padStart(2, '0'));
    const name = el('div', 'ranking-name');
    name.append(el('strong', '', model.model || 'Unknown model'));

    const bar = el('div', 'score-bar');
    const fill = el('i');
    bar.append(fill);

    row.append(medal, name, bar, el('strong', 'ranking-score', scorePercent(model.overall_score)));
    row.append(
      el('small', 'ranking-detail', `Accuracy ${scorePercent(model.accuracy_score)} · Evidence ${scorePercent(model.evidence_score)} · Confidence ${scorePercent(model.confidence_score)}`),
    );
    root.append(row);

    requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        fill.style.width = `${Math.max(0, Math.min(100, number(model.overall_score)))}%`;
      });
    });
  });

  if (unavailable.length) {
    const block = el('div', 'unavailable-list');
    block.append(el('p', 'eyebrow', 'UNAVAILABLE PROVIDERS'));
    const ul = el('ul');
    unavailable.forEach((model) => {
      const li = el('li');
      li.append(el('strong', '', `${model.model || 'Model'}: `), document.createTextNode(providerMessage(model)));
      ul.append(li);
    });
    block.append(ul);
    root.append(block);
  }
}

/* ============================================================
   VERIFICATION SUMMARY
   ============================================================ */
function summaryCard(value, label, tone = '') {
  const card = el('div', `summary-card ${tone}`.trim());
  card.append(el('span', 'summary-value', String(value)), el('span', 'summary-label', label));
  return card;
}

function renderVerificationSummary(models) {
  const root = $('verification-summary');
  root.replaceChildren();

  const ranked = (models || []).filter(available);
  const verified = ranked.reduce((sum, m) => sum + number(m.true_claims), 0);
  const falseClaims = ranked.reduce((sum, m) => sum + number(m.false_claims), 0);
  const uncertain = ranked.reduce((sum, m) => sum + number(m.uncertain_claims), 0);
  const sources = ranked.reduce((sum, m) => sum + number(m.source_count), 0);
  const totalClaims = ranked.reduce((sum, m) => sum + number(m.total_claims), 0);
  const avgCoverage = ranked.length
    ? ranked.reduce((sum, m) => sum + number(m.evidence_coverage), 0) / ranked.length
    : 0;
  const avgScore = ranked.length
    ? ranked.reduce((sum, m) => sum + number(m.overall_score), 0) / ranked.length
    : 0;

  root.append(
    summaryCard(verified, 'Verified claims', 'positive'),
    summaryCard(falseClaims, 'False claims', 'negative'),
    summaryCard(uncertain, 'Uncertain claims', 'caution'),
    summaryCard(coveragePercent(avgCoverage), 'Avg. evidence coverage'),
    summaryCard(sources, 'Sources analyzed'),
    summaryCard(scorePercent(avgScore), 'Overall credibility'),
  );

  const note = el('p', 'summary-note', `Across ${ranked.length} verified model answer${ranked.length === 1 ? '' : 's'} · ${totalClaims} total claims evaluated.`);
  root.append(note);
}

/* ============================================================
   ANSWER PANELS
   ============================================================ */
function answerPanel(model) {
  const details = document.createElement('details');
  details.className = 'answer-panel';

  const summary = el('summary');
  const title = el('div', 'answer-panel-title');
  title.append(
    el('strong', '', model.model || 'Unknown model'),
    el('span', '', available(model)
      ? `${scorePercent(model.overall_score)} reliability · ${model.true_claims || 0} verified claims · ${model.source_count || 0} sources`
      : `${model.model || 'Model'} was not available (${providerMessage(model)})`),
  );
  summary.append(title, el('span', 'view-label', available(model) ? 'View answer' : 'Provider status'));

  const body = el('div', 'answer-panel-body');
  if (!available(model)) {
    body.append(el('p', 'muted', 'This provider did not generate an answer and was not included in the ranking.'));
  } else {
    body.append(renderRichText(model.answer || 'No generated answer was returned.'));
    const grid = el('div', 'inline-metrics');
    grid.append(
      metric('Claims', model.total_claims || 0),
      metric('Verified', model.true_claims || 0, 'positive'),
      metric('False', model.false_claims || 0, 'negative'),
      metric('Uncertain', model.uncertain_claims || 0, 'caution'),
      metric('Sources', model.source_count || 0),
      metric('Coverage', coveragePercent(model.evidence_coverage)),
    );
    body.append(grid);
  }

  details.append(summary, body);
  return details;
}

function renderAnswers() {
  const needle = $('model-search').value.trim().toLowerCase();
  const root = $('answer-panels');
  root.replaceChildren();

  const matches = (state.data?.models || []).filter((m) =>
    `${m.model || ''} ${m.answer || ''}`.toLowerCase().includes(needle),
  );
  matches.forEach((m) => root.append(answerPanel(m)));
  if (!root.childElementCount) root.append(el('p', 'muted', 'No model answers match that search.'));
}

/* ============================================================
   SOURCE CARDS
   ============================================================ */
function sourceCard(source) {
  const card = el('article', 'source-card');

  const top = el('div', 'source-top');
  const info = el('div');
  info.append(
    el('span', 'source-domain', source.source || source.source_quality_reason || 'Unknown domain'),
    el('h5', '', source.title || 'Untitled source'),
  );
  top.append(info);
  if (source.url) {
    const link = el('a', 'source-link', 'Open source ↗');
    link.href = source.url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    top.append(link);
  }

  const tags = el('div', 'source-tags');
  const label = String(source.evidence_label || 'CONTEXT').toUpperCase();
  tags.append(el('span', `tag ${verdictOrLabelClass(label)}`, evidenceLabel(label)));
  const tier = String(source.source_quality_tier || 'UNKNOWN').toLowerCase();
  tags.append(el('span', `tag quality-${tier}`, tier.replace('_', ' ').toUpperCase()));

  card.append(top, tags);
  const excerpt = source.evidence_basis || source.snippet || source.text || '';
  if (excerpt) card.append(el('p', 'source-snippet', excerpt));

  return card;
}

function verdictOrLabelClass(label) {
  const map = { SUPPORTS: 'supports', CONTRADICTS: 'contradicts', CONTEXT: 'context' };
  return map[label] || '';
}

/* ============================================================
   CLAIMS
   ============================================================ */
function claimCard(claim, model) {
  const details = document.createElement('details');
  details.className = `claim-card ${verdictClass(claim.verdict)}`;

  const summary = el('summary');
  const left = el('div', 'claim-summary-main');
  left.append(
    el('span', `verdict-badge ${verdictClass(claim.verdict)}`, verdictLabel(claim.verdict)),
    el('p', '', claim.claim || 'Untitled claim'),
  );
  const right = el('div', 'claim-summary-side');
  right.append(el('small', '', model.model || 'Model'), el('strong', '', `${percent(number(claim.confidence, 0) * 100)}% confidence`));
  summary.append(left, right);

  const body = el('div', 'claim-body');

  const facts = el('div', 'claim-facts');
  facts.append(
    metric('Verdict', verdictLabel(claim.verdict)),
    metric('Confidence', `${percent(number(claim.confidence, 0) * 100)}%`),
    metric('Support', (claim.supporting_sources || []).length, 'positive'),
    metric('Contradict', (claim.contradicting_sources || []).length, 'negative'),
    metric('Evidence', (claim.evidence || []).length),
  );
  body.append(facts);

  const blocked =
    claim.retrieval_status === 'PROVIDER_BLOCKED' ||
    (claim.retrieval_telemetry && (claim.retrieval_telemetry.providers_failed || []).includes('tavily'));

  if (claim.verdict === 'UNCERTAIN' && !blocked) {
    body.append(el('p', 'claim-note', 'Insufficient reliable evidence was found to confidently verify this claim. UNCERTAIN is not FALSE.'));
  }
  if (claim.verdict === 'UNCERTAIN' && blocked) {
    body.append(el('p', 'claim-note warning', 'Web evidence retrieval was blocked for this claim. The verdict is not a factual judgment.'));
  }
  if (claim.verdict === 'FALSE') {
    body.append(el('p', 'claim-note', 'Evidence contradicts this claim. It is reported as false against the retrieved sources.'));
  }

  [['Supporting evidence', claim.supporting_sources], ['Contradicting evidence', claim.contradicting_sources]]
    .forEach(([title, sources]) => {
      if (!Array.isArray(sources) || !sources.length) return;
      const section = el('section', 'evidence-group');
      section.append(el('h4', '', title));
      sources.forEach((source) => section.append(sourceCard(source)));
      body.append(section);
    });

  if (!(claim.supporting_sources || []).length && !(claim.contradicting_sources || []).length && Array.isArray(claim.evidence) && claim.evidence.length) {
    const section = el('section', 'evidence-group');
    section.append(el('h4', '', 'Retrieved context'));
    claim.evidence.forEach((source) => section.append(sourceCard(source)));
    body.append(section);
  }

  details.append(summary, body);
  return details;
}

function renderClaimFilters(models) {
  const root = $('claim-filters');
  root.replaceChildren();

  const options = [['all', 'All claims']];
  (models || [])
    .filter(available)
    .forEach((m) => options.push([m.model_key || m.model, m.model]));

  if (options.length === 1) {
    root.classList.add('hidden');
    return;
  }
  root.classList.remove('hidden');

  options.forEach(([key, label]) => {
    const button = el('button', state.filter === key ? 'selected' : '', label);
    button.type = 'button';
    button.setAttribute('aria-pressed', String(state.filter === key));
    button.addEventListener('click', () => {
      state.filter = key;
      renderClaimFilters(models);
      renderClaims();
    });
    root.append(button);
  });
}

function renderClaims() {
  const root = $('claims-output');
  root.replaceChildren();

  const models = (state.data?.models || [])
    .filter(available)
    .filter((m) => state.filter === 'all' || (m.model_key || m.model) === state.filter);

  let count = 0;
  models.forEach((m) => {
    const claims = m.claims || [];
    if (!claims.length) return;
    const group = el('section', 'model-claim-group');
    const h = el('h3');
    h.append(document.createTextNode(`${m.model} · `), el('span', '', scorePercent(m.overall_score)), document.createTextNode(' reliability'));
    group.append(h);
    claims.forEach((claim) => {
      group.append(claimCard(claim, m));
      count += 1;
    });
    root.append(group);
  });
  if (!count) root.append(el('p', 'muted', 'No factual claims were available for this selection.'));
}

/* ============================================================
   AGGREGATED EVIDENCE SOURCES
   ============================================================ */
function renderSources(models) {
  const root = $('sources-output');
  root.replaceChildren();

  // The same URL can legitimately carry a different per-claim label (it may
  // support one claim and only be context/irrelevant for another). The
  // aggregated view must not display whichever claim happened to be listed
  // first, so we keep the most informative label per unique source:
  // SUPPORTS > CONTEXT > (anything else).
  const byKey = new Map();
  const rank = (label) => (label === 'SUPPORTS' ? 2 : label === 'CONTEXT' ? 1 : 0);

  (models || [])
    .filter(available)
    .forEach((m) => {
      (m.claims || []).forEach((claim) => {
        (claim.evidence || []).forEach((source) => {
          const key = source.url || `${source.title}|${source.source}`;
          if (!key) return;
          const label = String(source.evidence_label || 'CONTEXT').toUpperCase();
          const existing = byKey.get(key);
          if (!existing || rank(label) > rank(existing.label)) {
            byKey.set(key, { source, label });
          }
        });
      });
    });

  let count = 0;
  byKey.forEach(({ source }) => {
    root.append(sourceCard(source));
    count += 1;
  });

  if (!count) root.append(el('p', 'muted', 'No web evidence was retrieved for the available answers.'));
}

/* ============================================================
   RESULTS RENDERING
   ============================================================ */
function getBest(data) {
  return (
    data.best_result ||
    (data.models || []).find((m) => m.model_key === data.best_model_key) ||
    (data.models || []).find((m) => m.model === data.best_model) ||
    null
  );
}

function renderResults(data) {
  state.data = data;
  state.filter = 'all';

  const models = Array.isArray(data.models) ? data.models : [];
  const best = getBest(data);

  models.forEach((m) => {
    m.isBest = !!best && m.model_key === best.model_key && m.model === best.model;
  });

  $('question-output').textContent = data.question ? `“${data.question}”` : '';
  $('question-output').setAttribute('role', 'heading');
  $('question-output').setAttribute('aria-level', '3');

  renderRecommendation(best);
  renderOverview(models);
  renderReliability(models);
  renderVerificationSummary(models);
  renderAnswers();
  renderClaimFilters(models);
  renderClaims();
  renderSources(models);

  $('empty-state').classList.add('hidden');
  $('error-state').classList.add('hidden');
  $('results').classList.remove('hidden');
  $('loading').classList.add('hidden');
  finishLoading(true);

  $('results').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

/* ============================================================
   ERROR STATES
   ============================================================ */
function showError(title, message) {
  finishLoading(false);
  $('error-title').textContent = title;
  $('error-text').textContent = message;
  $('error-state').classList.remove('hidden');
  $('error-state').scrollIntoView({ behavior: 'smooth', block: 'center' });
}

const humanError = {
  422: 'Please enter a valid question and try again.',
  404: 'The comparison service could not be found. Check that the backend is running on the correct port.',
};

function describeFailure(error, status) {
  if (error instanceof TypeError) {
    return {
      title: 'Backend unavailable',
      message: 'Could not reach the verification server. Please confirm the backend is running (uvicorn backend.main:app) and try again.',
    };
  }
  if (humanError[status]) {
    return { title: 'Unable to complete comparison', message: humanError[status] };
  }
  if (status >= 500) {
    return {
      title: 'Verification service failed',
      message: 'The backend could not complete the comparison. This can happen when all providers are unavailable. Please try again shortly.',
    };
  }
  return { title: 'Request failed', message: error?.message || 'The comparison request did not complete. Please try again.' };
}

/* ============================================================
   SUBMIT FLOW
   ============================================================ */
function updateCounter() {
  $('char-count').textContent = `${$('question').value.length.toLocaleString()} / ${MAX_QUESTION_CHARS.toLocaleString()}`;
}

async function compareAnswers() {
  const question = $('question').value.trim();
  $('error-state').classList.add('hidden');
  $('input-message').textContent = '';

  if (!question) {
    $('input-message').textContent = 'Enter one question to compare across AI models.';
    $('question').focus();
    return;
  }

  setLoading(true);

  try {
    const response = await fetch(`${API_BASE}/compare`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question }),
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      const failure = describeFailure(new Error('Request failed'), response.status);
      throw failure;
    }
    if (!Array.isArray(data.models)) {
      throw {
        title: 'Unexpected response',
        message: 'The comparison service returned an unexpected response shape. Please try again.',
      };
    }

    renderResults(data);
  } catch (error) {
    if (error?.title) showError(error.title, error.message);
    else showError('Unable to compare answers', error?.message || 'Please try again.');
  }
}

/* ============================================================
   THEME
   ============================================================ */
function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  localStorage.setItem('avr-theme', theme);
  $('theme-toggle').setAttribute('aria-label', theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme');
}

/* ============================================================
   EVENTS
   ============================================================ */
$('question').addEventListener('input', updateCounter);
$('question').addEventListener('keydown', (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') compareAnswers();
});
$('compare').addEventListener('click', compareAnswers);
$('clear-question').addEventListener('click', () => {
  $('question').value = '';
  updateCounter();
  $('input-message').textContent = '';
  $('question').focus();
});
$('retry').addEventListener('click', compareAnswers);
$('new-comparison').addEventListener('click', () => {
  window.scrollTo({ top: 0, behavior: 'smooth' });
  $('question').focus();
});
$('copy-recommendation').addEventListener('click', async () => {
  if (!state.data?.best_answer) {
    toast('No recommended answer is available to copy.');
    return;
  }
  try {
    await navigator.clipboard.writeText(state.data.best_answer);
    toast('Recommended answer copied.');
  } catch {
    toast('Copy is unavailable in this browser.');
  }
});
$('model-search').addEventListener('input', renderAnswers);
$('theme-toggle').addEventListener('click', () => {
  applyTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark');
});
document.querySelectorAll('[data-question]').forEach((button) => {
  button.addEventListener('click', () => {
    $('question').value = button.dataset.question || '';
    updateCounter();
    $('input-message').textContent = '';
    $('question').focus();
  });
});

applyTheme(localStorage.getItem('avr-theme') || 'dark');
updateCounter();
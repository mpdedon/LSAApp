"""
Generate all three create-wizard templates cleanly (no encoding issues).
Run from project root: python scripts/gen_wizards.py
"""
import os

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

BREAD_NAV = """
  <!-- Breadcrumb -->
  <nav aria-label="breadcrumb" class="mb-3">
    <ol class="breadcrumb small">
      <li class="breadcrumb-item"><a href="{% url 'teacher_dashboard' %}">Dashboard</a></li>
      {extra}
      <li class="breadcrumb-item active">{page}</li>
    </ol>
  </nav>
"""

STEP_INDICATOR = """
  <!-- Step indicator -->
  <div class="card shadow-sm mb-4 border-0">
    <div class="card-body py-3 px-4">
      <div class="d-flex justify-content-between align-items-center mb-2">
        <span class="text-muted small fw-semibold">STEP <span id="step-label">1</span> OF 3</span>
        <span id="step-title-label" class="fw-bold">{label1}</span>
      </div>
      <div class="progress mb-3" style="height:4px">
        <div id="wizard-progress" class="progress-bar bg-{color}" style="width:33%;transition:width .4s"></div>
      </div>
      <div class="d-flex gap-2">
        <button type="button" class="btn btn-sm step-pill active-pill" id="pill-1" data-step="1">
          <span class="step-num">1</span> Details
        </button>
        <span class="text-muted align-self-center">&rsaquo;</span>
        <button type="button" class="btn btn-sm step-pill inactive-pill" id="pill-2" data-step="2">
          <span class="step-num">2</span> Questions
        </button>
        <span class="text-muted align-self-center">&rsaquo;</span>
        <button type="button" class="btn btn-sm step-pill inactive-pill" id="pill-3" data-step="3">
          <span class="step-num">3</span> Review
        </button>
      </div>
    </div>
  </div>
"""

STYLES = """
<style>
.step-pill { border-radius:20px; font-size:.8rem; font-weight:600; padding:.3rem .9rem; border:2px solid transparent; transition:all .3s; }
.active-pill { background:#0d6efd1a; border-color:#0d6efd; color:#0d6efd; }
.done-pill { background:#19875420; border-color:#198754; color:#198754; }
.inactive-pill { background:#f8f9fa; border-color:#dee2e6; color:#6c757d; }
.chip-tag { display:inline-flex; align-items:center; gap:.3rem; padding:.25rem .6rem; border-radius:20px; font-size:.8rem; }
.q-card { border-left:3px solid #dee2e6; transition:border-color .2s; }
.q-card:hover { border-left-color:#0d6efd; }
</style>
"""


def make_question_card_js(opts_name, ans_name, has_points=True):
    """Return a JS template-literal string that creates a question card div.
    opts_name: POST field name prefix for options  (e.g. 'question_options_' or 'options_')
    ans_name:  POST field name prefix for answer   (e.g. 'question_correct_answer_' or 'correct_answer_')
    has_points: whether to include a points field
    """
    pts_choice = ""
    pts_essay  = ""
    if has_points:
        pts_choice = """
        <div class="mt-2">
          <label class="form-label form-label-sm text-muted">Points (blank = 1)</label>
          <input type="number" name="question_points_${n}" class="form-control form-control-sm" min="1" placeholder="1" style="max-width:90px">
        </div>"""
        pts_essay = """
          <div class="mt-2">
            <label class="form-label form-label-sm fw-semibold">Points <span class="text-danger">*</span></label>
            <input type="number" name="question_points_${n}" class="form-control form-control-sm" min="1" placeholder="5" style="max-width:90px">
          </div>"""

    return r"""  function createCard(n) {
    return `
    <div class="card mb-3 q-card" id="qcard-${n}">
      <div class="card-body p-3">
        <div class="d-flex justify-content-between align-items-center mb-2">
          <span class="fw-semibold small text-secondary">Question ${n}</span>
          <button type="button" class="btn btn-sm btn-outline-danger remove-q" data-qid="${n}">
            <i class="fas fa-trash-alt"></i>
          </button>
        </div>
        <div class="row g-2 mb-2">
          <div class="col-md-4">
            <label class="form-label form-label-sm fw-semibold">Type</label>
            <select name="question_type_${n}" class="form-select form-select-sm q-type-sel" data-qid="${n}">
              <option value="SCQ" selected>Single Choice</option>
              <option value="MCQ">Multiple Choice</option>
              <option value="ES">Essay</option>
            </select>
          </div>
          <div class="col-md-8">
            <label class="form-label form-label-sm fw-semibold">Question Text <span class="text-danger">*</span></label>
            <textarea name="question_text_${n}" class="form-control form-control-sm q-text" rows="2" required></textarea>
          </div>
        </div>
        <!-- SCQ/MCQ options -->
        <div class="q-choice-wrap" id="qchoice-${n}">
          <label class="form-label form-label-sm fw-semibold">
            Options <span class="text-muted fw-normal">(press Enter or comma to add)</span>
          </label>
          <input type="text" class="form-control form-control-sm mb-1" id="qopts-txt-${n}" placeholder="e.g. Paris">
          <div id="qchips-${n}" class="mb-2"></div>
          <input type="hidden" name="__OPTS__${n}" id="qopts-hid-${n}" value="">
          <!-- ONE answer hidden field: synced by both SCQ select and MCQ checkboxes -->
          <input type="hidden" name="__ANS__${n}" id="qans-hid-${n}" value="">
          <div class="row g-2 mt-1">
            <div class="col-md-6" id="qscq-wrap-${n}">
              <label class="form-label form-label-sm fw-semibold">Correct Answer</label>
              <select id="qscq-sel-${n}" class="form-select form-select-sm">
                <option value="">-- add options first --</option>
              </select>
            </div>
            <div class="col-md-6 d-none" id="qmcq-wrap-${n}">
              <label class="form-label form-label-sm fw-semibold">Correct Answers (tick all)</label>
              <div id="qcb-wrap-${n}" class="border rounded p-2" style="max-height:120px;overflow-y:auto">
                <span class="text-muted small">Add options first</span>
              </div>
            </div>
          </div>
          __PTS_CHOICE__
        </div>
        <!-- Essay -->
        <div class="q-essay-wrap d-none" id="qessay-${n}">
          <input type="hidden" name="__OPTS__${n}" value="">
          <input type="hidden" name="__ANS__${n}" value="">
          __PTS_ESSAY__
          <p class="text-muted small mt-2 mb-0">Students will write a free-form answer.</p>
        </div>
      </div>
    </div>`;
  }
""".replace("__OPTS__", opts_name).replace("__ANS__", ans_name)\
   .replace("__PTS_CHOICE__", pts_choice).replace("__PTS_ESSAY__", pts_essay)


def make_js(color, label1, label2, label3, opts_name, ans_name, has_points=True):
    qcard = make_question_card_js(opts_name, ans_name, has_points)
    ans_hidden_var = "qscq-hid" if True else "qmcq-hid"
    return r"""<script>
document.addEventListener('DOMContentLoaded', function () {
  var currentStep = 1;
  var questionCount = 0;

  var steps       = document.querySelectorAll('.wizard-step');
  var stepPills   = document.querySelectorAll('.step-pill');
  var progressBar = document.getElementById('wizard-progress');
  var stepLabel   = document.getElementById('step-label');
  var stepTitleEl = document.getElementById('step-title-label');
  var qBadge      = document.getElementById('q-count-badge');

  var TITLES = ['__L1__', '__L2__', '__L3__'];
  var PCTS   = ['33%', '66%', '100%'];

  function goToStep(n) {
    steps.forEach(function (el, i) { el.classList.toggle('d-none', i + 1 !== n); });
    stepPills.forEach(function (p, i) {
      p.classList.remove('active-pill', 'done-pill', 'inactive-pill');
      if (i + 1 < n)      p.classList.add('done-pill');
      else if (i + 1 === n) p.classList.add('active-pill');
      else                 p.classList.add('inactive-pill');
    });
    progressBar.style.width = PCTS[n - 1];
    stepLabel.textContent = n;
    stepTitleEl.textContent = TITLES[n - 1];
    currentStep = n;
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  // Breadcrumb pill navigation (back only)
  stepPills.forEach(function (p) {
    p.addEventListener('click', function () {
      var t = parseInt(p.dataset.step);
      if (t < currentStep) goToStep(t);
    });
  });

  // Step 1 -> 2: client-side required validation
  document.getElementById('next-1').addEventListener('click', function () {
    var reqIds = ['id_title', 'id_term', 'id_class_assigned', 'id_subject', 'id_due_date'];
    var ok = true;
    reqIds.forEach(function (id) {
      var el = document.getElementById(id);
      if (!el) return;
      if (!el.value.trim()) { el.classList.add('is-invalid'); ok = false; }
      else el.classList.remove('is-invalid');
    });
    if (ok) goToStep(2);
  });

  document.getElementById('back-2').addEventListener('click', function () { goToStep(1); });
  document.getElementById('next-2').addEventListener('click', function () { buildReview(); goToStep(3); });
  document.getElementById('back-3').addEventListener('click', function () { goToStep(2); });

  // ---------- Question card ----------
  __QCARD__

  function toggleType(qid) {
    var sel = document.querySelector('.q-type-sel[data-qid="' + qid + '"]');
    if (!sel) return;
    var t = sel.value;
    var ch = document.getElementById('qchoice-' + qid);
    var es = document.getElementById('qessay-'  + qid);
    if (t === 'ES') { ch.classList.add('d-none'); es.classList.remove('d-none'); }
    else            { ch.classList.remove('d-none'); es.classList.add('d-none'); }

    var scqWrap = document.getElementById('qscq-wrap-' + qid);
    var mcqWrap = document.getElementById('qmcq-wrap-' + qid);
    var ansHid  = document.getElementById('qans-hid-'  + qid);
    if (scqWrap && mcqWrap) {
      if (t === 'MCQ') {
        scqWrap.classList.add('d-none');
        mcqWrap.classList.remove('d-none');
        // Clear answer so MCQ checkboxes start fresh
        if (ansHid) ansHid.value = '';
        syncMCQ(qid);
      } else {
        scqWrap.classList.remove('d-none');
        mcqWrap.classList.add('d-none');
        // Sync answer from the SCQ select
        var scqSel = document.getElementById('qscq-sel-' + qid);
        if (ansHid && scqSel) ansHid.value = scqSel.value;
      }
    }
  }

  function buildChipUI(qid, initOpts) {
    var opts = initOpts ? initOpts.slice() : [];
    var tin  = document.getElementById('qopts-txt-' + qid);
    var hid  = document.getElementById('qopts-hid-' + qid);
    var wrap = document.getElementById('qchips-'    + qid);

    function render() {
      wrap.innerHTML = opts.map(function (o, i) {
        return '<span class="chip-tag bg-__COLOR__ text-white me-1 mb-1">' + o +
               '<button type="button" class="btn-close btn-close-white ms-1" style="font-size:.5rem" data-idx="' + i + '"></button></span>';
      }).join('');
      hid.value = opts.join(',');
      syncDropdowns(qid, opts);
    }

    function addOpt(v) {
      v = v.trim();
      if (v && !opts.includes(v)) { opts.push(v); render(); }
    }

    tin.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); addOpt(tin.value); tin.value = ''; }
    });
    tin.addEventListener('blur', function () {
      if (tin.value.trim()) { addOpt(tin.value); tin.value = ''; }
    });
    wrap.addEventListener('click', function (e) {
      var b = e.target.closest('[data-idx]');
      if (b) { opts.splice(parseInt(b.dataset.idx), 1); render(); }
    });
    render();
    return opts;
  }

  function syncDropdowns(qid, opts) {
    var ansHid = document.getElementById('qans-hid-' + qid);
    // SCQ select
    var scqSel = document.getElementById('qscq-sel-' + qid);
    if (scqSel) {
      var prev = scqSel.value;
      scqSel.innerHTML = opts.length
        ? opts.map(function (o) { return '<option value="' + o + '"' + (o === prev ? ' selected' : '') + '>' + o + '</option>'; }).join('')
        : '<option value="">-- add options first --</option>';
      // Write current SCQ selection to shared hidden (if SCQ mode is active)
      var scqWrap = document.getElementById('qscq-wrap-' + qid);
      if (scqWrap && !scqWrap.classList.contains('d-none')) {
        if (ansHid) ansHid.value = scqSel.value;
      }
      scqSel.addEventListener('change', function () {
        if (ansHid) ansHid.value = scqSel.value;
      });
    }
    // MCQ checkboxes
    var cbWrap = document.getElementById('qcb-wrap-' + qid);
    if (cbWrap) {
      cbWrap.innerHTML = opts.length
        ? opts.map(function (o) {
            return '<label class="d-flex align-items-center gap-2 mb-1 small">' +
                   '<input type="checkbox" class="q-mcq-cb" value="' + o + '" style="width:1rem;height:1rem"> ' + o + '</label>';
          }).join('')
        : '<span class="text-muted small">Add options first</span>';
      cbWrap.querySelectorAll('.q-mcq-cb').forEach(function (cb) {
        cb.addEventListener('change', function () { syncMCQ(qid); });
      });
    }
  }

  function syncMCQ(qid) {
    var cbWrap = document.getElementById('qcb-wrap-' + qid);
    var ansHid = document.getElementById('qans-hid-' + qid);
    if (!cbWrap || !ansHid) return;
    var checked = Array.from(cbWrap.querySelectorAll('.q-mcq-cb:checked')).map(function (c) { return c.value; });
    ansHid.value = checked.join(',');
  }

  document.getElementById('add-question-btn').addEventListener('click', function () {
    questionCount++;
    var n = questionCount;
    document.getElementById('questions-container').insertAdjacentHTML('beforeend', createCard(n));
    buildChipUI(n);
    toggleType(n);
    var sel = document.querySelector('.q-type-sel[data-qid="' + n + '"]');
    if (sel) sel.addEventListener('change', function () { toggleType(n); });
    refreshBadge();
  });

  document.getElementById('questions-container').addEventListener('click', function (e) {
    var b = e.target.closest('.remove-q');
    if (b) { var c = document.getElementById('qcard-' + b.dataset.qid); if (c) c.remove(); refreshBadge(); }
  });

  function refreshBadge() {
    var n = document.querySelectorAll('[id^="qcard-"]').length;
    qBadge.textContent = n + ' question(s)';
  }

  // ---------- Build review ----------
  function buildReview() {
    var G = function (id) { var e = document.getElementById(id); return e ? e.value : ''; };
    var T = function (id) {
      var e = document.getElementById(id);
      return (e && e.options && e.selectedIndex >= 0) ? e.options[e.selectedIndex].text : G(id);
    };
    var rows = [
      ['Title',   G('id_title')],
      ['Class',   T('id_class_assigned')],
      ['Subject', T('id_subject')],
      ['Term',    T('id_term')],
      ['Due Date', G('id_due_date').replace('T', ' ')],
      ['Duration', G('id_duration') ? G('id_duration') + ' min' : '-'],
    ];
    document.getElementById('review-details').innerHTML = rows.map(function (r) {
      return '<dt class="col-sm-4 text-muted">' + r[0] + '</dt>' +
             '<dd class="col-sm-8">' + (r[1] || '<em class="text-muted">-</em>') + '</dd>';
    }).join('');

    var cards = document.querySelectorAll('[id^="qcard-"]');
    document.getElementById('review-q-count').textContent = cards.length;
    document.getElementById('review-questions').innerHTML = !cards.length
      ? '<p class="text-muted small">No questions added.</p>'
      : Array.from(cards).map(function (card, i) {
          var qid  = card.id.replace('qcard-', '');
          var type = (card.querySelector('.q-type-sel') || {}).value || '';
          var text = (card.querySelector('.q-text')    || {}).value || '';
          var opts = (document.getElementById('qopts-hid-' + qid) || {}).value || '';
          var ans  = (document.getElementById('qans-hid-' + qid) || {}).value || '';
          var bcls = { SCQ: 'bg-info', MCQ: 'bg-warning text-dark', ES: 'bg-secondary' }[type] || 'bg-light';
          return '<div class="p-2 mb-2 border rounded">' +
            '<div class="d-flex gap-2 align-items-start">' +
            '<span class="badge ' + bcls + '" style="min-width:2.8rem;font-size:.7rem">' + type + '</span>' +
            '<span class="fw-semibold small">' + (i + 1) + '. ' + (text || '(no text)') + '</span></div>' +
            (opts ? '<div class="text-muted small mt-1">Options: ' + opts + '</div>' : '') +
            (ans  ? '<div class="text-muted small">Answer: <strong>' + ans + '</strong></div>' : '') +
            '</div>';
        }).join('');
  }

  {% if posted_questions_json %}
  try {
    var posted = JSON.parse('{{ posted_questions_json|escapejs }}');
    if (Array.isArray(posted)) {
      posted.forEach(function (pq) {
        document.getElementById('add-question-btn').click();
        var qid = pq.index;
        var typeEl = document.querySelector('.q-type-sel[data-qid="' + qid + '"]');
        var textEl = document.querySelector('textarea[name="question_text_' + qid + '"]');
        if (typeEl && pq.question_type) { typeEl.value = pq.question_type; typeEl.dispatchEvent(new Event('change')); }
        if (textEl && pq.question_text)  textEl.value  = pq.question_text;
        if (pq.options && pq.options.length) buildChipUI(qid, pq.options);
        var ansHid = document.getElementById('qans-hid-' + qid);
        if (ansHid && pq.correct_answer) ansHid.value = pq.correct_answer;
      });
      goToStep(2);
    }
  } catch (e) { console.error('Hydration failed', e); }
  {% endif %}
});
</script>
""".replace("__QCARD__", qcard).replace("__L1__", label1)\
   .replace("__L2__", label2).replace("__L3__", label3)\
   .replace("__COLOR__", color)


# ---------------------------------------------------------------------------
# Assessment wizard
# ---------------------------------------------------------------------------

ASSESS_STEP1 = """
        <div class="row g-3">
          <div class="col-12">{{ form.title|as_crispy_field }}</div>
          <div class="col-md-6">{{ form.term|as_crispy_field }}</div>
          <div class="col-md-6">{{ form.class_assigned|as_crispy_field }}</div>
          <div class="col-md-6">{{ form.subject|as_crispy_field }}</div>
          <div class="col-md-6">{{ form.due_date|as_crispy_field }}</div>
          <div class="col-md-6">{{ form.duration|as_crispy_field }}</div>
          <div class="col-md-6">{{ form.result_field_mapping|as_crispy_field }}</div>
          <div class="col-12">{{ form.short_description|as_crispy_field }}</div>
          <div class="col-12">
            <div class="form-check">
              {{ form.shuffle_questions }}
              <label class="form-check-label ms-2" for="{{ form.shuffle_questions.id_for_label }}">Shuffle questions for each student</label>
            </div>
          </div>
        </div>
"""

ASSESS_DRAFT = """
          <div class="alert alert-warning py-2 small">
            <i class="fas fa-info-circle me-1"></i>
            After saving, this assessment will be a <strong>draft</strong>.
            An admin must approve it before students can take it. You can add/edit questions from the update page.
          </div>
"""

EXAM_STEP1 = ASSESS_STEP1  # identical fields

EXAM_DRAFT = """
          <div class="alert alert-warning py-2 small">
            <i class="fas fa-info-circle me-1"></i>
            After saving, this exam will be a <strong>draft</strong>.
            An admin must approve it before students can take it. You can add/edit questions from the update page.
          </div>
"""

ASSIGN_STEP1 = """
        <div class="row g-3">
          <div class="col-12">{{ form.title|as_crispy_field }}</div>
          <div class="col-md-6">{{ form.term|as_crispy_field }}</div>
          <div class="col-md-6">{{ form.class_assigned|as_crispy_field }}</div>
          <div class="col-md-6">{{ form.subject|as_crispy_field }}</div>
          <div class="col-md-6">{{ form.due_date|as_crispy_field }}</div>
          <div class="col-md-6">{{ form.duration|as_crispy_field }}</div>
          <div class="col-md-6">{{ form.result_field_mapping|as_crispy_field }}</div>
          <div class="col-12">{{ form.description|as_crispy_field }}</div>
          <div class="col-12">
            <div class="form-check">
              {{ form.shuffle_questions }}
              <label class="form-check-label ms-2" for="{{ form.shuffle_questions.id_for_label }}">Shuffle questions for each student</label>
            </div>
          </div>
        </div>
"""


def build_wizard(title, color, label1, step1_html, extra_hidden, draft_warn,
                 submit_label, tips_html, extra_breadcrumb, opts_name, ans_name,
                 has_points=True):
    """Assemble a complete wizard template."""

    bread = BREAD_NAV.replace("{extra}", extra_breadcrumb).replace("{page}", title)
    step_ind = STEP_INDICATOR.replace("{color}", color).replace("{label1}", label1)
    js = make_js(color, label1, "Add Questions", "Review &amp; Submit",
                 opts_name, ans_name, has_points)

    return f"""{{% extends 'base.html' %}}
{{% load crispy_forms_tags %}}
{{% block title %}}{title}{{% endblock %}}
{{% block content %}}
<div class="container my-4" style="max-width:900px">
{bread}
{step_ind}

  {{% if form.errors or question_errors %}}
  <div class="alert alert-danger alert-dismissible fade show">
    <h6 class="alert-heading mb-1"><i class="fas fa-exclamation-triangle me-1"></i> Fix the errors below</h6>
    {{% for field in form %}}{{% if field.errors %}}<div><strong>{{{{ field.label }}}}:</strong> {{{{ field.errors|striptags }}}}</div>{{% endif %}}{{% endfor %}}
    {{% for err in question_errors %}}<div>{{{{ err }}}}</div>{{% endfor %}}
    <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
  </div>
  {{% endif %}}

  <form method="POST" novalidate id="wizard-form">
    {{% csrf_token %}}
    {extra_hidden}

    <!-- STEP 1: Details -->
    <div class="wizard-step" id="step-1">
      <div class="card shadow-sm border-0">
        <div class="card-header bg-{color} text-white rounded-top">
          <i class="fas fa-info-circle me-2"></i>{label1}
        </div>
        <div class="card-body p-4">
          {step1_html}
        </div>
        <div class="card-footer bg-transparent d-flex justify-content-end border-top">
          <button type="button" class="btn btn-{color}" id="next-1">
            Next: Add Questions &nbsp;<i class="fas fa-arrow-right"></i>
          </button>
        </div>
      </div>
    </div>

    <!-- STEP 2: Questions -->
    <div class="wizard-step d-none" id="step-2">
      <div class="card shadow-sm border-0">
        <div class="card-header bg-{color} text-white rounded-top d-flex justify-content-between align-items-center">
          <span><i class="fas fa-list-ol me-2"></i>Questions</span>
          <span class="badge bg-white text-{color}" id="q-count-badge">0 question(s)</span>
        </div>
        <div class="card-body p-3">
          <div id="questions-container"></div>
          <div class="text-center my-3">
            <button type="button" id="add-question-btn" class="btn btn-outline-success">
              <i class="fas fa-plus-circle me-1"></i> Add Question
            </button>
          </div>
          <div class="alert alert-light border small mb-0">
            <i class="fas fa-lightbulb text-warning me-1"></i>
            {tips_html}
          </div>
        </div>
        <div class="card-footer bg-transparent d-flex justify-content-between border-top">
          <button type="button" class="btn btn-outline-secondary" id="back-2">
            <i class="fas fa-arrow-left me-1"></i> Back
          </button>
          <button type="button" class="btn btn-{color}" id="next-2">
            Next: Review &nbsp;<i class="fas fa-arrow-right"></i>
          </button>
        </div>
      </div>
    </div>

    <!-- STEP 3: Review -->
    <div class="wizard-step d-none" id="step-3">
      <div class="card shadow-sm border-0">
        <div class="card-header bg-success text-white rounded-top">
          <i class="fas fa-check-circle me-2"></i>Review &amp; Submit
        </div>
        <div class="card-body p-4">
          <h6 class="fw-bold text-muted mb-2 text-uppercase" style="font-size:.75rem;letter-spacing:.05em">{label1}</h6>
          <dl class="row small bg-light rounded p-3 mb-4" id="review-details"></dl>
          <h6 class="fw-bold text-muted mb-2 text-uppercase" style="font-size:.75rem;letter-spacing:.05em">
            Questions (<span id="review-q-count">0</span>)
          </h6>
          <div id="review-questions" class="mb-3"></div>
          {draft_warn}
        </div>
        <div class="card-footer bg-transparent d-flex justify-content-between border-top">
          <button type="button" class="btn btn-outline-secondary" id="back-3">
            <i class="fas fa-arrow-left me-1"></i> Back
          </button>
          <button type="submit" class="btn btn-success btn-lg px-5">
            <i class="fas fa-save me-1"></i> {submit_label}
          </button>
        </div>
      </div>
    </div>

  </form>
</div>

{STYLES}
{js}
{{% endblock %}}
"""


# ---------------------------------------------------------------------------
# Generate files
# ---------------------------------------------------------------------------

TIPS_CHOICE = ("<strong>Tips:</strong> Type each option and press <kbd>Enter</kbd> or comma to add it as a chip. "
               "For MCQ, tick all correct answers. Essay questions need no options.")
TIPS_ASSIGN = TIPS_CHOICE

files = [
    {
        "path": "core/templates/assessment/create_assessment.html",
        "title": "Create Assessment",
        "color": "primary",
        "label1": "Assessment Details",
        "step1": ASSESS_STEP1,
        "extra_hidden": '<input type="hidden" name="deleted_question_ids" id="deleted_question_ids_input" value="">',
        "draft": ASSESS_DRAFT,
        "submit": "Save Assessment",
        "tips": TIPS_CHOICE,
        "extra_bread": "",
        "opts_name": "question_options_",
        "ans_name": "question_correct_answer_",
        "has_points": True,
    },
    {
        "path": "core/templates/exam/create_exam.html",
        "title": "Create Exam",
        "color": "danger",
        "label1": "Exam Details",
        "step1": ASSESS_STEP1,
        "extra_hidden": '<input type="hidden" name="deleted_question_ids" id="deleted_question_ids_input" value="">',
        "draft": EXAM_DRAFT,
        "submit": "Save Exam",
        "tips": TIPS_CHOICE,
        "extra_bread": "",
        "opts_name": "question_options_",
        "ans_name": "question_correct_answer_",
        "has_points": True,
    },
    {
        "path": "core/templates/assignment/create_assignment.html",
        "title": "Create Assignment",
        "color": "secondary",
        "label1": "Assignment Details",
        "step1": ASSIGN_STEP1,
        "extra_hidden": "",
        "draft": "",
        "submit": "Save Assignment",
        "tips": TIPS_ASSIGN,
        "extra_bread": '<li class="breadcrumb-item"><a href="{% url \'assignment_list\' %}">Assignments</a></li>',
        "opts_name": "options_",
        "ans_name": "correct_answer_",
        "has_points": False,
    },
]

for f in files:
    html = build_wizard(
        title=f["title"],
        color=f["color"],
        label1=f["label1"],
        step1_html=f["step1"],
        extra_hidden=f["extra_hidden"],
        draft_warn=f["draft"],
        submit_label=f["submit"],
        tips_html=f["tips"],
        extra_breadcrumb=f["extra_bread"],
        opts_name=f["opts_name"],
        ans_name=f["ans_name"],
        has_points=f["has_points"],
    )
    out = os.path.join(os.path.dirname(os.path.dirname(__file__)), f["path"])
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(html)
    print(f"Written: {f['path']} ({len(html.splitlines())} lines)")

print("Done.")

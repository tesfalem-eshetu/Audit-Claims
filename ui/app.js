const CSV_PATHS = {
  all: "../outputs/all_claims_audited.csv",
  likely: "../outputs/likely_overpayments.csv",
  doNotRecover: "../outputs/do_not_recover.csv",
  summary: "../outputs/summary_by_classification.csv",
};

const VIEW_CONFIG = {
  likely: {
    title: "Likely Overpayments",
    subtitle: "Claims with paid amount above expected after known exceptions.",
    dataKey: "likely",
    columns: [
      "claim_id",
      "provider_name",
      "cpt",
      "modifier",
      "dos_dt",
      "total_paid",
      "expected_paid",
      "paid_minus_expected",
      "classification",
    ],
  },
  doNotRecover: {
    title: "Do Not Recover",
    subtitle: "Claims that looked suspicious but have a documented explanation.",
    dataKey: "doNotRecover",
    columns: [
      "claim_id",
      "provider_name",
      "cpt",
      "modifier",
      "dos_dt",
      "total_paid",
      "expected_paid",
      "classification",
      "do_not_recover_reason",
    ],
  },
  needsReview: {
    title: "Needs Review",
    subtitle: "Claims with contract, eligibility, duplicate-payment, or unclear-data questions.",
    dataKey: "all",
    classifications: [
      "duplicate_payment_review",
      "member_eligibility_review",
      "provider_contract_review",
      "manual_review",
      "possible_underpayment",
    ],
    columns: [
      "claim_id",
      "provider_name",
      "member_id",
      "cpt",
      "dos_dt",
      "total_paid",
      "expected_paid",
      "paid_minus_expected",
      "classification",
    ],
  },
  all: {
    title: "All Claims",
    subtitle: "Master audit file with pricing, flags, and final classification.",
    dataKey: "all",
    columns: [
      "claim_id",
      "provider_name",
      "cpt",
      "modifier",
      "dos_dt",
      "total_paid",
      "expected_paid",
      "paid_minus_expected",
      "classification",
    ],
  },
  summary: {
    title: "Summary",
    subtitle: "Memo-facing recovery and exception totals.",
    dataKey: "summary",
    columns: [
      "classification",
      "claim_count",
      "total_paid",
      "total_expected",
      "total_paid_minus_expected",
      "likely_recoverable_amount",
    ],
  },
  guide: {
    title: "Decision Guide",
    subtitle: "High-level flow for how the audit system assigns classifications.",
    dataKey: null,
    columns: [],
  },
};

const CLASSIFICATION_HELP = {
  paid_correctly: "Paid amount matches the expected amount after pricing rules.",
  likely_overpayment: "Paid above expected and no known exception explains the difference.",
  possible_underpayment: "Paid below expected amount. Not a recovery item.",
  duplicate_payment_review: "Multiple payment rows caused total paid to exceed expected.",
  do_not_recover_carveout: "Looks high under the fee schedule, but a provider/CPT carve-out explains it.",
  do_not_recover_modifier_22: "Looks high under the base rate, but modifier 22 correctly increases payment.",
  provider_contract_review: "Provider contract status needs review; not treated as recoverable leakage.",
  member_eligibility_review: "Member eligibility needs review; confirm before recovery or adjustment.",
  manual_review: "Missing or unclear data prevents automatic classification.",
};

const REVIEW_CLASSIFICATION_ORDER = {
  duplicate_payment_review: 1,
  member_eligibility_review: 2,
  provider_contract_review: 3,
  manual_review: 4,
  possible_underpayment: 5,
};

const state = {
  activeView: "likely",
  search: "",
  classification: "",
  page: 0,
  pageSize: 250,
  datasets: {},
};

function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = "";
  let inQuotes = false;

  for (let index = 0; index < text.length; index += 1) {
    const char = text[index];
    const next = text[index + 1];

    if (char === '"') {
      if (inQuotes && next === '"') {
        field += '"';
        index += 1;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (char === "," && !inQuotes) {
      row.push(field);
      field = "";
    } else if ((char === "\n" || char === "\r") && !inQuotes) {
      if (char === "\r" && next === "\n") {
        index += 1;
      }
      row.push(field);
      if (row.some((value) => value !== "")) {
        rows.push(row);
      }
      row = [];
      field = "";
    } else {
      field += char;
    }
  }

  if (field !== "" || row.length > 0) {
    row.push(field);
    rows.push(row);
  }

  const headers = rows.shift() || [];
  return rows.map((values) => {
    const record = {};
    headers.forEach((header, index) => {
      record[header] = values[index] || "";
    });
    return record;
  });
}

async function loadCsv(path) {
  const response = await fetch(path, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(`Could not load ${path}`);
  }
  return parseCsv(await response.text());
}

function money(value) {
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return "";
  return numeric.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
  });
}

function number(value) {
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return value || "";
  return numeric.toLocaleString("en-US");
}

function titleize(value) {
  return value
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function escapeHtml(value) {
  return String(value || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function isMoneyColumn(column) {
  return [
    "total_paid",
    "total_expected",
    "expected_paid",
    "paid_minus_expected",
    "total_paid_minus_expected",
    "likely_recoverable_amount",
  ].includes(column);
}

function formatCell(column, value) {
  if (column === "classification") {
    const help = CLASSIFICATION_HELP[value] || "No description available.";
    return `
      <span class="badge-wrap">
        <span class="badge ${escapeHtml(value)}">${escapeHtml(titleize(value || "unknown"))}</span>
        <span class="info" tabindex="0" aria-label="${escapeHtml(help)}" data-tooltip="${escapeHtml(help)}">i</span>
      </span>
    `;
  }
  if (isMoneyColumn(column)) {
    return money(value);
  }
  if (column === "claim_count") {
    return number(value);
  }
  return escapeHtml(value || "");
}

function getSummaryRow(classification) {
  return (state.datasets.summary || []).find(
    (row) => row.classification === classification,
  );
}

function renderMetrics() {
  const allCount = (state.datasets.all || []).length;
  const likely = getSummaryRow("likely_overpayment") || {};
  const doNotRecoverCount = (state.datasets.doNotRecover || []).length;
  const reviewClasses = VIEW_CONFIG.needsReview.classifications;
  const needsReviewRows = (state.datasets.all || []).filter((row) =>
    reviewClasses.includes(row.classification),
  );
  const needsReviewPaid = needsReviewRows.reduce(
    (sum, row) => sum + (Number(row.total_paid) || 0),
    0,
  );

  const metrics = [
    {
      label: "Audited Claims",
      value: number(allCount),
      note: "Rows in all_claims_audited.csv",
    },
    {
      label: "Likely Overpayment",
      value: money(likely.likely_recoverable_amount || 0),
      note: `${number(likely.claim_count || 0)} claims`,
    },
    {
      label: "Needs Review",
      value: number(needsReviewRows.length),
      note: `${money(needsReviewPaid)} paid`,
    },
    {
      label: "Do Not Recover",
      value: number(doNotRecoverCount),
      note: "Explained exceptions",
    },
  ];

  document.getElementById("metrics").innerHTML = metrics
    .map(
      (metric) => `
        <article class="metric">
          <p class="metric-label">${metric.label}</p>
          <p class="metric-value">${metric.value}</p>
          <p class="metric-note">${metric.note}</p>
        </article>
      `,
    )
    .join("");
}

function populateClassificationFilter() {
  const config = VIEW_CONFIG[state.activeView];
  const classifications = config.classifications
    ? config.classifications
    : Array.from(
        new Set((state.datasets.all || []).map((row) => row.classification).filter(Boolean)),
      ).sort();
  const select = document.getElementById("classificationFilter");
  select.innerHTML = '<option value="">All classifications</option>';
  classifications.forEach((classification) => {
    const option = document.createElement("option");
    option.value = classification;
    option.textContent = titleize(classification);
    select.appendChild(option);
  });
}

function getRowsForActiveView() {
  const config = VIEW_CONFIG[state.activeView];
  let rows = state.datasets[config.dataKey] || [];
  const query = state.search.trim().toLowerCase();

  if (state.activeView === "needsReview") {
    rows = [...rows].sort((a, b) => {
      const orderA = REVIEW_CLASSIFICATION_ORDER[a.classification] || 99;
      const orderB = REVIEW_CLASSIFICATION_ORDER[b.classification] || 99;
      if (orderA !== orderB) return orderA - orderB;
      return (Number(b.total_paid) || 0) - (Number(a.total_paid) || 0);
    });
  }

  return rows.filter((row) => {
    if (
      config.classifications &&
      !config.classifications.includes(row.classification)
    ) {
      return false;
    }

    if (
      (state.activeView === "all" || state.activeView === "needsReview") &&
      state.classification &&
      row.classification !== state.classification
    ) {
      return false;
    }

    if (!query) return true;

    return [
      row.claim_id,
      row.provider_name,
      row.provider_tin_clean,
      row.member_id,
      row.cpt,
      row.description,
      row.classification,
      row.do_not_recover_reason,
    ]
      .join(" ")
      .toLowerCase()
      .includes(query);
  });
}

function renderTable() {
  const config = VIEW_CONFIG[state.activeView];
  const isGuide = state.activeView === "guide";

  document.getElementById("viewTitle").textContent = config.title;
  document.getElementById("viewSubtitle").textContent = config.subtitle;
  document.getElementById("guideView").hidden = !isGuide;
  document.getElementById("tableStatus").hidden = isGuide;
  document.getElementById("tableWrap").hidden = isGuide;
  document.querySelector(".controls").hidden = isGuide;

  if (isGuide) {
    renderGuide();
    return;
  }

  const rows = getRowsForActiveView();
  const pageCount = Math.max(1, Math.ceil(rows.length / state.pageSize));
  state.page = Math.min(state.page, pageCount - 1);
  const startIndex = state.page * state.pageSize;
  const endIndex = Math.min(startIndex + state.pageSize, rows.length);
  const visibleRows = rows.slice(startIndex, endIndex);
  const columns = config.columns;

  document.getElementById("classificationFilter").style.display =
    state.activeView === "all" || state.activeView === "needsReview" ? "block" : "none";

  document.getElementById("tableStatus").innerHTML = `
    <span>
      ${
        rows.length === 0
          ? "Showing 0 rows"
          : `Showing ${number(startIndex + 1)}-${number(endIndex)} of ${number(rows.length)} rows`
      }
    </span>
    <span class="pager">
      <button class="pager-button" data-page-action="prev" ${state.page === 0 ? "disabled" : ""} aria-label="Previous page">&lt;</button>
      <span class="pager-label">Page ${number(state.page + 1)} of ${number(pageCount)}</span>
      <button class="pager-button" data-page-action="next" ${state.page >= pageCount - 1 ? "disabled" : ""} aria-label="Next page">&gt;</button>
    </span>
  `;

  document.getElementById("tableHead").innerHTML = `
    <tr>${columns.map((column) => `<th>${titleize(column)}</th>`).join("")}</tr>
  `;

  if (visibleRows.length === 0) {
    document.getElementById("tableBody").innerHTML = `
      <tr><td class="empty" colspan="${columns.length}">No matching rows.</td></tr>
    `;
    return;
  }

  document.getElementById("tableBody").innerHTML = visibleRows
    .map(
      (row) => `
        <tr>
          ${columns
            .map((column) => {
              const className = isMoneyColumn(column) || column === "claim_count" ? "number" : "";
              return `<td class="${className}">${formatCell(column, row[column])}</td>`;
            })
            .join("")}
        </tr>
      `,
    )
    .join("");
}

function renderGuide() {
  const claimCount = (classification) =>
    number((getSummaryRow(classification) || {}).claim_count || 0);

  document.getElementById("guideView").innerHTML = `
    <section class="decision-rail" aria-label="Classification process">
      <article class="decision-step">
        <span class="step-index">01</span>
        <h3>Build Row</h3>
        <p>Join claim to total paid amount, member, and provider. Normalize TINs and dates first.</p>
      </article>
      <article class="decision-step">
        <span class="step-index">02</span>
        <h3>Price Claim</h3>
        <p>Start with fee schedule times units. Use carve-out rate when valid. Apply modifier 22 at 1.20x.</p>
      </article>
      <article class="decision-step">
        <span class="step-index">03</span>
        <h3>Check Context</h3>
        <p>Confirm member eligibility after history, provider contract after amendments, and duplicate payment count.</p>
      </article>
      <article class="decision-step">
        <span class="step-index">04</span>
        <h3>Classify</h3>
        <p>Compare paid to expected, then route to recovery, do-not-recover, review, or paid-correctly.</p>
      </article>
    </section>

    <section class="outcome-lanes">
      <article class="outcome-lane recover">
        <div>
          <h3>Recover Candidate</h3>
          <p>Paid above expected.</p>
        </div>
        <div class="outcome-items">
          <span class="badge likely_overpayment">Likely Overpayment</span>
          <strong>${claimCount("likely_overpayment")}</strong>
          <span class="badge duplicate_payment_review">Duplicate Payment Review</span>
          <strong>${claimCount("duplicate_payment_review")}</strong>
        </div>
      </article>
      <article class="outcome-lane no-recover">
        <div>
          <h3>Do Not Recover</h3>
          <p>Valid exception explains it.</p>
        </div>
        <div class="outcome-items">
          <span class="badge do_not_recover_carveout">Carveout</span>
          <strong>${claimCount("do_not_recover_carveout")}</strong>
          <span class="badge do_not_recover_modifier_22">Modifier 22</span>
          <strong>${claimCount("do_not_recover_modifier_22")}</strong>
        </div>
      </article>
      <article class="outcome-lane review">
        <div>
          <h3>Needs Review</h3>
          <p>Validate before action.</p>
        </div>
        <div class="outcome-items">
          <span class="badge member_eligibility_review">Member Eligibility</span>
          <strong>${claimCount("member_eligibility_review")}</strong>
          <span class="badge provider_contract_review">Provider Contract</span>
          <strong>${claimCount("provider_contract_review")}</strong>
        </div>
      </article>
      <article class="outcome-lane clean">
        <div>
          <h3>No Issue</h3>
          <p>Paid matches expected.</p>
        </div>
        <div class="outcome-items">
          <span class="badge paid_correctly">Paid Correctly</span>
          <strong>${claimCount("paid_correctly")}</strong>
        </div>
      </article>
    </section>
  `;
}

function setActiveView(view) {
  state.activeView = view;
  state.page = 0;
  state.classification = "";
  document.getElementById("classificationFilter").value = "";
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.classList.toggle("active", tab.dataset.view === view);
  });
  populateClassificationFilter();
  renderTable();
}

function bindEvents() {
  document.querySelectorAll(".tab").forEach((button) => {
    button.addEventListener("click", () => setActiveView(button.dataset.view));
  });

  document.getElementById("searchInput").addEventListener("input", (event) => {
    state.search = event.target.value;
    state.page = 0;
    renderTable();
  });

  document.getElementById("classificationFilter").addEventListener("change", (event) => {
    state.classification = event.target.value;
    state.page = 0;
    renderTable();
  });

  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-page-action]");
    if (!button || button.disabled) return;

    const direction = button.dataset.pageAction === "next" ? 1 : -1;
    state.page = Math.max(0, state.page + direction);
    renderTable();
  });

  document.addEventListener("mouseover", (event) => {
    const target = event.target.closest(".info");
    if (target) showTooltip(target);
  });

  document.addEventListener("focusin", (event) => {
    const target = event.target.closest(".info");
    if (target) showTooltip(target);
  });

  document.addEventListener("mouseout", (event) => {
    if (event.target.closest(".info")) hideTooltip();
  });

  document.addEventListener("focusout", (event) => {
    if (event.target.closest(".info")) hideTooltip();
  });

  window.addEventListener("scroll", hideTooltip, true);
  window.addEventListener("resize", hideTooltip);
}

function showTooltip(anchor) {
  let tooltip = document.getElementById("floatingTooltip");
  if (!tooltip) {
    tooltip = document.createElement("div");
    tooltip.id = "floatingTooltip";
    tooltip.className = "floating-tooltip";
    document.body.appendChild(tooltip);
  }

  tooltip.textContent = anchor.dataset.tooltip || "";
  tooltip.classList.add("visible");

  const anchorBox = anchor.getBoundingClientRect();
  const tooltipBox = tooltip.getBoundingClientRect();
  const margin = 10;
  const centeredLeft = anchorBox.left + anchorBox.width / 2 - tooltipBox.width / 2;
  const left = Math.min(
    Math.max(margin, centeredLeft),
    window.innerWidth - tooltipBox.width - margin,
  );

  let top = anchorBox.bottom + 8;
  if (top + tooltipBox.height + margin > window.innerHeight) {
    top = anchorBox.top - tooltipBox.height - 8;
  }
  top = Math.max(margin, top);

  tooltip.style.left = `${left}px`;
  tooltip.style.top = `${top}px`;
}

function hideTooltip() {
  const tooltip = document.getElementById("floatingTooltip");
  if (tooltip) {
    tooltip.classList.remove("visible");
  }
}

async function init() {
  bindEvents();

  try {
    const entries = await Promise.all(
      Object.entries(CSV_PATHS).map(async ([key, path]) => [key, await loadCsv(path)]),
    );
    state.datasets = Object.fromEntries(entries);
    document.getElementById("runMeta").textContent = "Loaded generated audit outputs";
    renderMetrics();
    populateClassificationFilter();
    renderTable();
  } catch (error) {
    document.getElementById("runMeta").textContent = "Could not load output CSV files";
    document.getElementById("metrics").innerHTML = "";
    document.getElementById("tableStatus").textContent = String(error.message || error);
  }
}

init();

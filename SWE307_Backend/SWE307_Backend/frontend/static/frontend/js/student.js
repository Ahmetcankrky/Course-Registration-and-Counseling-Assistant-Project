/* Student Workspace Controller — Screens 2, 3, 4 & 5 (Features F2, F3, F4, F5, F6) */

(function () {
  const U = window.AppUtils;
  const api = window.ApiClient;

  const state = {
    user: null,
    calendar: null,
    activeTerm: "2026-FALL",
    courses: [],
    sectionIndex: new Map(), // section_id -> enriched section object
    prereqErrorsByCourse: new Map(), // course_id -> [error]
    enrollments: [],
    requests: [],
    progress: null,
    cartIds: [],
    cartValidationErrors: [],
    pendingDropSection: null,
  };

  /* Local storage key scoped per student & term (DRAFT cart is application-level per BR-13) */
  function cartStorageKey() {
    const uid = state.user ? state.user.user_id : "anon";
    return `swe307_draft_cart_${uid}_${state.activeTerm}`;
  }

  function loadDraftCartFromStorage() {
    try {
      const raw = localStorage.getItem(cartStorageKey());
      const parsed = raw ? JSON.parse(raw) : [];
      state.cartIds = Array.isArray(parsed)
        ? parsed.filter((id) => Number.isInteger(id) && state.sectionIndex.has(id))
        : [];
    } catch (_err) {
      state.cartIds = [];
    }
  }

  function saveDraftCartToStorage() {
    try {
      localStorage.setItem(cartStorageKey(), JSON.stringify(state.cartIds));
    } catch (_err) {
      /* ignore storage quota issues */
    }
  }

  function getActiveTermCalendar() {
    if (!state.calendar || !state.calendar.configured || !state.calendar.terms) {
      return null;
    }
    return state.calendar.terms[state.activeTerm] || null;
  }

  function hasPendingRequest() {
    return state.requests.some((req) => req.status === "PENDING");
  }

  /* Navigation Tabs */
  function switchView(viewId) {
    document.querySelectorAll(".nav-tab").forEach((btn) => {
      const active = btn.getAttribute("data-view") === viewId;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", String(active));
    });
    document.querySelectorAll(".view-panel").forEach((panel) => {
      panel.classList.toggle("active", panel.id === viewId);
    });
    if (viewId === "view-progress") {
      loadGraduationProgress();
    }
  }

  document.querySelectorAll(".nav-tab").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.getAttribute("data-view")));
  });

  /* Logout (FR-06 / BR-04) */
  document.getElementById("logout-btn").addEventListener("click", async () => {
    try {
      await api.post("/api/auth/logout/", {});
    } catch (_err) {
      /* proceed to login even if session already expired */
    }
    window.location.href = "/login/";
  });

  /* Render Term Selector & Academic Window Badges (NFR-12, BR-05, BR-14) */
  function renderCalendarStatus() {
    const termSelect = document.getElementById("term-selector");
    const regPill = document.getElementById("reg-window-pill");
    const catalogLabel = document.getElementById("catalog-term-label");
    const enrolledLabel = document.getElementById("enrolled-term-label");
    const catalogWindowSummary = document.getElementById("catalog-window-summary");
    const addDropPill = document.getElementById("adddrop-window-pill");

    catalogLabel.textContent = state.activeTerm;
    enrolledLabel.textContent = state.activeTerm;

    const termsObj = state.calendar && state.calendar.terms ? state.calendar.terms : {};
    const termKeys = Object.keys(termsObj);
    if (termKeys.length > 0 && termSelect.options.length !== termKeys.length) {
      termSelect.innerHTML = termKeys
        .map((t) => `<option value="${U.escapeHtml(t)}">${U.escapeHtml(t)}</option>`)
        .join("");
    }
    if (termKeys.includes(state.activeTerm)) {
      termSelect.value = state.activeTerm;
    }

    const win = getActiveTermCalendar();
    if (!win) {
      regPill.className = "header-pill pill-closed";
      regPill.textContent = "Calendar Unavailable";
      catalogWindowSummary.textContent = "Academic calendar not configured";
      addDropPill.className = "badge badge-warning";
      addDropPill.textContent = "Add/Drop: Unavailable";
      return;
    }

    const regRange = `${U.formatDateDMY(win.registration.opens_at)} – ${U.formatDateDMY(win.registration.closes_at)}`;
    const dropRange = `${U.formatDateDMY(win.add_drop.opens_at)} – ${U.formatDateDMY(win.add_drop.closes_at)}`;

    regPill.className = `header-pill tabular ${win.registration.is_open ? "pill-open" : "pill-closed"}`;
    regPill.textContent = win.registration.is_open
      ? `Registration Open (${regRange})`
      : `Registration Closed (${regRange})`;

    catalogWindowSummary.textContent = `Window: ${
      win.registration.is_open ? "Registration Open" : "Registration Closed"
    } (${regRange})`;

    addDropPill.className = `badge tabular ${win.add_drop.is_open ? "badge-success" : "badge-warning"}`;
    addDropPill.textContent = win.add_drop.is_open
      ? `Add/Drop Open (${dropRange})`
      : `Add/Drop Closed (${dropRange})`;
  }

  /* Populate AKTS filter options from loaded catalog */
  function populateAktsFilter() {
    const aktsSelect = document.getElementById("filter-akts");
    const current = aktsSelect.value;
    const uniqueAkts = Array.from(new Set(state.courses.map((c) => c.akts))).sort((a, b) => a - b);
    aktsSelect.innerHTML =
      `<option value="">Any AKTS</option>` +
      uniqueAkts.map((a) => `<option value="${a}">${a} AKTS</option>`).join("");
    if (uniqueAkts.map(String).includes(current)) {
      aktsSelect.value = current;
    }
  }

  /* Render Course Catalog Table (Screen 2 — F2, FR-07, FR-08, FR-09) */
  function renderCatalog() {
    const tbody = document.getElementById("catalog-tbody");
    const q = document.getElementById("filter-search").value.trim().toLowerCase();
    const dayFilter = document.getElementById("filter-day").value;
    const aktsFilter = document.getElementById("filter-akts").value;
    const availableOnly = document.getElementById("filter-available").checked;

    const enrolledSectionIds = new Set(state.enrollments.map((s) => s.section_id));
    const enrolledCourseIds = new Set(state.enrollments.map((s) => s.course_id));
    const cartIdSet = new Set(state.cartIds);

    const rows = [];
    state.courses.forEach((course) => {
      if (q && !course.code.toLowerCase().includes(q) && !course.title.toLowerCase().includes(q)) {
        return;
      }
      if (aktsFilter && String(course.akts) !== aktsFilter) {
        return;
      }
      const sections = Array.isArray(course.sections) ? course.sections : [];
      sections.forEach((sec) => {
        if (dayFilter) {
          const matchesDay = (sec.schedules || []).some((s) => String(s.weekday) === dayFilter);
          if (!matchesDay) return;
        }
        if (availableOnly && sec.available_seats <= 0) {
          return;
        }
        rows.push({ course, sec });
      });
    });

    if (rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="empty-state">No courses found matching your search or filter criteria.</td></tr>`;
      return;
    }

    tbody.innerHTML = rows
      .map(({ course, sec }) => {
        const missingList = state.prereqErrorsByCourse.get(course.course_id) || [];
        const missingByCode = new Map(missingList.map((e) => [e.prerequisite_code, e]));
        const hasMissingPrereq = missingList.length > 0;
        const isFull = sec.available_seats <= 0;
        const isEnrolledSection = enrolledSectionIds.has(sec.section_id);
        const isEnrolledCourse = enrolledCourseIds.has(course.course_id);
        const inCart = cartIdSet.has(sec.section_id);

        let prereqHtml = `<span class="badge badge-neutral">None</span>`;
        if (Array.isArray(course.prerequisites) && course.prerequisites.length > 0) {
          prereqHtml = course.prerequisites
            .map((p) => {
              const miss = missingByCode.get(p.course_code);
              if (miss) {
                const detail = miss.actual_grade ? `Actual: ${miss.actual_grade}` : "Not taken";
                return `<span class="badge badge-danger" title="${U.escapeHtml(miss.message)}">${U.escapeHtml(
                  p.course_code
                )} (Missing &middot; ${U.escapeHtml(detail)} &#10007;)</span>`;
              }
              return `<span class="badge badge-success">${U.escapeHtml(p.course_code)} (Met &#10003;)</span>`;
            })
            .join(" ");
        }

        const seatsHtml = isFull
          ? `<span class="badge badge-danger tabular">${sec.enrolled_count} / ${sec.capacity} (Full)</span>`
          : `<span class="tabular"><strong>${sec.available_seats}</strong> left <span style="color:var(--color-text-subtle);">(${sec.enrolled_count}/${sec.capacity})</span></span>`;

        let actionHtml = "";
        if (isEnrolledSection) {
          actionHtml = `<span class="badge badge-primary">Enrolled &#10003;</span>`;
        } else if (inCart) {
          actionHtml = `<button type="button" class="btn btn-outline-danger btn-sm cart-remove-btn" data-section-id="${sec.section_id}">Remove from Cart</button>`;
        } else if (isFull) {
          actionHtml = `<button type="button" class="btn btn-outline btn-sm" disabled title="Section is full (BR-11)">Full (BR-11)</button>`;
        } else if (hasMissingPrereq || isEnrolledCourse) {
          actionHtml = `<button type="button" class="btn btn-outline-warn btn-sm cart-add-btn" data-section-id="${sec.section_id}">+ Add (Warn)</button>`;
        } else {
          actionHtml = `<button type="button" class="btn btn-primary btn-sm cart-add-btn" data-section-id="${sec.section_id}">+ Add to Cart</button>`;
        }

        const rowClass = isFull ? "row-full" : hasMissingPrereq ? "row-warn" : "";

        return `
          <tr class="${rowClass}">
            <td class="tabular"><strong>${U.escapeHtml(course.code)}-${U.escapeHtml(sec.section_no)}</strong></td>
            <td>
              <button type="button" class="course-link course-detail-btn" data-course-id="${course.course_id}">
                ${U.escapeHtml(course.title)}
              </button>
            </td>
            <td class="tabular">${U.formatAkts(course.akts)}</td>
            <td class="tabular">${U.escapeHtml(U.formatScheduleList(sec.schedules))}</td>
            <td>${prereqHtml}</td>
            <td>${seatsHtml}</td>
            <td>${actionHtml}</td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll(".cart-add-btn").forEach((btn) => {
      btn.addEventListener("click", () => addSectionToCart(Number(btn.getAttribute("data-section-id"))));
    });
    tbody.querySelectorAll(".cart-remove-btn").forEach((btn) => {
      btn.addEventListener("click", () => removeSectionFromCart(Number(btn.getAttribute("data-section-id"))));
    });
    tbody.querySelectorAll(".course-detail-btn").forEach((btn) => {
      btn.addEventListener("click", () => openCourseDetailModal(Number(btn.getAttribute("data-course-id"))));
    });
  }

  /* Course Detail Modal (GET /api/courses/{id}/ — EQ-2 / UC-03 Step 4) */
  async function openCourseDetailModal(courseId) {
    const titleEl = document.getElementById("course-detail-title");
    const bodyEl = document.getElementById("course-detail-body");
    titleEl.textContent = "Loading Course Details...";
    bodyEl.innerHTML = `<div class="empty-state">Fetching course details...</div>`;
    U.openModal("course-detail-modal");

    try {
      const course = await api.get(`/api/courses/${courseId}/`);
      const missingList = state.prereqErrorsByCourse.get(course.course_id) || [];
      const missingByCode = new Map(missingList.map((e) => [e.prerequisite_code, e]));

      titleEl.textContent = `${course.code} — ${course.title}`;
      const prereqsHtml =
        course.prerequisites && course.prerequisites.length > 0
          ? `<ul style="margin:6px 0 0 18px;padding:0;">` +
            course.prerequisites
              .map((p) => {
                const miss = missingByCode.get(p.course_code);
                const status = miss
                  ? `<span class="badge badge-danger">Missing (${U.escapeHtml(
                      miss.actual_grade || "Not taken"
                    )}, Min: ${U.escapeHtml(p.minimum_grade)})</span>`
                  : `<span class="badge badge-success">Satisfied (Min: ${U.escapeHtml(p.minimum_grade)})</span>`;
                return `<li style="margin-bottom:6px;"><strong>${U.escapeHtml(p.course_code)}</strong> — ${U.escapeHtml(
                  p.course_title
                )} ${status}</li>`;
              })
              .join("") +
            `</ul>`
          : `<p style="margin:4px 0;color:var(--color-text-muted);">No direct prerequisites required.</p>`;

      const sectionsHtml =
        course.sections && course.sections.length > 0
          ? `<table class="data-table" style="margin-top:8px;">
               <thead><tr><th>Term</th><th>Section</th><th>Schedule (24h)</th><th>Seats</th></tr></thead>
               <tbody>
                 ${course.sections
                   .map(
                     (s) => `
                   <tr>
                     <td class="tabular">${U.escapeHtml(s.term)}</td>
                     <td class="tabular">${U.escapeHtml(s.section_no)}</td>
                     <td class="tabular">${U.escapeHtml(U.formatScheduleList(s.schedules))}</td>
                     <td class="tabular">${s.enrolled_count} / ${s.capacity} (${s.available_seats} left)</td>
                   </tr>`
                   )
                   .join("")}
               </tbody>
             </table>`
          : `<p style="color:var(--color-text-muted);">No sections offered.</p>`;

      bodyEl.innerHTML = `
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
          <span class="badge badge-primary tabular">${U.formatAkts(course.akts)}</span>
          <span class="badge badge-neutral">Course ID: ${course.course_id}</span>
        </div>
        <h3 style="margin:0 0 6px 0;font-size:13.5px;">Direct Prerequisites (BR-07 / BR-08)</h3>
        ${prereqsHtml}
        <h3 style="margin:16px 0 6px 0;font-size:13.5px;">Offered Sections</h3>
        ${sectionsHtml}
      `;
    } catch (err) {
      bodyEl.innerHTML = U.renderAlertHtml(
        (err.errors && err.errors[0]) || {
          rule_id: "LOAD_ERROR",
          message: "Could not load course details.",
          corrective_action: "Close and try again.",
        }
      );
    }
  }

  /* Add / Remove Draft Cart & Run Live Server-Side Cart Validation (FR-10, FR-16, FR-19) */
  async function addSectionToCart(sectionId) {
    if (!state.cartIds.includes(sectionId)) {
      state.cartIds.push(sectionId);
      saveDraftCartToStorage();
    }
    await validateCartLive();
    renderCatalog();
    renderCartAndTimetable();
    const sec = state.sectionIndex.get(sectionId);
    if (sec) {
      const hasErrors = state.cartValidationErrors.length > 0;
      U.showToast(
        hasErrors
          ? `Added ${sec.course_code}-${sec.section_no} to draft cart — validation alerts detected.`
          : `Added ${sec.course_code}-${sec.section_no} to draft cart.`,
        hasErrors ? "danger" : "success"
      );
    }
  }

  async function removeSectionFromCart(sectionId) {
    state.cartIds = state.cartIds.filter((id) => id !== sectionId);
    saveDraftCartToStorage();
    await validateCartLive();
    renderCatalog();
    renderCartAndTimetable();
  }

  async function clearDraftCart() {
    state.cartIds = [];
    saveDraftCartToStorage();
    await validateCartLive();
    renderCatalog();
    renderCartAndTimetable();
  }

  async function validateCartLive() {
    try {
      const res = await api.post("/api/validation/cart/", {
        term: state.activeTerm,
        request_type: "REGISTER",
        section_ids: state.cartIds,
      });
      state.cartValidationErrors = Array.isArray(res.errors) ? res.errors : [];
    } catch (err) {
      state.cartValidationErrors = err.errors || api.normalizeErrors(err.data, err.status);
    }
  }

  /* Render Draft Cart, Live Alerts, Enrolled Courses & Weekly Timetable Grid (Screens 3 & 4) */
  function renderCartAndTimetable() {
    const cartList = document.getElementById("draft-cart-list");
    const alertsHost = document.getElementById("cart-validation-alerts");
    const submitBtn = document.getElementById("submit-registration-btn");
    const clearBtn = document.getElementById("clear-cart-btn");
    const tabBadge = document.getElementById("cart-tab-badge");
    const pendingBadge = document.getElementById("cart-pending-badge");
    const pendingHeader = document.getElementById("pending-status-header");

    const pendingReq = state.requests.find((r) => r.status === "PENDING");
    if (pendingReq) {
      pendingBadge.className = "badge badge-warning";
      pendingBadge.textContent = `PENDING Request #${pendingReq.request_id} (${pendingReq.request_type}) — BR-13`;
      pendingHeader.innerHTML = `<span class="badge badge-warning">Pending #${pendingReq.request_id} (${U.escapeHtml(
        pendingReq.request_type
      )})</span>`;
    } else {
      pendingBadge.className = "badge badge-success";
      pendingBadge.textContent = "Pending Request: None (BR-13 OK)";
      pendingHeader.innerHTML = `<span class="badge badge-success">No Pending Request</span>`;
    }

    tabBadge.textContent = String(state.cartIds.length);
    tabBadge.classList.toggle("has-error", state.cartValidationErrors.length > 0 && state.cartIds.length > 0);

    /* Identify sections involved in errors */
    const errorSectionIds = new Set();
    const errorCourseIds = new Set();
    const conflictSectionIds = new Set();

    state.cartValidationErrors.forEach((err) => {
      if (err.section_id) errorSectionIds.add(err.section_id);
      if (err.course_id) errorCourseIds.add(err.course_id);
      if (err.rule_id === "BR-09" || err.rule_id === "BR-10") {
        if (err.first && err.first.section_id) {
          conflictSectionIds.add(err.first.section_id);
          errorSectionIds.add(err.first.section_id);
        }
        if (err.second && err.second.section_id) {
          conflictSectionIds.add(err.second.section_id);
          errorSectionIds.add(err.second.section_id);
        }
      }
    });

    if (state.cartIds.length === 0) {
      cartList.innerHTML = `<li class="empty-state" style="border:1px dashed var(--color-border);border-radius:var(--radius-md);padding:18px;">Your draft cart is empty. Select sections from the <strong>Course Catalog</strong> tab to plan your term schedule.</li>`;
    } else {
      cartList.innerHTML = state.cartIds
        .map((id) => {
          const sec = state.sectionIndex.get(id);
          if (!sec) return "";
          const hasErr = errorSectionIds.has(id) || errorCourseIds.has(sec.course_id);
          return `
            <li class="cart-item ${hasErr ? "has-error" : ""}">
              <div>
                <div class="cart-item-title tabular">
                  ${U.escapeHtml(sec.course_code)}-${U.escapeHtml(sec.section_no)} &middot; ${U.escapeHtml(
            sec.course_title
          )}
                  ${
                    hasErr
                      ? `<span class="badge badge-danger" style="margin-left:6px;">Error &#10007;</span>`
                      : `<span class="badge badge-success" style="margin-left:6px;">Valid &#10003;</span>`
                  }
                </div>
                <div class="cart-item-sub tabular">
                  ${U.formatAkts(sec.akts)} &middot; ${U.escapeHtml(U.formatScheduleList(sec.schedules))}
                </div>
              </div>
              <button type="button" class="btn btn-outline-danger btn-sm cart-item-remove" data-section-id="${id}">Remove</button>
            </li>
          `;
        })
        .join("");

      cartList.querySelectorAll(".cart-item-remove").forEach((btn) => {
        btn.addEventListener("click", () => removeSectionFromCart(Number(btn.getAttribute("data-section-id"))));
      });
    }

    U.renderAlertsInto(alertsHost, state.cartValidationErrors, "danger");

    const canSubmit = state.cartIds.length > 0 && state.cartValidationErrors.length === 0 && !pendingReq;
    submitBtn.disabled = !canSubmit;
    clearBtn.disabled = state.cartIds.length === 0;
    submitBtn.textContent =
      state.cartIds.length > 0 && state.cartValidationErrors.length > 0
        ? "Submit to Advisor (Blocked — Resolve Alerts)"
        : "Submit Registration Request";

    renderEnrolledList(pendingReq);
    renderWeeklyTimetableGrid(conflictSectionIds);
  }

  /* Render Currently Enrolled Sections + Drop Request Controls (FR-12 / UC-07 / BR-14) */
  function renderEnrolledList(pendingReq) {
    const enrolledList = document.getElementById("enrolled-list");
    const win = getActiveTermCalendar();
    const dropOpen = Boolean(win && win.add_drop && win.add_drop.is_open);
    const dropRange = win
      ? `${U.formatDateDMY(win.add_drop.opens_at)} – ${U.formatDateDMY(win.add_drop.closes_at)}`
      : "unconfigured";

    if (state.enrollments.length === 0) {
      enrolledList.innerHTML = `<li class="empty-state" style="border:1px dashed var(--color-border-light);border-radius:var(--radius-md);padding:14px;">No approved enrollments for ${U.escapeHtml(
        state.activeTerm
      )} yet.</li>`;
      return;
    }

    enrolledList.innerHTML = state.enrollments
      .map((sec) => {
        const disabled = !dropOpen || Boolean(pendingReq);
        const disabledReason = pendingReq
          ? "Wait until your pending request is decided (BR-13)"
          : !dropOpen
          ? `Add/Drop window closed (${dropRange})`
          : "";
        return `
          <li class="cart-item">
            <div>
              <div class="cart-item-title tabular">
                ${U.escapeHtml(sec.course_code)}-${U.escapeHtml(sec.section_no)} &middot; ${U.escapeHtml(
          sec.course_title
        )}
                <span class="badge badge-primary" style="margin-left:6px;">Enrolled</span>
              </div>
              <div class="cart-item-sub tabular">${U.escapeHtml(U.formatScheduleList(sec.schedules))}</div>
            </div>
            <button
              type="button"
              class="btn btn-outline-danger btn-sm request-drop-btn"
              data-section-id="${sec.section_id}"
              ${disabled ? `disabled title="${U.escapeHtml(disabledReason)}"` : ""}
            >
              ${!dropOpen ? `Drop Closed (${U.escapeHtml(dropRange)})` : "Request Drop"}
            </button>
          </li>
        `;
      })
      .join("");

    enrolledList.querySelectorAll(".request-drop-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sid = Number(btn.getAttribute("data-section-id"));
        const sec = state.enrollments.find((e) => e.section_id === sid);
        if (!sec) return;
        state.pendingDropSection = sec;
        document.getElementById("drop-confirm-body").innerHTML = `
          <p>Submit a <strong>DROP</strong> request for <strong>${U.escapeHtml(sec.course_code)}-${U.escapeHtml(
          sec.section_no
        )} (${U.escapeHtml(sec.course_title)})</strong>?</p>
          <p style="font-size:12.5px;color:var(--color-text-muted);">
            Per <strong>BR-14</strong>, your enrollment stays active until your assigned advisor approves this drop request. Upon approval, the course leaves your timetable and the seat is released atomically.
          </p>
        `;
        U.openModal("drop-confirm-modal");
      });
    });
  }

  /* Render Weekly Timetable Grid (08:00–18:00, Mon–Fri + Sat/Sun if present, FR-20) */
  function renderWeeklyTimetableGrid(conflictSectionIds) {
    const grid = document.getElementById("weekly-timetable-grid");
    const items = [];

    state.enrollments.forEach((sec) => {
      (sec.schedules || []).forEach((s) => {
        items.push({
          section_id: sec.section_id,
          code: `${sec.course_code}-${sec.section_no}`,
          weekday: Number(s.weekday),
          start: s.start_time,
          end: s.end_time,
          kind: conflictSectionIds.has(sec.section_id) ? "conflict" : "enrolled",
        });
      });
    });

    state.cartIds.forEach((id) => {
      const sec = state.sectionIndex.get(id);
      if (!sec) return;
      (sec.schedules || []).forEach((s) => {
        items.push({
          section_id: sec.section_id,
          code: `${sec.course_code}-${sec.section_no}`,
          weekday: Number(s.weekday),
          start: s.start_time,
          end: s.end_time,
          kind: conflictSectionIds.has(sec.section_id) ? "conflict" : "draft",
        });
      });
    });

    const hasWeekend = items.some((it) => it.weekday >= 6);
    const days = hasWeekend ? [1, 2, 3, 4, 5, 6, 7] : [1, 2, 3, 4, 5];
    grid.classList.toggle("has-weekend", hasWeekend);

    function toMinutes(timeStr) {
      const [h, m] = String(timeStr || "00:00").split(":").map(Number);
      return (h || 0) * 60 + (m || 0);
    }

    const hours = [];
    for (let h = 8; h <= 17; h += 1) {
      hours.push(h);
    }

    let html = `<div class="tt-head">Time</div>`;
    days.forEach((d) => {
      html += `<div class="tt-head">${U.formatWeekday(d)}</div>`;
    });

    hours.forEach((h) => {
      const rowStart = h * 60;
      const rowEnd = (h + 1) * 60;
      const label = `${String(h).padStart(2, "0")}:00–${String(h + 1).padStart(2, "0")}:00`;
      html += `<div class="tt-time">${label}</div>`;

      days.forEach((d) => {
        const matching = items.filter((it) => {
          if (it.weekday !== d) return false;
          const s = toMinutes(it.start);
          const e = toMinutes(it.end);
          return s < rowEnd && rowStart < e;
        });

        const chips = matching
          .map((it) => {
            const cls =
              it.kind === "conflict"
                ? "slot-conflict"
                : it.kind === "enrolled"
                ? "slot-enrolled"
                : "slot-draft";
            const tag = it.kind === "conflict" ? " (CLASH)" : it.kind === "enrolled" ? " (ENROLLED)" : " (DRAFT)";
            return `
              <div class="slot-chip ${cls}">
                <span class="slot-code">${U.escapeHtml(it.code)}${tag}</span>
                <span class="slot-time">${U.formatTime24(it.start)}–${U.formatTime24(it.end)}</span>
              </div>
            `;
          })
          .join("");

        html += `<div class="tt-cell">${chips}</div>`;
      });
    });

    grid.innerHTML = html;
  }

  /* Render Request History Table (FR-13) */
  function renderRequestHistory() {
    const tbody = document.getElementById("request-history-tbody");
    const pendingExists = hasPendingRequest();

    if (state.requests.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" class="empty-state">No registration or drop requests submitted yet.</td></tr>`;
      return;
    }

    tbody.innerHTML = state.requests
      .map((req) => {
        const secList = (req.items || [])
          .map((it) => `${it.section.course_code}-${it.section.section_no}`)
          .join(", ");
        const feedbackHtml = req.feedback
          ? `<div>${U.escapeHtml(req.feedback.note || "No remarks provided.")}</div>
             <div style="font-size:11px;color:var(--color-text-subtle);" class="tabular">Decided: ${U.formatDateTimeDMY(
               req.feedback.decided_at
             )}</div>`
          : `<span style="color:var(--color-text-subtle);">Awaiting advisor review</span>`;

        const canRevise = req.status === "REJECTED" && req.request_type === "REGISTER" && !pendingExists;
        const actionHtml = canRevise
          ? `<button type="button" class="btn btn-outline btn-sm revise-draft-btn" data-req-id="${req.request_id}">Revise as Draft</button>`
          : `<span style="color:var(--color-text-subtle);">—</span>`;

        return `
          <tr>
            <td class="tabular"><strong>#${req.request_id}</strong></td>
            <td class="tabular">${U.escapeHtml(req.term)}</td>
            <td><span class="badge badge-neutral">${U.escapeHtml(req.request_type)}</span></td>
            <td class="tabular">${U.escapeHtml(secList || "—")}</td>
            <td class="tabular">${U.formatDateTimeDMY(req.submitted_at)}</td>
            <td>${U.statusBadgeHtml(req.status)}</td>
            <td>${feedbackHtml}</td>
            <td>${actionHtml}</td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll(".revise-draft-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const reqId = Number(btn.getAttribute("data-req-id"));
        const req = state.requests.find((r) => r.request_id === reqId);
        if (!req) return;
        state.cartIds = (req.items || [])
          .map((it) => it.section.section_id)
          .filter((sid) => state.sectionIndex.has(sid));
        saveDraftCartToStorage();
        await validateCartLive();
        renderCatalog();
        renderCartAndTimetable();
        U.showToast(`Loaded sections from rejected request #${reqId} into your draft cart.`, "success");
      });
    });

    /* Also update Latest Request banner in Graduation Progress tab (WF-05) */
    const latestBanner = document.getElementById("latest-request-banner");
    const latest = state.requests[0];
    if (latest) {
      latestBanner.style.display = "block";
      const noteText =
        latest.feedback && latest.feedback.note ? ` &mdash; Advisor Note: "${U.escapeHtml(latest.feedback.note)}"` : "";
      latestBanner.innerHTML = `
        <strong>Latest Request (#${latest.request_id} &middot; ${U.escapeHtml(latest.request_type)}):</strong>
        ${U.statusBadgeHtml(latest.status)}
        <span class="tabular" style="margin-left:6px;">(${U.formatDateDMY(latest.submitted_at)})</span>${noteText}
      `;
    } else {
      latestBanner.style.display = "none";
    }
  }

  /* Submit Registration Request (POST /api/registrations/ — REGISTER) */
  document.getElementById("submit-registration-btn").addEventListener("click", async () => {
    const btn = document.getElementById("submit-registration-btn");
    btn.disabled = true;
    btn.textContent = "Submitting...";
    try {
      const created = await api.post("/api/registrations/", {
        term: state.activeTerm,
        request_type: "REGISTER",
        section_ids: state.cartIds,
      });
      state.cartIds = [];
      saveDraftCartToStorage();
      U.showToast(`Registration request #${created.request_id} submitted (PENDING advisor approval).`, "success");
      await refreshAllStudentData();
    } catch (err) {
      state.cartValidationErrors = err.errors || api.normalizeErrors(err.data, err.status);
      renderCartAndTimetable();
      U.showToast("Submission blocked — see validation alerts.", "danger");
    } finally {
      btn.textContent = "Submit Registration Request";
    }
  });

  document.getElementById("clear-cart-btn").addEventListener("click", clearDraftCart);

  /* Submit Drop Request (POST /api/registrations/ — DROP) */
  document.getElementById("confirm-drop-submit-btn").addEventListener("click", async () => {
    if (!state.pendingDropSection) return;
    const btn = document.getElementById("confirm-drop-submit-btn");
    btn.disabled = true;
    btn.textContent = "Submitting...";
    try {
      const created = await api.post("/api/registrations/", {
        term: state.activeTerm,
        request_type: "DROP",
        section_ids: [state.pendingDropSection.section_id],
      });
      U.closeModal("drop-confirm-modal");
      state.pendingDropSection = null;
      U.showToast(`Drop request #${created.request_id} submitted (PENDING advisor approval).`, "success");
      await refreshAllStudentData();
    } catch (err) {
      U.closeModal("drop-confirm-modal");
      const errs = err.errors || api.normalizeErrors(err.data, err.status);
      U.renderAlertsInto(document.getElementById("student-global-alerts"), errs, "danger");
    } finally {
      btn.disabled = false;
      btn.textContent = "Submit Drop Request";
    }
  });

  /* Screen 5 — Graduation Progress Audit (GET /api/graduation/progress/ — F6, Student Only) */
  async function loadGraduationProgress() {
    const alertsHost = document.getElementById("progress-alerts");
    alertsHost.innerHTML = "";
    try {
      const data = await api.get("/api/graduation/progress/");
      state.progress = data;

      document.getElementById("kpi-cgpa").textContent =
        data.cgpa === null || data.cgpa === undefined ? "–" : `${U.formatCgpa(data.cgpa)} / 4.00`;
      document.getElementById("kpi-akts").textContent = `${data.total_completed_akts} / ${data.total_required_akts} AKTS`;
      document.getElementById("kpi-remaining").textContent = `Remaining: ${data.total_remaining_akts} AKTS (BR-20)`;
      document.getElementById("kpi-percent").textContent = `${Number(data.completion_percentage).toFixed(1)}%`;

      const core = data.categories.CORE;
      const elec = data.categories.ELECTIVE;
      const corePct = core.required_akts ? Math.min(100, (core.completed_akts / core.required_akts) * 100) : 0;
      const elecPct = elec.required_akts ? Math.min(100, (elec.completed_akts / elec.required_akts) * 100) : 0;

      document.getElementById("core-bar-label").textContent = `${core.completed_akts} / ${core.required_akts} AKTS (${corePct.toFixed(1)}%)`;
      document.getElementById("core-progress-fill").style.width = `${corePct.toFixed(1)}%`;

      document.getElementById("elective-bar-label").textContent = `${elec.completed_akts} / ${elec.required_akts} AKTS (${elecPct.toFixed(1)}%)`;
      document.getElementById("elective-progress-fill").style.width = `${elecPct.toFixed(1)}%`;

      document.getElementById("progress-table-tbody").innerHTML = `
        <tr>
          <td><strong>Mandatory Core Courses (CORE)</strong></td>
          <td class="tabular">${U.formatAkts(core.completed_akts)}</td>
          <td class="tabular">${U.formatAkts(core.required_akts)}</td>
          <td class="tabular">${U.formatAkts(core.remaining_akts)}</td>
          <td class="tabular">${corePct.toFixed(1)}% (${core.completed_akts} / ${core.required_akts})</td>
        </tr>
        <tr>
          <td><strong>Departmental &amp; Free Electives (ELECTIVE)</strong></td>
          <td class="tabular">${U.formatAkts(elec.completed_akts)}</td>
          <td class="tabular">${U.formatAkts(elec.required_akts)}</td>
          <td class="tabular">${U.formatAkts(elec.remaining_akts)}</td>
          <td class="tabular">${elecPct.toFixed(1)}% (${elec.completed_akts} / ${elec.required_akts})</td>
        </tr>
        <tr style="background:var(--color-surface-subtle);font-weight:700;">
          <td>Total Degree Summary</td>
          <td class="tabular">${U.formatAkts(data.total_completed_akts)}</td>
          <td class="tabular">${U.formatAkts(data.total_required_akts)}</td>
          <td class="tabular">${U.formatAkts(data.total_remaining_akts)}</td>
          <td class="tabular">${Number(data.completion_percentage).toFixed(1)}% Complete &middot; CGPA: ${U.formatCgpa(data.cgpa)}</td>
        </tr>
      `;
    } catch (err) {
      U.renderAlertsInto(alertsHost, err.errors || api.normalizeErrors(err.data, err.status), "danger");
    }
  }

  /* Filter & Refresh Event Listeners */
  ["filter-search", "filter-day", "filter-akts", "filter-available"].forEach((id) => {
    const el = document.getElementById(id);
    el.addEventListener(id === "filter-search" ? "input" : "change", renderCatalog);
  });

  document.getElementById("filter-reset-btn").addEventListener("click", () => {
    document.getElementById("filter-search").value = "";
    document.getElementById("filter-day").value = "";
    document.getElementById("filter-akts").value = "";
    document.getElementById("filter-available").checked = false;
    renderCatalog();
  });

  document.getElementById("refresh-history-btn").addEventListener("click", async () => {
    await refreshAllStudentData();
    U.showToast("Refreshed request statuses and enrollments.", "success");
  });

  document.getElementById("term-selector").addEventListener("change", async (ev) => {
    state.activeTerm = ev.target.value;
    await refreshAllStudentData();
  });

  /* Full Data Load Pipeline */
  async function refreshAllStudentData() {
    const globalAlerts = document.getElementById("student-global-alerts");
    globalAlerts.innerHTML = "";
    try {
      const [courses, enrollments, requests] = await Promise.all([
        api.get(`/api/courses/?term=${encodeURIComponent(state.activeTerm)}`),
        api.get(`/api/enrollments/?term=${encodeURIComponent(state.activeTerm)}`),
        api.get("/api/registrations/"),
      ]);

      state.courses = Array.isArray(courses) ? courses : [];
      state.enrollments = Array.isArray(enrollments) ? enrollments : [];
      state.requests = Array.isArray(requests) ? requests : [];

      state.sectionIndex.clear();
      const allSectionIds = [];
      state.courses.forEach((course) => {
        (course.sections || []).forEach((sec) => {
          const enriched = {
            ...sec,
            course_id: course.course_id,
            course_code: course.code,
            course_title: course.title,
            akts: course.akts,
            prerequisites: course.prerequisites || [],
          };
          state.sectionIndex.set(sec.section_id, enriched);
          allSectionIds.push(sec.section_id);
        });
      });

      /* Pre-check direct prerequisites for every catalog section (FR-09) */
      state.prereqErrorsByCourse.clear();
      if (allSectionIds.length > 0 && getActiveTermCalendar()) {
        try {
          const prereqRes = await api.post("/api/validation/prerequisites/", {
            term: state.activeTerm,
            section_ids: allSectionIds,
          });
          (prereqRes.errors || []).forEach((err) => {
            if (!state.prereqErrorsByCourse.has(err.course_id)) {
              state.prereqErrorsByCourse.set(err.course_id, []);
            }
            state.prereqErrorsByCourse.get(err.course_id).push(err);
          });
        } catch (_err) {
          /* Prerequisite preflight gracefully degrades if calendar is missing */
        }
      }

      loadDraftCartFromStorage();
      await validateCartLive();

      renderCalendarStatus();
      populateAktsFilter();
      renderCatalog();
      renderCartAndTimetable();
      renderRequestHistory();
    } catch (err) {
      U.renderAlertsInto(globalAlerts, err.errors || api.normalizeErrors(err.data, err.status), "danger");
    }
  }

  async function init() {
    U.wireModalCloseButtons();
    try {
      const boot = await api.get("/api/frontend/bootstrap/");
      state.user = boot.user;
      state.calendar = boot.calendar;
      if (boot.calendar && boot.calendar.default_term) {
        state.activeTerm = boot.calendar.default_term;
      }
      if (boot.user && boot.user.advisor_name) {
        document.getElementById("student-advisor-name").textContent = boot.user.advisor_name;
      }
      await refreshAllStudentData();
      await loadGraduationProgress();
    } catch (err) {
      U.renderAlertsInto(
        document.getElementById("student-global-alerts"),
        err.errors || api.normalizeErrors(err.data, err.status),
        "danger"
      );
    }
  }

  init();
})();

/* Screen 1 — Authentication & KVKK-Compliant Student Self-Registration (Feature F1) */

(function () {
  const { renderAlertsInto, showToast, openModal, wireModalCloseButtons } = window.AppUtils;
  const api = window.ApiClient;

  const tabLogin = document.getElementById("tab-btn-login");
  const tabRegister = document.getElementById("tab-btn-register");
  const panelLogin = document.getElementById("panel-login");
  const panelRegister = document.getElementById("panel-register");

  const loginForm = document.getElementById("login-form");
  const loginAlerts = document.getElementById("login-alerts");
  const loginSubmitBtn = document.getElementById("login-submit-btn");

  const registerForm = document.getElementById("register-form");
  const registerAlerts = document.getElementById("register-alerts");
  const registerSubmitBtn = document.getElementById("register-submit-btn");

  function switchTab(mode) {
    const isLogin = mode === "login";
    tabLogin.classList.toggle("active", isLogin);
    tabLogin.setAttribute("aria-selected", String(isLogin));
    panelLogin.classList.toggle("active", isLogin);

    tabRegister.classList.toggle("active", !isLogin);
    tabRegister.setAttribute("aria-selected", String(!isLogin));
    panelRegister.classList.toggle("active", !isLogin);
  }

  tabLogin.addEventListener("click", () => switchTab("login"));
  tabRegister.addEventListener("click", () => switchTab("register"));

  const kvkkBtn = document.getElementById("open-kvkk-modal");
  if (kvkkBtn) {
    kvkkBtn.addEventListener("click", () => openModal("kvkk-modal"));
  }
  wireModalCloseButtons();

  /* Ensure KVKK consent checkbox starts unchecked (NFR-05) */
  const kvkkCheckbox = document.getElementById("reg-kvkk");
  if (kvkkCheckbox) kvkkCheckbox.checked = false;

  /* 1-click demo credential autofill */
  document.querySelectorAll(".fill-demo-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("login-email").value = btn.getAttribute("data-email") || "";
      document.getElementById("login-password").value = btn.getAttribute("data-pass") || "";
      switchTab("login");
      document.getElementById("login-submit-btn").focus();
    });
  });

  /* Login submission (UC-02 / DT-2) */
  loginForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    loginAlerts.innerHTML = "";
    const email = document.getElementById("login-email").value.trim();
    const password = document.getElementById("login-password").value;

    if (!email || !password) {
      renderAlertsInto(loginAlerts, [
        {
          rule_id: "BR-04",
          message: "University e-mail and password are required.",
          corrective_action: "Enter both your e-mail address and password.",
        },
      ]);
      return;
    }

    loginSubmitBtn.disabled = true;
    loginSubmitBtn.textContent = "Signing in...";
    try {
      const data = await api.post("/api/auth/login/", { email, password });
      if (data.csrf_token) {
        api.setCsrfToken(data.csrf_token);
      }
      if (data.role === "ADVISOR") {
        window.location.href = "/advisor/";
      } else {
        window.location.href = "/student/";
      }
    } catch (err) {
      renderAlertsInto(loginAlerts, err.errors || api.normalizeErrors(err.data, err.status));
    } finally {
      loginSubmitBtn.disabled = false;
      loginSubmitBtn.textContent = "Log In";
    }
  });

  /* Student Self-Registration (UC-01 / BR-01, BR-02, NFR-05) */
  registerForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    registerAlerts.innerHTML = "";

    const student_number = document.getElementById("reg-student-number").value.trim();
    const full_name = document.getElementById("reg-full-name").value.trim();
    const email = document.getElementById("reg-email").value.trim();
    const password = document.getElementById("reg-password").value;
    const privacy_accepted = Boolean(document.getElementById("reg-kvkk").checked);

    const clientErrors = [];
    if (!student_number || !full_name || !email || !password) {
      clientErrors.push({
        rule_id: "INVALID_INPUT",
        message: "All four student registration fields are mandatory.",
        corrective_action: "Complete Student Number, Full Name, University E-mail, and Password.",
      });
    }
    if (!privacy_accepted) {
      clientErrors.push({
        rule_id: "NFR-05",
        message: "Privacy notice must be accepted before creating an account.",
        corrective_action: "Read and check the KVKK Privacy Notice consent box.",
      });
    }
    if (clientErrors.length > 0) {
      renderAlertsInto(registerAlerts, clientErrors);
      return;
    }

    registerSubmitBtn.disabled = true;
    registerSubmitBtn.textContent = "Creating Account...";
    try {
      const data = await api.post("/api/auth/register/", {
        student_number,
        full_name,
        email,
        password,
        privacy_accepted,
      });
      registerForm.reset();
      if (kvkkCheckbox) kvkkCheckbox.checked = false;
      switchTab("login");
      document.getElementById("login-email").value = data.email || email;
      document.getElementById("login-password").value = "";
      renderAlertsInto(
        loginAlerts,
        [
          {
            rule_id: "ACCOUNT_CREATED",
            message: `Student account created for ${data.full_name} (${data.student_number}). Assigned Advisor: ${data.advisor}.`,
            corrective_action: "Sign in below with your university e-mail and password.",
          },
        ],
        "success"
      );
      showToast("Student account created successfully.", "success");
    } catch (err) {
      renderAlertsInto(registerAlerts, err.errors || api.normalizeErrors(err.data, err.status));
    } finally {
      registerSubmitBtn.disabled = false;
      registerSubmitBtn.textContent = "Create Student Account";
    }
  });

  /* Prime CSRF cookie on load */
  api.ensureCsrfToken().catch(() => {});
})();

/* Session + CSRF-Protected Same-Origin API Client (NFR-04, NFR-06) */

window.ApiClient = (function () {
  let csrfToken = null;

  function readCookie(name) {
    const match = document.cookie.match(new RegExp(`(^|; )${name}=([^;]*)`));
    return match ? decodeURIComponent(match[2]) : null;
  }

  function setCsrfToken(token) {
    if (token) csrfToken = token;
  }

  async function ensureCsrfToken() {
    if (csrfToken) return csrfToken;
    const cookieToken = readCookie("csrftoken");
    if (cookieToken) {
      csrfToken = cookieToken;
      return csrfToken;
    }
    const res = await fetch("/api/auth/csrf/", {
      method: "GET",
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    });
    if (res.ok) {
      const data = await res.json();
      if (data && data.csrf_token) {
        csrfToken = data.csrf_token;
      }
    }
    return csrfToken || readCookie("csrftoken") || "";
  }

  /* Normalize DRF field errors or WorkflowError dicts into NFR-06 issue array */
  function normalizeErrors(data, statusCode) {
    if (!data) {
      return [
        {
          rule_id: `HTTP-${statusCode || 500}`,
          message: "An unexpected server error occurred.",
          corrective_action: "Refresh the page and try again.",
        },
      ];
    }
    if (typeof data === "string") {
      return [
        {
          rule_id: `HTTP-${statusCode || 400}`,
          message: data,
          corrective_action: "Review your input and try again.",
        },
      ];
    }
    if (data.rule_id && data.message) {
      return [data];
    }
    if (Array.isArray(data.errors) && data.errors.length > 0) {
      return data.errors;
    }
    if (typeof data === "object") {
      const list = [];
      Object.entries(data).forEach(([field, val]) => {
        if (val && typeof val === "object" && !Array.isArray(val) && val.rule_id && val.message) {
          list.push(val);
        } else if (Array.isArray(val)) {
          val.forEach((item) => {
            if (item && typeof item === "object" && item.rule_id && item.message) {
              list.push(item);
            } else {
              const label = field.replace(/_/g, " ");
              list.push({
                rule_id: "INVALID_INPUT",
                message: `${label}: ${String(item)}`,
                corrective_action: `Correct the ${label} field and try again.`,
              });
            }
          });
        } else if (typeof val === "string") {
          list.push({
            rule_id: statusCode === 403 ? "NFR-03" : "INVALID_INPUT",
            message: val,
            corrective_action: "Review the message and retry.",
          });
        }
      });
      if (list.length > 0) return list;
    }
    return [
      {
        rule_id: `HTTP-${statusCode || 400}`,
        message: "Request could not be completed.",
        corrective_action: "Check your input and try again.",
      },
    ];
  }

  async function request(method, path, body = null) {
    const upper = method.toUpperCase();
    const headers = { Accept: "application/json" };
    const options = {
      method: upper,
      credentials: "same-origin",
      headers,
    };

    if (upper !== "GET" && upper !== "HEAD") {
      const token = await ensureCsrfToken();
      if (token) {
        headers["X-CSRFToken"] = token;
      }
      headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body === null ? {} : body);
    }

    const response = await fetch(path, options);
    let data = null;
    try {
      const text = await response.text();
      data = text ? JSON.parse(text) : null;
    } catch (_err) {
      data = null;
    }

    if (data && data.csrf_token) {
      setCsrfToken(data.csrf_token);
    }

    if (!response.ok) {
      const errors = normalizeErrors(data, response.status);
      const err = new Error(errors[0]?.message || `Request failed (${response.status})`);
      err.status = response.status;
      err.data = data;
      err.errors = errors;
      throw err;
    }

    return data;
  }

  return {
    setCsrfToken,
    ensureCsrfToken,
    normalizeErrors,
    get: (path) => request("GET", path),
    post: (path, body) => request("POST", path, body),
  };
})();

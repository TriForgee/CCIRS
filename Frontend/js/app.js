/* =========================================================
   CCIRS — Campus Complaint & Issue Reporting System
   Team TriForge | Application behaviour (forms + widgets)
   ---------------------------------------------------------
   Loaded on every page that has a form, dropdown, password
   toggle or character counter. script.js handles the site
   chrome (navigation, header, year). This file handles data.

   Validation here is a convenience for the user only; the
   backend must validate everything again, since the browser
   can be bypassed. All DOM access is null-guarded.
   ========================================================= */

(function () {
  "use strict";

  /* ---------- Configuration (shared lists) ---------- */
  var CATEGORIES = [
    "IT_Network",
    "Electrical",
    "Plumbing_Water",
    "Classroom_Equipment",
    "Facilities_Infrastructure",
    "Cleanliness_Sanitation",
    "Safety_Security",
    "Transport",
  ];
  var DEPARTMENTS = [
    "Maintenance",
    "Administration",
    "Transport",
    "IT Services",
    "Student Affairs",
  ];
  var STUDENT_DEPARTMENTS = [
    "Computer Software Engineering",
    "Computer Science",
    "Telecommunication",
    "Electric Engineering",
    "Civic Engineering",
    "NSH",
    "Artifical Intelligent",
  ];
  var STATUSES = ["Pending", "In Progress", "Resolved"];

  /* ---------- API Config ---------- */

  var API_BASE =
    window.CCIRS_API_BASE_URL ||
    (function () {
      var hostname = window.location.hostname;

      if (hostname === "localhost" || hostname === "127.0.0.1") {
        return window.location.protocol + "//" + hostname + ":8000";
      }

      return "https://ccirs-backend.vercel.app";
    })();

  function getPageRole() {
    var page = document.body ? document.body.getAttribute("data-page") : "";
    if (page === "admin-dashboard") return "admin";
    if (page === "student-dashboard" || page === "complaint") return "student";
    if (page === "login") {
      var loginForm = document.getElementById("login-form");
      if (loginForm && loginForm.dataset.role === "admin") return "admin";
    }
    return "student";
  }

  function tokenStorageKey(role) {
    return (role || getPageRole()) === "admin"
      ? "ccirs_token_admin"
      : "ccirs_token_student";
  }

  function getToken(role) {
    return localStorage.getItem(tokenStorageKey(role));
  }

  function setToken(token, role) {
    var targetRole = role || getPageRole();
    localStorage.setItem(tokenStorageKey(targetRole), token);
    localStorage.removeItem("ccirs_token");
    localStorage.removeItem("ccirs_role");
  }

  function clearToken(role) {
    localStorage.removeItem(tokenStorageKey(role));
    localStorage.removeItem("ccirs_token");
    localStorage.removeItem("ccirs_role");
  }

  function initLogoutLinks() {
    document.querySelectorAll(".nav-actions a").forEach(function (link) {
      if (link.textContent.trim().toLowerCase() === "log out") {
        link.addEventListener("click", function () {
          clearToken(getPageRole());
        });
      }
    });
  }

  /* ---------- Validators ---------- */
  var Patterns = {
    email: /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/,
    studentId: /^[A-Za-z0-9-]{3,20}$/,
  };

  var Check = {
    required: function (label) {
      return function (value) {
        return value.trim() === "" ? label + " is required." : "";
      };
    },
    minLength: function (label, min) {
      return function (value) {
        return value.trim().length < min
          ? label + " must be at least " + min + " characters."
          : "";
      };
    },
    maxLength: function (label, max) {
      return function (value) {
        return value.trim().length > max
          ? label + " must be at most " + max + " characters."
          : "";
      };
    },
    pattern: function (regex, message) {
      return function (value) {
        return regex.test(value.trim()) ? "" : message;
      };
    },
    matches: function (otherId, message) {
      return function (value) {
        var other = document.getElementById(otherId);
        return other && value === other.value ? "" : message;
      };
    },
    strongPassword: function (value) {
      if (value.length < 8) return "Password must be at least 8 characters.";
      if (!/[A-Za-z]/.test(value) || !/\d/.test(value)) {
        return "Password must include at least one letter and one number.";
      }
      return "";
    },
  };

  /* ---------- Field errors ---------- */
  function setFieldError(input, message) {
    if (!input) return;
    var error = document.getElementById(input.id + "-error");
    input.setAttribute("aria-invalid", "true");
    if (error) {
      error.textContent = message;
      error.hidden = false;
    }
  }

  function clearFieldError(input) {
    if (!input) return;
    var error = document.getElementById(input.id + "-error");
    input.removeAttribute("aria-invalid");
    if (error) {
      error.textContent = "";
      error.hidden = true;
    }
  }

  function runChecks(input, checks) {
    if (!input) return true;
    for (var i = 0; i < checks.length; i++) {
      var message = checks[i](input.value);
      if (message) {
        setFieldError(input, message);
        return false;
      }
    }
    clearFieldError(input);
    return true;
  }

  function validateForm(rules) {
    var firstInvalid = null;
    Object.keys(rules).forEach(function (id) {
      var input = document.getElementById(id);
      if (!input) return;
      if (!runChecks(input, rules[id]) && !firstInvalid) firstInvalid = input;
    });
    if (firstInvalid) firstInvalid.focus();
    return !firstInvalid;
  }

  // Re-check a field on every keystroke once it has shown an error.
  function liveValidate(rules) {
    Object.keys(rules).forEach(function (id) {
      var input = document.getElementById(id);
      if (!input) return;
      var recheck = function () {
        if (input.hasAttribute("aria-invalid")) runChecks(input, rules[id]);
      };
      input.addEventListener("input", recheck);
      input.addEventListener("change", recheck);
    });
  }

  /* ---------- Alerts ---------- */
  function showAlert(box, type, message) {
    if (!box) return;
    box.className = "alert alert-" + type;
    box.textContent = message; // textContent, never innerHTML (XSS-safe)
    box.hidden = false;
    box.scrollIntoView({ block: "nearest" });
  }

  function hideAlert(box) {
    if (!box) return;
    box.hidden = true;
    box.textContent = "";
  }

  /* ---------- Loading button ---------- */
  function setLoading(button, isLoading, loadingText) {
    if (!button) return;
    if (isLoading) {
      button.dataset.label = button.textContent;
      button.textContent = loadingText || "Please wait...";
      button.disabled = true;
      button.classList.add("is-loading");
      button.setAttribute("aria-busy", "true");
    } else {
      if (button.dataset.label) button.textContent = button.dataset.label;
      button.disabled = false;
      button.classList.remove("is-loading");
      button.removeAttribute("aria-busy");
    }
  }

  // Placeholder for the real server call (connected in a later phase).
  function fakeRequest(ms) {
    return new Promise(function (resolve) {
      setTimeout(resolve, ms || 700);
    });
  }

  /* ---------- Widgets ---------- */
  function fillSelect(select, items, placeholderText) {
    if (!select || !Array.isArray(items)) return;
    var first = document.createElement("option");
    first.value = "";
    first.textContent = placeholderText;
    select.append(first);
    items.forEach(function (item) {
      var option = document.createElement("option");
      option.value = item;
      option.textContent = item;
      select.append(option);
    });
  }

  function initSelects() {
    var lists = {
      categories: CATEGORIES,
      departments: DEPARTMENTS,
      studentDepartments: STUDENT_DEPARTMENTS,
      statuses: STATUSES,
    };
    document
      .querySelectorAll("select[data-options]")
      .forEach(function (select) {
        var items = lists[select.dataset.options];
        if (!items) return;
        fillSelect(select, items, select.dataset.placeholder || "Select");
      });
  }

  function initPasswordToggles() {
    document
      .querySelectorAll("[data-toggle-password]")
      .forEach(function (button) {
        var input = document.getElementById(button.dataset.togglePassword);
        if (!input) return;
        button.setAttribute("aria-pressed", "false");
        button.addEventListener("click", function () {
          var reveal = input.type === "password";
          input.type = reveal ? "text" : "password";
          button.textContent = reveal ? "Hide" : "Show";
          button.setAttribute("aria-pressed", String(reveal));
        });
        if (input.form) {
          input.form.addEventListener("reset", function () {
            input.type = "password";
            button.textContent = "Show";
            button.setAttribute("aria-pressed", "false");
          });
        }
      });
  }

  function initCharCounters() {
    document.querySelectorAll("[data-counter]").forEach(function (area) {
      var output = document.getElementById(area.dataset.counter);
      if (!output) return;
      var update = function () {
        output.textContent = area.value.length + " / " + area.maxLength;
      };
      area.addEventListener("input", update);
      if (area.form)
        area.form.addEventListener("reset", function () {
          setTimeout(update, 0);
        });
      update();
    });
  }

  /* ---------- Generic form handler ---------- */
  // Wires validation + fake submit to a form. `successMessage` shows after a
  // valid submit; `resetOnSuccess` clears the form (used by signup/complaint).
  function handleForm(
    formId,
    rules,
    loadingText,
    successMessage,
    resetOnSuccess,
    successUrl,
  ) {
    var form = document.getElementById(formId);
    if (!form) return;
    var alertBox = document.getElementById("form-alert");
    var submitButton = document.getElementById("submit-btn");

    liveValidate(rules);

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      hideAlert(alertBox);

      if (!validateForm(rules)) {
        showAlert(
          alertBox,
          "error",
          "Please fix the highlighted fields and try again.",
        );
        return;
      }

      setLoading(submitButton, true, loadingText);
      fakeRequest().then(function () {
        setLoading(submitButton, false);
        showAlert(alertBox, "success", successMessage);
        if (resetOnSuccess) form.reset();
        if (successUrl) {
          setTimeout(function () {
            window.location.href = successUrl;
          }, 250);
        }
      });
    });
  }

  function formatDate(value) {
    if (!value) return "Unknown";
    var date = new Date(value);
    return isNaN(date.getTime())
      ? value
      : date.toLocaleDateString("en-GB", {
          day: "2-digit",
          month: "short",
          year: "numeric",
        });
  }

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  function authHeaders(token) {
    return token
      ? {
          "Content-Type": "application/json",
          Authorization: "Bearer " + token,
        }
      : { "Content-Type": "application/json" };
  }

  function apiFetch(path, options) {
    var requestOptions = options ? Object.assign({}, options) : {};
    requestOptions.headers = Object.assign(
      {},
      { "Content-Type": "application/json" },
      requestOptions.headers || {},
    );

    return fetch(path, requestOptions)
      .then(function (response) {
        return response
          .text()
          .then(function (text) {
            var data = null;
            try {
              data = text ? JSON.parse(text) : null;
            } catch (_error) {
              data = { detail: "The server returned an invalid response." };
            }
            if (
              response.status === 401 &&
              path.indexOf("/auth/login") === -1
            ) {
              var role = getPageRole();
              clearToken(role);
              window.setTimeout(function () {
                window.location.href =
                  role === "admin" ? "admin-login.html" : "login.html";
              }, 50);
            }
            return {
              ok: response.ok,
              status: response.status,
              data: data,
              detail: data && data.detail,
              json: function () {
                return Promise.resolve(data);
              },
            };
          });
      });
  }

  function initStudentDashboard() {
    var table = document.querySelector(".data-table");
    var token = getToken("student");
    if (!token) {
      window.location.href = "login.html";
      return;
    }
    if (!table) return;

    var tbody = table.querySelector("tbody");
    var dashboardAlert = document.getElementById("dashboard-alert");
    var editCard = document.getElementById("edit-complaint-card");
    var editForm = document.getElementById("edit-complaint-form");
    var editLabel = document.getElementById("edit-complaint-label");
    var editCategory = document.getElementById("edit-category");
    var editDescription = document.getElementById("edit-description");
    var editCounter = document.getElementById("edit-description-count");
    var editSubmitBtn = document.getElementById("edit-submit-btn");
    var editCancelBtn = document.getElementById("edit-cancel-btn");
    var complaints = [];
    var editingId = null;

    var editRules = {
      "edit-category": [Check.required("Category")],
      "edit-description": [
        Check.required("Description"),
        Check.minLength("Description", 10),
        Check.maxLength("Description", 500),
      ],
    };

    if (editForm) {
      liveValidate(editRules);
    }

    function closeEditCard() {
      editingId = null;
      if (editCard) editCard.hidden = true;
      if (editForm) editForm.reset();
      clearFieldError(editCategory);
      clearFieldError(editDescription);
      if (editCounter) editCounter.textContent = "0 / 500";
    }

    function openEditCard(complaint) {
      if (!editCard || !editCategory || !editDescription) return;
      editingId = complaint.id;
      if (editLabel) editLabel.textContent = "#" + complaint.id;
      editCategory.value = complaint.category;
      editDescription.value = complaint.description;
      if (editCounter) {
        editCounter.textContent =
          editDescription.value.length + " / " + editDescription.maxLength;
      }
      clearFieldError(editCategory);
      clearFieldError(editDescription);
      hideAlert(dashboardAlert);
      editCard.hidden = false;
      editCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
      editCategory.focus();
    }

    function handleAuthExpired() {
      clearToken("student");
      window.location.href = "login.html";
    }

    function renderComplaints() {
      if (!complaints.length) {
        tbody.innerHTML =
          '<tr><td colspan="6">No complaints submitted yet.</td></tr>';
        return;
      }

      tbody.innerHTML = complaints
        .map(function (complaint) {
          var statusClass =
            complaint.status === "Resolved"
              ? "status-resolved"
              : complaint.status === "In Progress"
                ? "status-progress"
                : "status-pending";
          var actionsHtml =
            complaint.status === "Pending"
              ? '<div class="cell-actions">' +
                '<button class="btn btn-secondary btn-sm" type="button" data-action="edit" data-complaint-id="' +
                escapeHtml(complaint.id) +
                '">Edit</button>' +
                '<button class="btn btn-danger btn-sm" type="button" data-action="delete" data-complaint-id="' +
                escapeHtml(complaint.id) +
                '">Delete</button>' +
                "</div>"
              : '<span class="muted">&mdash;</span>';

          return (
            "<tr>" +
            '<th scope="row" data-label="ID">#' +
            escapeHtml(complaint.id) +
            "</th>" +
            '<td data-label="Category">' +
            escapeHtml(complaint.category) +
            "</td>" +
            '<td data-label="Description">' +
            escapeHtml(complaint.description) +
            "</td>" +
            '<td data-label="Date">' +
            escapeHtml(formatDate(complaint.created_at)) +
            "</td>" +
            '<td data-label="Status"><span class="status ' +
            statusClass +
            '">' +
            escapeHtml(complaint.status) +
            "</span></td>" +
            '<td data-label="Actions">' +
            actionsHtml +
            "</td>" +
            "</tr>"
          );
        })
        .join("");
    }

    if (editCancelBtn) {
      editCancelBtn.addEventListener("click", closeEditCard);
    }

    if (editForm) {
      editForm.addEventListener("submit", function (event) {
        event.preventDefault();
        hideAlert(dashboardAlert);
        if (editingId === null) return;

        if (!validateForm(editRules)) {
          showAlert(
            dashboardAlert,
            "error",
            "Please fix the highlighted fields and try again.",
          );
          return;
        }

        var currentId = editingId;
        var body = {
          category: editCategory.value,
          description: editDescription.value.trim(),
        };

        setLoading(editSubmitBtn, true, "Saving...");

        apiFetch(API_BASE + "/complaints/" + currentId, {
          method: "PUT",
          headers: authHeaders(token),
          body: JSON.stringify(body),
        })
          .then(function (response) {
            return response.json().then(function (data) {
              return { status: response.status, data: data };
            });
          })
          .then(function (result) {
            setLoading(editSubmitBtn, false);

            if (result.status === 401) {
              handleAuthExpired();
              return;
            }

            if (result.status === 200) {
              var item = complaints.find(function (c) {
                return c.id === currentId;
              });
              if (item) {
                item.category = body.category;
                item.description = body.description;
              }
              closeEditCard();
              renderComplaints();
              showAlert(
                dashboardAlert,
                "success",
                "Complaint #" + currentId + " updated successfully.",
              );
            } else {
              showAlert(
                dashboardAlert,
                "error",
                result.data.detail || "Could not update complaint.",
              );
            }
          })
          .catch(function () {
            setLoading(editSubmitBtn, false);
            showAlert(
              dashboardAlert,
              "error",
              "Could not connect to the server.",
            );
          });
      });
    }

    tbody.addEventListener("click", function (event) {
      var button = event.target.closest("button[data-action]");
      if (!button) return;

      var action = button.getAttribute("data-action");
      var complaintId = Number(button.getAttribute("data-complaint-id"));
      var complaint = complaints.find(function (item) {
        return item.id === complaintId;
      });
      if (!complaint) return;

      if (action === "edit") {
        openEditCard(complaint);
        return;
      }

      if (action === "delete") {
        if (
          !window.confirm(
            "Are you sure you want to delete complaint #" + complaint.id + "?",
          )
        ) {
          return;
        }

        hideAlert(dashboardAlert);
        button.disabled = true;
        button.textContent = "Deleting...";

        apiFetch(API_BASE + "/complaints/" + complaint.id, {
          method: "DELETE",
          headers: authHeaders(token),
        })
          .then(function (response) {
            return response.json().then(function (data) {
              return { status: response.status, data: data };
            });
          })
          .then(function (result) {
            if (result.status === 401) {
              handleAuthExpired();
              return;
            }

            if (result.status === 200) {
              complaints = complaints.filter(function (item) {
                return item.id !== complaint.id;
              });
              if (editingId === complaint.id) {
                closeEditCard();
              }
              renderComplaints();
              showAlert(
                dashboardAlert,
                "success",
                "Complaint #" + complaint.id + " deleted successfully.",
              );
            } else {
              button.disabled = false;
              button.textContent = "Delete";
              showAlert(
                dashboardAlert,
                "error",
                result.data.detail || "Could not delete complaint.",
              );
            }
          })
          .catch(function () {
            button.disabled = false;
            button.textContent = "Delete";
            showAlert(
              dashboardAlert,
              "error",
              "Could not connect to the server.",
            );
          });
      }
    });

    apiFetch(API_BASE + "/complaints/me", { headers: authHeaders(token) })
      .then(function (response) {
        return response.json().then(function (data) {
          return { status: response.status, data: data };
        });
      })
      .then(function (result) {
        if (result.status === 401) {
          handleAuthExpired();
          return;
        }
        if (result.status !== 200) {
          if (tbody) {
            tbody.innerHTML =
              '<tr><td colspan="6">Could not load complaints.</td></tr>';
          }
          return;
        }

        var sampleAlert = document.querySelector(".dash-main .alert-info");
        if (sampleAlert) sampleAlert.hidden = true;

        complaints = result.data;
        renderComplaints();
      })
      .catch(function () {
        if (tbody) {
          tbody.innerHTML =
            '<tr><td colspan="6">Could not connect to the server.</td></tr>';
        }
      });
  }

  function initAdminDashboard() {
    var table = document.querySelector(".data-table");
    var token = getToken("admin");
    if (!table || !token) {
      window.location.href = "admin-login.html";
      return;
    }

    var tbody = table.querySelector("tbody");
    var filters = document.querySelector(".filters");
    var search = document.getElementById("f-search");
    var category = document.getElementById("f-category");
    var statusFilter = document.getElementById("f-status");
    var department = document.getElementById("f-department");
    var sort = document.getElementById("f-sort");
    var resultCount = document.querySelector(".result-count");
    var alertBox = document.getElementById("dashboard-alert");
    var categoryStats = document.getElementById("category-stats");
    var complaints = [];
    var requestNumber = 0;

    function getSearchFromUrl() {
      return new URLSearchParams(window.location.search).get("search") || "";
    }

    if (search) search.value = getSearchFromUrl();

    function updateSearchHistory() {
      var url = new URL(window.location.href);
      var previousSearch = url.searchParams.get("search") || "";
      var query = search.value.trim();

      if (query) {
        url.searchParams.set("search", query);
      } else {
        url.searchParams.delete("search");
      }

      var method = !previousSearch && query ? "pushState" : "replaceState";
      window.history[method](window.history.state, "", url);
    }

    function restoreSearchFromHistory() {
      if (!search) return;
      search.value = getSearchFromUrl();
      render();
    }

    function showTableMessage(message) {
      tbody.hidden = false;
      tbody.innerHTML =
        '<tr><td colspan="7">' + escapeHtml(message) + "</td></tr>";
    }

    function handleUnauthorized(status) {
      if (status !== 401) return false;
      clearToken("admin");
      window.location.href = "admin-login.html";
      return true;
    }

    function updateStats(data) {
      document.getElementById("stat-total").textContent =
        String(data.total_complaints);
      var counts = {};
      data.by_status.forEach(function (item) {
        counts[item.status] = item.count;
      });
      document.getElementById("stat-pending").textContent =
        String(counts.Pending || 0);
      document.getElementById("stat-progress").textContent =
        String(counts["In Progress"] || 0);
      document.getElementById("stat-resolved").textContent =
        String(counts.Resolved || 0);

      categoryStats.textContent = "";
      data.by_category.forEach(function (item) {
        var chip = document.createElement("li");
        chip.className = "chip";
        chip.append(document.createTextNode(item.category + " "));
        var count = document.createElement("strong");
        count.textContent = String(item.count);
        chip.append(count);
        categoryStats.append(chip);
      });
    }

    function loadStats() {
      apiFetch(API_BASE + "/admin/stats", { headers: authHeaders(token) })
        .then(function (response) {
          return response.json().then(function (data) {
            return { status: response.status, data: data };
          });
        })
        .then(function (result) {
          if (handleUnauthorized(result.status)) return;
          if (result.status !== 200) {
            showAlert(
              alertBox,
              "error",
              result.data.detail || "Could not load complaint statistics.",
            );
            return;
          }
          updateStats(result.data);
        })
        .catch(function () {
          showAlert(alertBox, "error", "Could not connect to the server.");
        });
    }

    function render() {
      var query = search ? search.value.trim().toLowerCase() : "";
      var filtered = complaints.filter(function (complaint) {
        var text =
          complaint.id +
          " " +
          complaint.student_id +
          " " +
          complaint.category +
          " " +
          complaint.description;
        return (
          (!query || text.toLowerCase().indexOf(query) !== -1) &&
          (!category ||
            !category.value ||
            complaint.category === category.value) &&
          (!statusFilter ||
            !statusFilter.value ||
            complaint.status === statusFilter.value) &&
          (!department ||
            !department.value ||
            (department.value === "Unassigned"
              ? !complaint.department
              : complaint.department === department.value))
        );
      });

      if (!filtered.length) {
        tbody.innerHTML =
          '<tr><td colspan="7">No complaints match the selected filters.</td></tr>';
      } else {
        tbody.innerHTML = filtered
          .map(function (complaint) {
            var statusClass = {
              Pending: "status-pending",
              "In Progress": "status-progress",
              Resolved: "status-resolved",
            }[complaint.status];
            var statusIndex = STATUSES.indexOf(complaint.status);
            var availableStatuses =
              statusIndex < 0
                ? [complaint.status]
                : STATUSES.slice(statusIndex);
            return (
              '<tr data-complaint-id="' +
              complaint.id +
              '">' +
              '<th scope="row" data-label="ID">#' +
              escapeHtml(complaint.id) +
              "</th>" +
              '<td data-label="Student ID">' +
              escapeHtml(complaint.student_id || "") +
              "</td>" +
              '<td data-label="Category">' +
              escapeHtml(complaint.category) +
              "</td>" +
              '<td data-label="Description">' +
              escapeHtml(complaint.description) +
              "</td>" +
              '<td data-label="Date">' +
              escapeHtml(formatDate(complaint.created_at)) +
              "</td>" +
              '<td data-label="Department"><div class="cell-actions">' +
              '<select class="status-select department-select"' +
              (complaint.status === "Resolved" ? " disabled" : "") +
              ' aria-label="Department for complaint ' +
              complaint.id +
              '">' +
              '<option value="" disabled' +
              (!complaint.department ? " selected" : "") +
              ">Unassigned</option>" +
              DEPARTMENTS.map(function (value) {
                return (
                  '<option value="' +
                  escapeHtml(value) +
                  '"' +
                  (value === complaint.department ? " selected" : "") +
                  ">" +
                  escapeHtml(value) +
                  "</option>"
                );
              }).join("") +
              "</select></div></td>" +
              '<td data-label="Status"><div class="cell-actions">' +
              '<select class="status-select ' +
              (statusClass || "") +
              '"' +
              (complaint.status === "Resolved" ? " disabled" : "") +
              ' aria-label="Status for complaint ' +
              escapeHtml(complaint.id) +
              '">' +
              availableStatuses
                .map(function (value) {
                  return (
                    '<option value="' +
                    escapeHtml(value) +
                    '"' +
                    (value === complaint.status ? " selected" : "") +
                    ">" +
                    escapeHtml(value) +
                    "</option>"
                  );
                })
                .join("") +
              "</select>" +
              (complaint.status === "Resolved"
                ? ""
                : '<button class="btn btn-secondary btn-sm" type="button" aria-label="Save changes for complaint ' +
                  complaint.id +
                  '">Save</button>') +
              "</div></td></tr>"
            );
          })
          .join("");
      }

      if (resultCount) {
        resultCount.textContent =
          "Showing " +
          filtered.length +
          " of " +
          complaints.length +
          " complaints";
      }

      tbody.querySelectorAll("tr[data-complaint-id]").forEach(function (row) {
        var button = row.querySelector("button");
        if (!button) return;
        button.addEventListener("click", function () {
          var complaintId = row.getAttribute("data-complaint-id");
          var newStatus = row.querySelector(
            ".status-select:not(.department-select)",
          ).value;
          var newDepartment = row.querySelector(".department-select").value;
          button.disabled = true;
          button.textContent = "Saving";

          var update = { status: newStatus };
          if (newDepartment) update.department = newDepartment;

          apiFetch(API_BASE + "/admin/complaints/" + complaintId, {
            method: "PATCH",
            headers: authHeaders(token),
            body: JSON.stringify(update),
          })
            .then(function (response) {
              return response.json().then(function (data) {
                return { status: response.status, data: data };
              });
            })
            .then(function (result) {
              button.disabled = false;
              button.textContent = "Save";
              if (handleUnauthorized(result.status)) return;
              if (result.status === 200) {
                var complaint = complaints.find(function (item) {
                  return String(item.id) === complaintId;
                });
                if (complaint) {
                  complaint.status = newStatus;
                  if (newDepartment) complaint.department = newDepartment;
                }
                showAlert(alertBox, "success", "Complaint updated successfully.");
                render();
                loadStats();
              } else {
                showAlert(
                  alertBox,
                  "error",
                  result.data.detail || "Could not update complaint.",
                );
              }
            })
            .catch(function () {
              button.disabled = false;
              button.textContent = "Save";
              showAlert(alertBox, "error", "Could not connect to the server.");
            });
        });
      });
    }

    function loadComplaints() {
      var currentRequest = ++requestNumber;
      var params = new URLSearchParams();
      if (category && category.value) params.set("category", category.value);
      if (statusFilter && statusFilter.value)
        params.set("status", statusFilter.value);
      if (department && department.value && department.value !== "Unassigned")
        params.set("department", department.value);
      if (sort && sort.value) params.set("sort", sort.value);

      showTableMessage("Loading complaints...");
      hideAlert(alertBox);
      var queryString = params.toString();
      if (resultCount) resultCount.textContent = "Loading complaints...";
      apiFetch(
        API_BASE +
          "/admin/complaints" +
          (queryString ? "?" + queryString : ""),
        { headers: authHeaders(token) },
      )
      .then(function (response) {
        return response.json().then(function (data) {
          return { status: response.status, data: data };
        });
      })
      .then(function (result) {
        if (currentRequest !== requestNumber) return;
        if (handleUnauthorized(result.status)) return;
        if (result.status !== 200) {
          showTableMessage("Could not load complaints.");
          showAlert(
            alertBox,
            "error",
            result.data.detail || "Could not load complaints.",
          );
          return;
        }
        complaints = result.data;
        render();
      })
      .catch(function () {
        if (currentRequest !== requestNumber) return;
        showTableMessage("Could not connect to the server.");
        showAlert(alertBox, "error", "Could not connect to the server.");
      });
    }

    if (filters) {
      filters.addEventListener("submit", function (event) {
        event.preventDefault();
      });
    }
    if (search) {
      search.addEventListener("input", function () {
        updateSearchHistory();
        render();
      });
      window.addEventListener("popstate", restoreSearchFromHistory);
    }
    [category, statusFilter, department, sort].forEach(function (control) {
      if (control) control.addEventListener("change", loadComplaints);
    });

    hideAlert(alertBox);
    loadComplaints();
    loadStats();
  }

  /* ---------- Per-page wiring ---------- */
  function initPage() {
    var page = document.body.getAttribute("data-page");

    if (page === "login") {
      var loginForm = document.getElementById("login-form");
      var role = loginForm ? loginForm.dataset.role : "student";
      var alertBox = document.getElementById("form-alert");
      var submitButton = document.getElementById("submit-btn");

      var loginRules = {
        email: [
          Check.required("Email"),
          Check.pattern(
            Patterns.email,
            "Enter a valid email address, like name@example.com.",
          ),
          Check.maxLength("Email", 254),
        ],
        password: [
          Check.required("Password"),
          Check.minLength("Password", 8),
          Check.maxLength("Password", 15),
        ],
      };

      liveValidate(loginRules);

      loginForm.addEventListener("submit", function (event) {
        event.preventDefault();
        hideAlert(alertBox);

        if (!validateForm(loginRules)) {
          showAlert(
            alertBox,
            "error",
            "Please fix the highlighted fields and try again.",
          );
          return;
        }

        setLoading(submitButton, true, "Logging in...");

        var body = {
          email: document.getElementById("email").value.trim(),
          password: document.getElementById("password").value,
        };

        apiFetch(API_BASE + "/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        })
          .then(function (res) {
            return res.json().then(function (data) {
              return { status: res.status, data: data };
            });
          })
          .then(function (result) {
            setLoading(submitButton, false);

            if (result.status === 200) {
              var actualRole = result.data.role || role;
              if (actualRole !== role) {
                showAlert(
                  alertBox,
                  "error",
                  role === "admin"
                    ? "This account is not an administrator."
                    : "This account has staff privileges. Please use admin login.",
                );
                return;
              }
              setToken(result.data.access_token, actualRole);

              showAlert(
                alertBox,
                "success",
                "Login successful! Redirecting...",
              );

              setTimeout(function () {
                if (actualRole === "admin") {
                  window.location.href = "admin-dashboard.html";
                } else {
                  window.location.href = "student-dashboard.html";
                }
              }, 800);
            } else {
              showAlert(
                alertBox,
                "error",
                result.data.detail || "Invalid email or password.",
              );
            }
          })
          .catch(function () {
            setLoading(submitButton, false);
            showAlert(
              alertBox,
              "error",
              "Could not connect to the server. Is the backend running?",
            );
          });
      });
    }

    if (page === "register") {
      var confirmInput = document.getElementById("confirm-password");
      var passwordInput = document.getElementById("password");

      var registerRules = {
        name: [
          Check.required("Full name"),
          Check.minLength("Full name", 3),
          Check.maxLength("Full name", 60),
        ],
        "student-id": [
          Check.required("Student ID"),
          Check.pattern(
            Patterns.studentId,
            "Student ID can use letters, numbers and dashes (3 to 20 characters).",
          ),
        ],
        department: [Check.required("Department")],
        email: [
          Check.required("Email"),
          Check.pattern(
            Patterns.email,
            "Enter a valid email address, like name@example.com.",
          ),
          Check.maxLength("Email", 254),
        ],
        password: [
          Check.required("Password"),
          Check.strongPassword,
          Check.maxLength("Password", 15),
        ],
        "confirm-password": [
          Check.required("Password confirmation"),
          Check.matches("password", "Passwords do not match."),
          Check.maxLength("Password confirmation", 15),
        ],
      };

      // Re-check the confirmation when the first password field changes.
      if (passwordInput && confirmInput) {
        passwordInput.addEventListener("input", function () {
          if (confirmInput.hasAttribute("aria-invalid")) {
            runChecks(confirmInput, registerRules["confirm-password"]);
          }
        });
      }

      var alertBox = document.getElementById("form-alert");
      var submitButton = document.getElementById("submit-btn");

      liveValidate(registerRules);

      document
        .getElementById("register-form")
        .addEventListener("submit", function (event) {
          event.preventDefault();
          hideAlert(alertBox);

          if (!validateForm(registerRules)) {
            showAlert(
              alertBox,
              "error",
              "Please fix the highlighted fields and try again.",
            );
            return;
          }

          setLoading(submitButton, true, "Creating account...");

          var body = {
            name: document.getElementById("name").value.trim(),
            student_id: document.getElementById("student-id").value.trim(),
            department: document.getElementById("department").value,
            email: document.getElementById("email").value.trim(),
            password: document.getElementById("password").value,
          };

          apiFetch(API_BASE + "/auth/register", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          })
            .then(function (res) {
              return res.json().then(function (data) {
                return { status: res.status, data: data };
              });
            })
            .then(function (result) {
              setLoading(submitButton, false);

              if (result.status === 201 || result.status === 200) {
                showAlert(
                  alertBox,
                  "success",
                  "Account created successfully! Please log in.",
                );
                document.getElementById("register-form").reset();

                setTimeout(function () {
                  window.location.href = "login.html";
                }, 1200);
              } else {
                showAlert(
                  alertBox,
                  "error",
                  result.data.detail || "Registration failed.",
                );
              }
            })
            .catch(function () {
              setLoading(submitButton, false);
              showAlert(
                alertBox,
                "error",
                "Could not connect to the server. Is the backend running?",
              );
            });
        });
    }

    if (page === "admin-register") {
      var adminConfirmInput = document.getElementById("confirm-password");
      var adminPasswordInput = document.getElementById("password");

      var adminRegisterRules = {
        name: [
          Check.required("Full name"),
          Check.minLength("Full name", 3),
          Check.maxLength("Full name", 60),
        ],
        "admin-code": [
          Check.required("Admin access code"),
          Check.minLength("Admin access code", 4),
        ],
        department: [Check.required("Department")],
        email: [
          Check.required("Email"),
          Check.pattern(
            Patterns.email,
            "Enter a valid email address, like name@example.com.",
          ),
          Check.maxLength("Email", 254),
        ],
        password: [
          Check.required("Password"),
          Check.strongPassword,
          Check.maxLength("Password", 15),
        ],
        "confirm-password": [
          Check.required("Password confirmation"),
          Check.matches("password", "Passwords do not match."),
          Check.maxLength("Password confirmation", 15),
        ],
      };

      if (adminPasswordInput && adminConfirmInput) {
        adminPasswordInput.addEventListener("input", function () {
          if (adminConfirmInput.hasAttribute("aria-invalid")) {
            runChecks(
              adminConfirmInput,
              adminRegisterRules["confirm-password"],
            );
          }
        });
      }

      var adminAlertBox = document.getElementById("form-alert");
      var adminSubmitButton = document.getElementById("submit-btn");

      liveValidate(adminRegisterRules);

      document
        .getElementById("admin-register-form")
        .addEventListener("submit", function (event) {
          event.preventDefault();
          hideAlert(adminAlertBox);

          if (!validateForm(adminRegisterRules)) {
            showAlert(
              adminAlertBox,
              "error",
              "Please fix the highlighted fields and try again.",
            );
            return;
          }

          setLoading(adminSubmitButton, true, "Creating account...");

          var body = {
            name: document.getElementById("name").value.trim(),
            admin_code: document.getElementById("admin-code").value.trim(),
            department: document.getElementById("department").value,
            email: document.getElementById("email").value.trim(),
            password: document.getElementById("password").value,
          };

          apiFetch(API_BASE + "/auth/admin/register", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          })
            .then(function (res) {
              return res.json().then(function (data) {
                return { status: res.status, data: data };
              });
            })
            .then(function (result) {
              setLoading(adminSubmitButton, false);

              if (result.status === 201 || result.status === 200) {
                showAlert(
                  adminAlertBox,
                  "success",
                  "Admin account created successfully! Please log in.",
                );
                document.getElementById("admin-register-form").reset();

                setTimeout(function () {
                  window.location.href = "admin-login.html";
                }, 1200);
              } else {
                showAlert(
                  adminAlertBox,
                  "error",
                  result.data.detail || "Registration failed.",
                );
              }
            })
            .catch(function () {
              setLoading(adminSubmitButton, false);
              showAlert(
                adminAlertBox,
                "error",
                "Could not connect to the server. Is the backend running?",
              );
            });
        });
    }

    if (page === "complaint") {
      var alertBox = document.getElementById("form-alert");
      var submitButton = document.getElementById("submit-btn");
      var categorySelect = document.getElementById("category");
      var descriptionInput = document.getElementById("description");
      var suggestButton = document.getElementById("suggest-category-btn");
      var suggestionResult = document.getElementById("category-suggestion-result");
      var suggestionText = document.getElementById("category-suggestion-text");
      var applySuggestionButton = document.getElementById("apply-category-suggestion");
      var suggestedCategory = null;

      var complaintRules = {
        category: [Check.required("Category")],
        description: [
          Check.required("Description"),
          Check.minLength("Description", 10),
          Check.maxLength("Description", 500),
        ],
      };

      liveValidate(complaintRules);

      if (suggestButton) {
        suggestButton.addEventListener("click", function () {
          hideAlert(alertBox);
          var description = descriptionInput.value.trim();
          var token = getToken("student");

          if (!token) {
            showAlert(alertBox, "error", "Please log in first.");
            window.setTimeout(function () {
              window.location.href = "login.html";
            }, 1000);
            return;
          }
          if (description.length < 10 || description.length > 500) {
            showAlert(
              alertBox,
              "error",
              "Enter a description between 10 and 500 characters before asking for a suggestion."
            );
            descriptionInput.focus();
            return;
          }

          setLoading(suggestButton, true, "Suggesting...");
          if (suggestionResult) suggestionResult.hidden = true;
          apiFetch(API_BASE + "/predict-category", {
            method: "POST",
            headers: authHeaders(token),
            body: JSON.stringify({ description: description }),
          })
            .then(function (response) {
              return response.json().then(function (data) {
                return { status: response.status, data: data };
              });
            })
            .then(function (result) {
              setLoading(suggestButton, false);
              if (result.status === 200) {
                suggestedCategory = result.data.suggested_category;
                var confidence = Math.round(result.data.confidence * 100);
                suggestionText.textContent =
                  "AI suggests " + suggestedCategory.replace(/_/g, " ") +
                  " (" + confidence + "% confidence).";
                suggestionResult.hidden = false;
                return;
              }
              if (result.status === 401) return;
              showAlert(
                alertBox,
                "error",
                result.data.detail || "Could not get an AI category suggestion."
              );
            })
            .catch(function () {
              setLoading(suggestButton, false);
              showAlert(alertBox, "error", "Could not connect to the server.");
            });
        });
      }

      if (applySuggestionButton) {
        applySuggestionButton.addEventListener("click", function () {
          if (!suggestedCategory) return;
          categorySelect.value = suggestedCategory;
          clearFieldError(categorySelect);
          suggestionResult.hidden = true;
        });
      }

      document
        .getElementById("complaint-form")
        .addEventListener("submit", function (event) {
          event.preventDefault();
          hideAlert(alertBox);

          if (!validateForm(complaintRules)) {
            showAlert(
              alertBox,
              "error",
              "Please fix the highlighted fields and try again.",
            );
            return;
          }

          var token = getToken("student");
          if (!token) {
            showAlert(alertBox, "error", "Please log in first.");
            setTimeout(function () {
              window.location.href = "login.html";
            }, 1000);
            return;
          }

          setLoading(submitButton, true, "Submitting...");

          var body = {
            category: document.getElementById("category").value,
            description: document.getElementById("description").value.trim(),
          };

          apiFetch(API_BASE + "/complaints", {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              Authorization: "Bearer " + token,
            },
            body: JSON.stringify(body),
          })
            .then(function (result) {
              if (result.status === 201 || result.status === 200) {
                showAlert(
                  alertBox,
                  "success",
                  "Complaint submitted successfully!",
                );

                document.getElementById("complaint-form").reset();

                var counter = document.getElementById("description-count");
                if (counter) counter.textContent = "0 / 500";

                setTimeout(function () {
                  window.location.href = "student-dashboard.html";
                }, 1000);
              } else if (result.status === 401) {
                setLoading(submitButton, false);
                showAlert(
                  alertBox,
                  "error",
                  "Session expired. Please log in again.",
                );
                clearToken("student");
                setTimeout(function () {
                  window.location.href = "login.html";
                }, 1200);
              } else {
                setLoading(submitButton, false);
                showAlert(
                  alertBox,
                  "error",
                  result.data.detail || "Failed to submit complaint.",
                );
              }
            })
            .catch(function () {
              setLoading(submitButton, false);
              showAlert(
                alertBox,
                "error",
                "Could not connect to the server. Is the backend running?",
              );
            });
        });
    }

    if (page === "admin-dashboard") {
      initAdminDashboard();
    }

    if (page === "student-dashboard") {
      initStudentDashboard();
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    initSelects();
    initPasswordToggles();
    initCharCounters();
    initLogoutLinks();
    initPage();
  });
})();

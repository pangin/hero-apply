// 신청 관리 화면. 운영자 전용 API에서 목록을 받아 그리고, 상태 변경·수정·삭제를 처리한다.
// 페이지를 다시 불러오지 않고 바뀐 부분만 다시 그린다.
//
// 신청자가 적어 낸 값(이름, 이메일, 주소)은 반드시 textContent로 넣는다. HTML로 해석되게 넣으면
// 신청서에 태그를 적어 넣는 것만으로 운영자의 브라우저에서 스크립트가 실행된다.

const root = document.getElementById("manage");
const listUrl = root.dataset.listUrl;
const countsUrl = root.dataset.countsUrl;
const exportUrl = root.dataset.exportUrl;
const pageSize = Number(root.dataset.pageSize);

const notice = document.getElementById("manage-notice");
const noticeText = document.getElementById("manage-notice-text");
const noticeLink = document.getElementById("manage-notice-link");
const errorBox = document.getElementById("manage-error");
const tabs = document.getElementById("status-tabs");
const searchForm = document.getElementById("search-form");
const summary = document.getElementById("list-summary");
const listRegion = document.getElementById("list-region");
const rows = document.getElementById("application-rows");
const rowTemplate = document.getElementById("row-template");
const emptyMessage = document.getElementById("list-empty");
const pagination = document.getElementById("pagination");
const pageStatus = document.getElementById("page-status");
const previousButton = document.getElementById("page-previous");
const nextButton = document.getElementById("page-next");
const editDialog = document.getElementById("edit-dialog");
const editForm = document.getElementById("edit-form");
const editError = document.getElementById("edit-error");
const saveButton = document.getElementById("edit-save");
const deleteDialog = document.getElementById("delete-dialog");
const deleteButton = document.getElementById("delete-confirm");
const exportButton = document.getElementById("export-button");

// 지금 보고 있는 조건
const view = { status: "", search: "", page: 1 };
// 화면에 그려 둔 신청(id → 신청). 수정·삭제 대화상자를 열 때 여기서 꺼낸다.
const shown = new Map();
// 가장 최근에 보낸 요청의 번호. 탭을 빠르게 바꿔 누르면 응답이 보낸 순서와 다르게 도착할 수 있어서,
// 마지막 요청의 응답만 화면에 반영한다.
let latestList = 0;
let latestCounts = 0;

// ---------- API ----------

class ApiError extends Error {
  constructor(status, body) {
    super(`API가 ${status}로 답했다`);
    this.status = status;
    this.body = body;
  }
}

function csrfToken() {
  const match = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

function detailUrl(id) {
  return `${listUrl}${id}/`;
}

// 성공하면 응답 본문을 돌려주고, 실패하면 ApiError를 던진다. 연결 자체가 안 되면 fetch의 오류가 그대로 나간다.
async function api(url, { method = "GET", body } = {}) {
  const headers = {};
  // 로그인 세션으로 인증하므로, 조회가 아닌 요청에는 CSRF 토큰을 함께 보내야 한다.
  if (method !== "GET") {
    headers["X-CSRFToken"] = csrfToken();
  }
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  const response = await fetch(url, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  // 삭제의 응답(204)처럼 본문이 없을 때는 null이 된다.
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(response.status, data);
  }
  return data;
}

// 실패한 이유를 운영자가 읽을 문장으로 바꾼다. 입력이 잘못된 경우(400)는 서버가 준 문장을 그대로 쓴다.
function explain(error, fallback) {
  if (!(error instanceof ApiError)) {
    return "서버에 연결하지 못했습니다. 네트워크를 확인한 뒤 다시 시도해 주세요.";
  }
  if (error.status === 403) {
    return "로그인이 풀렸거나 권한이 없습니다. 페이지를 새로 고쳐 다시 로그인해 주세요.";
  }
  if (error.status === 400 && error.body) {
    return Object.values(error.body).flat().join(" ");
  }
  return fallback;
}

// ---------- 처리 결과 알림 ----------

// 알림 끝에 링크를 붙일 수 있다({ text, href }). 내보낸 시트를 바로 열 때 쓴다.
function showNotice(text, link = null) {
  errorBox.hidden = true;
  noticeText.textContent = text;
  noticeLink.hidden = link === null;
  if (link) {
    noticeLink.textContent = link.text;
    noticeLink.href = link.href;
  }
  notice.hidden = false;
}

function showError(text) {
  notice.hidden = true;
  errorBox.textContent = text;
  errorBox.hidden = false;
}

function clearMessages() {
  notice.hidden = true;
  errorBox.hidden = true;
}

// ---------- 목록 ----------

// API는 시각을 한국 시간으로 "2026-11-30T17:20:11.123456+09:00"처럼 준다. 분까지만 보여 준다.
function formatMoment(value) {
  return value ? value.slice(0, 16).replace("T", " ") : "";
}

// 화면의 한 자리에 들어갈 글자. 대부분은 API가 준 값 그대로다.
function textFor(application, key) {
  if (key === "created_at" || key === "privacy_agreed_at") {
    return formatMoment(application[key]);
  }
  if (key === "reminder") {
    return application.reminder_sent_at
      ? `${formatMoment(application.reminder_sent_at)}에 보냄`
      : "아직 보내지 않음";
  }
  // 목록에는 접수한 날짜만 보여 준다. 시각은 수정 대화상자에서 볼 수 있다.
  if (key === "created_date") {
    return application.created_at.slice(0, 10);
  }
  if (key === "full_address") {
    return [`(${application.postal_code})`, application.address, application.address_detail]
      .filter(Boolean)
      .join(" ");
  }
  return application[key] ?? "";
}

function fillRow(row, application) {
  row.dataset.id = application.id;
  for (const cell of row.querySelectorAll("[data-cell]")) {
    cell.textContent = textFor(application, cell.dataset.cell);
  }
  // 뱃지의 색은 상태값을 소문자로 바꾼 클래스가 정한다(badge.css).
  row.querySelector(".badge").className = `badge badge--${application.status.toLowerCase()}`;
  // 줄마다 같은 글자의 버튼이 있으므로, 화면 낭독기가 누구의 신청인지 읽도록 이름을 붙인다.
  const select = row.querySelector('[data-action="status"]');
  select.value = application.status;
  select.setAttribute("aria-label", `${application.name} 님 신청의 처리 상태`);
  row
    .querySelector('[data-action="edit"]')
    .setAttribute("aria-label", `${application.name} 님 신청 수정`);
  row
    .querySelector('[data-action="delete"]')
    .setAttribute("aria-label", `${application.name} 님 신청 삭제`);
}

// 버튼을 disabled로 바꾸면 방금 누른 버튼에서 포커스가 사라져, 키보드 사용자가 처음부터 다시
// 이동해야 한다. 그래서 누를 수 없다는 것만 표시하고, 누른 것은 아래 movePage()가 무시한다.
function setAvailable(button, available) {
  button.setAttribute("aria-disabled", String(!available));
}

function renderList(page) {
  shown.clear();
  const fragment = document.createDocumentFragment();
  for (const application of page.results) {
    shown.set(String(application.id), application);
    const row = rowTemplate.content.firstElementChild.cloneNode(true);
    fillRow(row, application);
    fragment.append(row);
  }
  rows.replaceChildren(fragment);

  emptyMessage.hidden = page.count > 0;
  emptyMessage.textContent =
    view.status || view.search ? "조건에 맞는 신청이 없습니다." : "아직 들어온 신청이 없습니다.";
  summary.textContent = `${page.count}건`;

  const lastPage = Math.max(1, Math.ceil(page.count / pageSize));
  pagination.hidden = lastPage === 1;
  pageStatus.textContent = `${view.page} / ${lastPage}쪽`;
  setAvailable(previousButton, page.previous !== null);
  setAvailable(nextButton, page.next !== null);
}

async function loadList() {
  const ticket = ++latestList;
  listRegion.setAttribute("aria-busy", "true");
  const query = new URLSearchParams({ page: view.page });
  if (view.status) {
    query.set("status", view.status);
  }
  if (view.search) {
    query.set("search", view.search);
  }
  try {
    const page = await api(`${listUrl}?${query}`);
    if (ticket === latestList) {
      renderList(page);
    }
  } catch (error) {
    if (ticket !== latestList) {
      return;
    }
    // 마지막 쪽에 하나 남은 신청을 지우면 그 쪽이 없어진다. 한 쪽 앞으로 가서 다시 불러온다.
    if (error instanceof ApiError && error.status === 404 && view.page > 1) {
      view.page -= 1;
      await loadList();
      return;
    }
    // 받아 오지 못했으면 이전 목록을 지운다. 남겨 두면 방금 고른 탭이나 검색어와 맞지 않는
    // 예전 결과가 그 조건의 결과처럼 보인다.
    renderList({ count: 0, results: [], previous: null, next: null });
    summary.textContent = "";
    emptyMessage.hidden = true;
    showError(explain(error, "신청 목록을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요."));
  } finally {
    if (ticket === latestList) {
      listRegion.setAttribute("aria-busy", "false");
    }
  }
}

// 탭 옆의 건수. 검색어가 있으면 그 결과 안에서 센 값이다.
async function loadCounts() {
  const ticket = ++latestCounts;
  const query = new URLSearchParams();
  if (view.search) {
    query.set("search", view.search);
  }
  let counts = {};
  try {
    counts = await api(`${countsUrl}?${query}`);
  } catch {
    // 건수는 보조 정보다. 불러오지 못하면 비워 두고, 실패 안내는 목록 쪽이 한다.
  }
  if (ticket !== latestCounts) {
    return;
  }
  const values = Object.values(counts);
  for (const slot of tabs.querySelectorAll("[data-count]")) {
    const status = slot.dataset.count;
    const count = status === "" ? values.reduce((sum, value) => sum + value, 0) : counts[status];
    slot.textContent = values.length > 0 ? (count ?? 0) : "";
  }
}

function refresh() {
  return Promise.all([loadList(), loadCounts()]);
}

function selectTab(status) {
  view.status = status;
  view.page = 1;
  for (const tab of tabs.querySelectorAll(".tab")) {
    if (tab.dataset.status === status) {
      tab.setAttribute("aria-current", "true");
    } else {
      tab.removeAttribute("aria-current");
    }
  }
}

function movePage(button, step) {
  if (button.getAttribute("aria-disabled") === "true") {
    return;
  }
  clearMessages();
  view.page += step;
  loadList();
}

// ---------- 상태 바로 바꾸기 ----------

async function changeStatus(select) {
  const row = select.closest("tr");
  const application = shown.get(row.dataset.id);
  const hadFocus = document.activeElement === select;
  clearMessages();
  // 응답을 기다리는 동안 한 번 더 바꾸지 못하게 잠근다.
  select.disabled = true;
  try {
    const updated = await api(detailUrl(application.id), {
      method: "PATCH",
      body: { status: select.value },
    });
    shown.set(row.dataset.id, updated);
    // 목록을 새로 불러오지 않고 그 줄만 고친다. 새로 불러오면 방금 바꾼 줄이 지금 탭에서
    // 사라져서, 잘못 바꿨을 때 되돌리기 어렵다. 탭의 건수만 다시 센다.
    fillRow(row, updated);
    showNotice(`${updated.name} 님의 신청을 '${updated.status_label}' 상태로 바꿨습니다.`);
    loadCounts();
  } catch (error) {
    select.value = application.status;
    if (error instanceof ApiError && error.status === 404) {
      showError("이미 삭제된 신청입니다. 목록을 다시 불러왔습니다.");
      refresh();
    } else {
      showError(explain(error, "상태를 바꾸지 못했습니다. 잠시 후 다시 시도해 주세요."));
    }
  } finally {
    select.disabled = false;
    // 잠그는 동안 포커스가 빠져나간 경우에만 제자리로 돌려준다.
    if (hadFocus && document.activeElement === document.body) {
      select.focus();
    }
  }
}

// ---------- 수정 ----------

function clearFormErrors() {
  editError.hidden = true;
  editError.textContent = "";
  for (const slot of editForm.querySelectorAll(".field__error")) {
    slot.hidden = true;
    slot.textContent = "";
  }
  for (const input of editForm.querySelectorAll("[aria-invalid]")) {
    input.removeAttribute("aria-invalid");
  }
}

// API는 { "칸 이름": ["문장", ...] } 모양으로 오류를 돌려준다. 각 문장을 그 칸 아래에 적고,
// 어느 칸의 것도 아닌 문장은 저장 버튼 위에 모아 보여 준다.
function showFormErrors(errors) {
  let firstInvalid = null;
  const others = [];
  for (const [name, texts] of Object.entries(errors)) {
    const text = [].concat(texts).join(" ");
    const slot = document.getElementById(`${name}-error`);
    const input = editForm.elements[name];
    if (slot && input) {
      slot.textContent = text;
      slot.hidden = false;
      input.setAttribute("aria-invalid", "true");
      firstInvalid ??= input;
    } else {
      others.push(text);
    }
  }
  if (others.length > 0) {
    editError.textContent = others.join(" ");
    editError.hidden = false;
  }
  firstInvalid?.focus();
}

function openEdit(application) {
  clearFormErrors();
  editForm.dataset.id = application.id;
  // 이 화면을 연 뒤에 새로 생긴 교육은 선택 상자에 없다. 그대로 두면 첫 번째 교육이 골라진 채로
  // 열려서, 저장할 때 신청의 교육이 바뀌어 버린다. 없으면 넣어 준다.
  const courses = editForm.elements.course;
  if (![...courses.options].some((option) => option.value === application.course)) {
    courses.add(new Option(application.course_title, application.course));
  }
  // 입력 칸의 name이 API의 필드 이름과 같다. 이름이 있는 칸마다 같은 이름의 값을 채운다.
  for (const control of editForm.elements) {
    if (control.name) {
      control.value = application[control.name] ?? "";
    }
  }
  for (const fact of editDialog.querySelectorAll("[data-fact]")) {
    fact.textContent = textFor(application, fact.dataset.fact);
  }
  editDialog.showModal();
}

async function saveEdit(event) {
  event.preventDefault();
  // 응답을 기다리는 동안 다시 누른 저장은 무시한다.
  if (saveButton.getAttribute("aria-busy") === "true") {
    return;
  }
  clearFormErrors();
  saveButton.setAttribute("aria-busy", "true");
  try {
    const updated = await api(detailUrl(editForm.dataset.id), {
      method: "PATCH",
      body: Object.fromEntries(new FormData(editForm)),
    });
    editDialog.close();
    showNotice(`${updated.name} 님의 신청을 고쳤습니다.`);
    await refresh();
    // 목록을 다시 그리면 대화상자를 열었던 버튼이 없어진다. 같은 줄의 버튼으로 포커스를 돌려주고,
    // 그 줄이 지금 조건에서 빠졌으면 건수 자리에 둔다.
    const sameRow = rows.querySelector(`tr[data-id="${updated.id}"] [data-action="edit"]`);
    (sameRow ?? summary).focus();
  } catch (error) {
    if (error instanceof ApiError && error.status === 400 && error.body) {
      showFormErrors(error.body);
    } else if (error instanceof ApiError && error.status === 404) {
      editDialog.close();
      showError("이미 삭제된 신청입니다. 목록을 다시 불러왔습니다.");
      refresh();
    } else {
      editError.textContent = explain(error, "저장하지 못했습니다. 잠시 후 다시 시도해 주세요.");
      editError.hidden = false;
    }
  } finally {
    saveButton.setAttribute("aria-busy", "false");
  }
}

// ---------- 삭제 ----------

function openDelete(application) {
  deleteDialog.dataset.id = application.id;
  for (const slot of deleteDialog.querySelectorAll("[data-delete]")) {
    slot.textContent = application[slot.dataset.delete];
  }
  deleteDialog.showModal();
}

async function confirmDelete() {
  if (deleteButton.getAttribute("aria-busy") === "true") {
    return;
  }
  const application = shown.get(deleteDialog.dataset.id);
  deleteButton.setAttribute("aria-busy", "true");
  try {
    await api(detailUrl(application.id), { method: "DELETE" });
    showNotice(`${application.name} 님의 신청을 삭제했습니다.`);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      // 다른 운영자가 먼저 지운 경우다. 결과는 같으므로 목록만 맞춘다.
      showNotice("이미 삭제된 신청입니다. 목록을 다시 불러왔습니다.");
    } else {
      showError(explain(error, "삭제하지 못했습니다. 잠시 후 다시 시도해 주세요."));
    }
  } finally {
    deleteButton.setAttribute("aria-busy", "false");
    deleteDialog.close();
  }
  await refresh();
  // 지운 줄에 있던 버튼은 없어졌으므로 포커스를 건수 자리에 둔다.
  summary.focus();
}

// ---------- 내보내기 ----------

async function exportToSheet() {
  if (exportButton.getAttribute("aria-busy") === "true") {
    return;
  }
  clearMessages();
  exportButton.setAttribute("aria-busy", "true");
  try {
    const result = await api(exportUrl, { method: "POST" });
    showNotice(`신청 ${result.count}건을 스프레드시트로 내보냈습니다.`, {
      text: "시트 열기",
      href: result.url,
    });
  } catch (error) {
    // 설정이 없거나(503) Google이 거절한 경우(502)에는 서버가 이유를 문장으로 알려 준다.
    const reason =
      error instanceof ApiError && [502, 503].includes(error.status) && error.body?.detail;
    showError(reason || explain(error, "내보내지 못했습니다. 잠시 후 다시 시도해 주세요."));
  } finally {
    exportButton.setAttribute("aria-busy", "false");
  }
}

// ---------- 연결 ----------

tabs.addEventListener("click", (event) => {
  const tab = event.target.closest(".tab");
  if (tab) {
    clearMessages();
    selectTab(tab.dataset.status);
    refresh();
  }
});

searchForm.addEventListener("submit", (event) => {
  event.preventDefault();
  clearMessages();
  view.search = searchForm.elements.search.value.trim();
  view.page = 1;
  refresh();
});

// 검색어를 모두 지우면 검색 버튼을 누르지 않아도 전체 목록으로 돌아간다.
searchForm.elements.search.addEventListener("input", (event) => {
  if (event.target.value === "" && view.search !== "") {
    view.search = "";
    view.page = 1;
    refresh();
  }
});

previousButton.addEventListener("click", () => movePage(previousButton, -1));
nextButton.addEventListener("click", () => movePage(nextButton, 1));

rows.addEventListener("change", (event) => {
  const select = event.target.closest('[data-action="status"]');
  if (select) {
    changeStatus(select);
  }
});

rows.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button) {
    return;
  }
  const application = shown.get(button.closest("tr").dataset.id);
  if (button.dataset.action === "edit") {
    openEdit(application);
  } else if (button.dataset.action === "delete") {
    openDelete(application);
  }
});

exportButton.addEventListener("click", exportToSheet);
editForm.addEventListener("submit", saveEdit);
deleteButton.addEventListener("click", confirmDelete);

for (const button of document.querySelectorAll("dialog [data-close]")) {
  button.addEventListener("click", () => button.closest("dialog").close());
}

refresh();

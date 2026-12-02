// 신청 폼을 검사하고 API로 보낸 뒤, 결과에 따라 화면의 일부만 바꾼다. 페이지는 다시 불러오지 않는다.
//
// 입력은 두 번 검사한다.
//   1) 여기서 먼저: 틀린 입력을 바로 알려 주고, 서버까지 보내지 않는다.
//      거절된 요청도 접수 횟수 제한에 들어가므로, 실수 몇 번으로 제한에 걸리는 일을 막는다.
//   2) 서버에서 최종: 중복 신청처럼 서버만 알 수 있는 것은 API의 답을 그대로 보여 준다.
// 검사 기준(필수, 형식, 최소 날짜)은 서버가 HTML 속성으로 내려 준 것을 브라우저가 판단하고,
// 문장도 서버가 내려 준 것을 쓴다. 그래서 이 파일에는 규칙도 문장도 따로 적혀 있지 않다.

const form = document.getElementById("apply-form");
const submitButton = document.getElementById("apply-submit");
const formError = document.getElementById("form-error");
const done = document.getElementById("apply-done");
const addressSearchButton = document.getElementById("address-search");
const addressLayer = document.getElementById("address-layer");
const addressHint = document.getElementById("postal_code-hint");

// { 칸 이름: { required: "비어 있을 때 문장", invalid: "형식이나 범위가 맞지 않을 때 문장" } }
const messages = JSON.parse(document.getElementById("apply-messages").textContent);

// 카카오 우편번호 서비스. 주소 검색을 처음 누를 때 불러온다.
// 주소와 사용법은 공식 안내(https://postcode.map.kakao.com/guide)를 따른다.
const POSTCODE_SCRIPT = "https://t1.kakaocdn.net/mapjsapi/bundle/postcode/prod/postcode.v2.js";
let postcodeScript = null;

function csrfToken() {
  const match = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

function readForm() {
  const fields = form.elements;
  return {
    course: fields.course.value,
    name: fields.name.value,
    email: fields.email.value,
    postal_code: fields.postal_code.value,
    address: fields.address.value,
    address_detail: fields.address_detail.value,
    contact_date: fields.contact_date.value,
    privacy_agreed: fields.privacy_agreed.checked,
  };
}

// ---------- 오류 표시 ----------

function showFieldError(name, text) {
  const slot = document.getElementById(`${name}-error`);
  slot.textContent = text;
  slot.hidden = false;
  form.elements[name].setAttribute("aria-invalid", "true");
}

function clearFieldError(name) {
  const slot = document.getElementById(`${name}-error`);
  const input = form.elements[name];
  if (slot) {
    slot.hidden = true;
    slot.textContent = "";
  }
  if (input) {
    input.removeAttribute("aria-invalid");
  }
}

function showFormError(message) {
  formError.textContent = message;
  formError.hidden = false;
}

function clearFormError() {
  formError.hidden = true;
  formError.textContent = "";
}

// ---------- 보내기 전 검사 ----------

// 브라우저가 판단한 입력 상태(input.validity)를 서버가 정한 문장으로 바꾼다. 문제가 없으면 빈 문자열.
function problemWith(input) {
  const { validity } = input;
  const fieldMessages = messages[input.name];
  if (!fieldMessages || validity.valid) {
    return "";
  }
  // badInput: 날짜를 일부만 채운 경우처럼 값으로 읽을 수 없을 때. 비어 있는 것과 같게 안내한다.
  if (validity.valueMissing || validity.badInput) {
    return fieldMessages.required;
  }
  return fieldMessages.invalid ?? fieldMessages.required;
}

function checkField(input) {
  const problem = problemWith(input);
  if (problem) {
    showFieldError(input.name, problem);
  } else {
    clearFieldError(input.name);
  }
  return !problem;
}

// 모든 칸을 검사하고, 문제가 있는 첫 칸을 돌려준다. 없으면 null.
function checkForm() {
  let firstInvalid = null;
  for (const name of Object.keys(messages)) {
    const input = form.elements[name];
    if (!checkField(input)) {
      firstInvalid ??= input;
    }
  }
  return firstInvalid;
}

// 칸을 떠날 때: 앞뒤 공백을 지우고, 무언가 적혀 있으면 형식을 바로 확인한다.
// 비어 있는 칸은 여기서 지적하지 않는다. 아직 채우는 중일 수 있어서 제출할 때 알려 준다.
function onLeaveField(event) {
  const input = event.target;
  if (!(input.name in messages)) {
    return;
  }
  if (input.type === "text") {
    input.value = input.value.trim();
  }
  if (input.value !== "" || input.hasAttribute("aria-invalid")) {
    checkField(input);
  }
}

// 오류가 표시된 칸을 고치는 동안에는 입력할 때마다 다시 검사해, 맞게 고친 순간 오류가 사라지게 한다.
function onEditField(event) {
  const input = event.target;
  if (input.name in messages && input.hasAttribute("aria-invalid")) {
    checkField(input);
  }
}

// ---------- 서버의 답 ----------

// API는 { "칸 이름": ["문장", ...] } 모양으로 오류를 돌려준다. 각 문장을 그 칸 아래에 적는다.
function showServerErrors(errors) {
  let firstInvalid = null;
  const others = [];
  for (const [name, texts] of Object.entries(errors)) {
    const text = [].concat(texts).join(" ");
    if (document.getElementById(`${name}-error`) && form.elements[name]) {
      showFieldError(name, text);
      firstInvalid ??= form.elements[name];
    } else {
      others.push(text);
    }
  }
  showFormError(["입력한 내용을 확인해 주세요.", ...others].join(" "));
  firstInvalid?.focus();
}

function showDone(application) {
  const courseOption = form.elements.course.selectedOptions[0];
  const values = {
    id: application.id,
    course: courseOption ? courseOption.textContent : application.course,
    name: application.name,
    contact_date: application.contact_date,
  };
  for (const [key, value] of Object.entries(values)) {
    done.querySelector(`[data-done="${key}"]`).textContent = value;
  }
  form.hidden = true;
  done.hidden = false;
  // 바뀐 내용을 화면을 읽어 주는 도구가 읽도록 완료 제목으로 포커스를 옮긴다.
  document.getElementById("apply-done-title").focus();
}

function setBusy(busy) {
  // 버튼을 비활성으로 바꾸지 않고 "보내는 중"으로만 표시한다. 누르는 것은 CSS와 아래 검사가 막는다.
  submitButton.setAttribute("aria-busy", String(busy));
}

async function submitApplication(event) {
  event.preventDefault();
  // 응답을 기다리는 동안 다시 누른 것은 무시해 같은 신청이 두 번 가지 않게 한다.
  if (submitButton.getAttribute("aria-busy") === "true") {
    return;
  }
  clearFormError();
  // 검사 대상이 아닌 칸(상세 주소)에 남아 있을 수 있는 서버 오류를 지운다.
  for (const slot of form.querySelectorAll(".field__error")) {
    const name = slot.id.replace(/-error$/, "");
    if (!(name in messages)) {
      clearFieldError(name);
    }
  }
  const firstInvalid = checkForm();
  if (firstInvalid) {
    showFormError("입력한 내용을 확인해 주세요.");
    // 화면을 읽어 주는 도구와 키보드 사용자가 고칠 곳으로 바로 가도록 첫 오류 칸에 포커스를 둔다.
    firstInvalid.focus();
    return;
  }
  setBusy(true);
  try {
    const response = await fetch(form.action, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken() },
      body: JSON.stringify(readForm()),
    });
    if (response.status === 201) {
      showDone(await response.json());
    } else if (response.status === 400) {
      showServerErrors(await response.json());
    } else if (response.status === 429) {
      showFormError("신청 요청이 너무 많습니다. 잠시 후 다시 시도해 주세요.");
    } else {
      showFormError("신청을 접수하지 못했습니다. 잠시 후 다시 시도해 주세요.");
    }
  } catch {
    showFormError("서버에 연결하지 못했습니다. 네트워크를 확인한 뒤 다시 시도해 주세요.");
  } finally {
    setBusy(false);
  }
}

// ---------- 주소 검색 ----------

function loadPostcodeScript() {
  postcodeScript ??= new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = POSTCODE_SCRIPT;
    script.onload = resolve;
    script.onerror = reject;
    document.head.append(script);
  });
  return postcodeScript;
}

// 검색 화면을 감추기만 하고 지우지는 않는다. 주소를 고르면 우편번호 서비스가 자기 화면을 직접
// 지우는데, 여기서 먼저 지워 버리면 서비스 쪽에서 "지울 것이 없다"는 오류가 난다.
function closeAddressSearch() {
  addressLayer.hidden = true;
  addressSearchButton.setAttribute("aria-expanded", "false");
}

async function toggleAddressSearch() {
  if (!addressLayer.hidden) {
    closeAddressSearch();
    return;
  }
  try {
    await loadPostcodeScript();
  } catch {
    // 검색 서비스를 불러오지 못해도 신청은 할 수 있어야 한다. 직접 입력하도록 안내한다.
    postcodeScript = null;
    addressHint.textContent =
      "주소 검색을 불러오지 못했습니다. 우편번호와 주소를 직접 입력해 주세요.";
    return;
  }
  // 고르지 않고 닫았던 검색 화면이 남아 있으면 지우고 새로 연다.
  addressLayer.replaceChildren();
  addressLayer.hidden = false;
  addressSearchButton.setAttribute("aria-expanded", "true");
  new window.kakao.Postcode({
    width: "100%",
    height: "100%",
    oncomplete(result) {
      form.elements.postal_code.value = result.zonecode;
      form.elements.address.value = result.roadAddress || result.jibunAddress;
      clearFieldError("postal_code");
      clearFieldError("address");
      closeAddressSearch();
      form.elements.address_detail.focus();
    },
  }).embed(addressLayer);
}

form.addEventListener("submit", submitApplication);
form.addEventListener("focusout", onLeaveField);
form.addEventListener("input", onEditField);
form.addEventListener("change", onEditField);
addressSearchButton.addEventListener("click", toggleAddressSearch);
